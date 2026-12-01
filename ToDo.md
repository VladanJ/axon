# Axon ToDo — what would make Axon worth choosing over Python/Rust for LLM-driven development

This file is a work order for an LLM implementer. It comes from three code reviews of v0.25–v0.58
(see `CHANGELOG.md` v0.51, v0.57, v0.58 for what those reviews found and fixed). Each task has:

- **Why** — the concrete problem, with evidence from this repository.
- **What** — the required behaviour (design freedom is allowed where noted).
- **Proof of done** — the evidence you must produce. A task without its proofs is not done.

Read the ground rules first: most problems found in earlier reviews were not missing features but
unverified claims, soundness holes and silent behaviour changes.

Priorities: **P0** (trust) before **P1** (scale) before **P2** (performance/interop) before **P3**
(ergonomics). Do one task (or one coherent part of a task) per version/commit.

---

## 0. Ground rules (apply to every task)

These exist because each of them was violated before:

| # | Rule | What went wrong before |
|---|---|---|
| G1 | **No unverifiable claims.** Every number or "0 mismatches" in `CHANGELOG.md`/`README.md` must be produced by a *committed* script, and the entry must quote the exact command. | v0.41–v0.55 claimed "0 mismatches vs zlib/hashlib/heapq/re/…" with no committed harness; v0.56 claimed "319× faster" — loops were in fact not faster at all (fixed in v0.57). |
| G2 | **Every fix gets a regression test that fails on the previous commit and passes on the new one.** Put both outputs (before/after) in the commit message or CHANGELOG entry. | Several "fixes" had no test, so their effect was never demonstrated. |
| G3 | **Run the full regression gate (task 0) before every commit** and compare against the previous commit. Every difference must be explained in the CHANGELOG. | Regressions (e.g. a `fold` over 60,000 strings failing with `E_DEPTH` in v0.56) were shipped unnoticed. |
| G4 | **Every oracle/harness needs a negative control:** show it reports failures when the reference or the implementation is deliberately broken. | A harness that can never fail proves nothing. |
| G5 | **Hash stability.** Compare `axon.py hash` of every example against the previous commit. Changed hashes must be intentional and listed in the CHANGELOG. | v0.53 silently changed 31 function hashes (restored in v0.57). |
| G6 | **Soundness over completeness.** When a verifier is unsure it must answer `unknown`, never `proved`. | v0.36–v0.40 provers reported "proved" for false contracts in 5 different ways (fixed in v0.51). |
| G7 | **Never weaken a check or edit an expected value to make a test pass.** If an old expected value was wrong, say so explicitly and show why. | — |
| G8 | **Optimizations must not change observable behaviour.** Compare the *full* JSON output of `axon.py test` (not only the summary line) and `tools/difftest.py` results before/after. | The v0.56 rope made `show(a + b)` return a quoted string in the interpreter only. |
| G9 | **The interpreter and compiled Rust must agree** on values *and* on errors (see P0-2). Any new builtin or type needs a `tools/difftest.py` run in the same commit. | `show` quoting, float division by zero, `min`/`max` with NaN and left shifts all diverged at some point. |
| G10 | **One version per commit**, CHANGELOG newest-first, honest scope notes ("not done", "limitation"). | — |

---

## Task 0 (P0, prerequisite) — a single regression gate script

**Why.** Every review so far re-created the same ad-hoc checks by hand. Without one gate, G3 is not
enforceable.

**What.** Add `tools/check_all.sh` (or `.py`) that runs, and summarizes as JSON:

1. `python3 axon.py test` on every `examples/*.ax` / `examples/*.axs`; save the full normalized JSON
   (drop timing fields). Files named `*buggy*` and `prove_soundness.axs` are *expected* to fail.
2. `python3 axon.py prove` on every example (summary per file).
3. `python3 axon.py hash` on every example.
4. `python3 tools/adversarial.py` (must report no violations).
5. `python3 tools/pyoracle.py` (must report 0 mismatches).
6. `python3 tools/difftest.py FILE N` for every example that transpiles (keep the list in the script),
   plus `cargo test` of each transpiled crate.
7. A `--baseline REV` option that runs steps 1–3 on a `git worktree` of `REV` and prints the diff.

**Proof of done.**
- The script runs green on the current `main` and its output is committed as `tools/check_all.baseline.json`.
- Negative control: break something on purpose (e.g. make `ax_fmin` use `f64::min`, or remove a
  `requires` from `examples/stdlib.axs`) and show the script fails and points at the cause.
- Running time is reported (make a `--quick` mode if the full run exceeds ~15 minutes).

---

## P0-1 — Proofs that can be trusted (SMT backend)

**Why.** Contracts are Axon's main value for LLMs, and `prove` is how a contract becomes a guarantee.
The current symbolic provers in `axon.py` (`symbolic_prove`, `inductive_prove`, `ordered_prove`,
Fourier–Motzkin in `_fm_unsat`, length abstraction in `_aff`/`_aff_len`) are hand-written and have
already produced false "proved" results five different ways (see CHANGELOG v0.51: undecidable
conditions treated as true, the induction hypothesis using the caller's arguments, `slice` bounds
ignored, only two operands of variadic `+` counted, crashes on `Str` parameters). A "proved" that is
sometimes wrong is worse than no prover: an LLM will stop testing code it believes is proved.

**What.**
1. Add an SMT backend (recommended: the `z3-solver` Python package; keep it optional, so a missing
   package yields `unknown`, never a crash). Translate each function into verification conditions:
   for every path through the body, `requires ∧ path ∧ ¬ensures` must be UNSAT.
   - `Int`: follow the semantics chosen in P0-2 (if Int becomes i64-with-overflow-error, every
     arithmetic operation creates an overflow obligation; if it stays unbounded, use mathematical
     integers). `U64`: 64-bit bit-vectors (wrapping). `Float`: either Z3 floating point or `unknown`.
     `Str`: Z3 string theory (code points, not bytes). `List`: Z3 sequences.
   - **Partial operations create obligations** that must also be proved under the path condition:
     `get`/`xs[i]`, `slice`, `pop`/`last`, `quot`/`rem`/`fdiv`/`div`/`mod`, shifts, `to_int`,
     `to_float`, `code`, `text`, `split`. "proved" requires *all* obligations proved.
   - **Calls are modular:** at a call site, prove the callee's `requires`, then assume its `ensures`.
   - **Recursion:** a self-call may assume the function's own contract **only if termination is
     proved** (add an optional `decreases` clause to functions, or prove a structural decrease such
     as `len(xs)` or a non-negative Int argument). Otherwise report `unknown` (partial correctness is
     not "proved"). Document which one you implement.
   - Loops: use the existing `invariant`/`decreases` clauses (initiation, preservation, termination).
2. **Every `refuted` result must carry a concrete counterexample that is replayed in the interpreter
   and actually fails** (`E_ENSURES`, `E_REQUIRES` of a builtin, …). If the replay does not fail,
   report `unknown` and log it as a prover bug.
3. Per-obligation timeout (e.g. 5 s) → `unknown`.
4. Keep the bounded exhaustive prover (`domain`) as is. Delete the hand-written symbolic provers or
   keep them only behind the SMT check (they may never be the only reason for "proved").
5. Write a short design note in `DESIGN.md`: what is in the trusted core (translation + solver call),
   its size in lines, and what is deliberately out of scope.

**Proof of done.**
- **Must-not-prove suite:** extend `examples/prove_soundness.axs` (currently 12 wrong contracts) to
  **≥ 40 wrong contracts**, at least one per feature: each partial operation, recursion without
  termination, recursion with a wrong step, strings, lists, `U64` wraparound, `Float`, generics,
  `Option`/sum-type `match`, loops with a wrong invariant. Required: `axon.py prove` → **0 proved**,
  and `axon.py test` finds a counterexample for every one (this shows the contracts really are wrong).
- **Contract-mutation audit:** add `tools/prove_mutants.py`. For every function that `prove` reports
  as proved in any example, generate mutated contracts (flip `<`↔`<=`, `>`↔`>=`, `==`↔`!=`, constants
  ±1, drop one `requires` conjunct, swap `&&`/`||`, replace `result` by a parameter). For each mutant
  run the property tester; **if it finds a counterexample, `prove` must not report "proved".** Report
  the number of mutants (target ≥ 500) and violations (required: 0).
- **Completeness suite:** `examples/prove_complete.axs` with **≥ 30 true contracts** (including the 11
  in `examples/symbolic.axs`, plus strings, lists, `U64`, recursion with termination, loops). Report
  proved/total; every currently proved function must stay proved.
- **Counterexample replay:** for every `refuted` in both suites, show the replayed failure (100%).
- `tools/adversarial.py` stays green; add the mutation audit and both suites to the task-0 gate.
- Report the total `prove` time over all examples before/after.

---

## P0-2 — One semantics: the interpreter and compiled Rust must mean the same thing

**Why.** Tests, contracts and property tests run in the interpreter; production code runs as Rust.
Every divergence means verified code can behave differently in production. Divergences found so
far: `show` of a concatenated string (v0.56), Float division by zero (v0.53), Float `min`/`max` with
NaN (v0.53), left shifts losing bits (v0.41) — all fixed. The **fundamental one is still open:**
`Int` is unbounded in the interpreter and `i64` in Rust. `tools/difftest.py` currently has to count
Rust overflow panics separately (`i64_overflow`) instead of treating them as mismatches, and
`examples/stdlib.axs` `factorial` returns a huge number in the interpreter but panics in Rust.

**What.**
1. Decide and document one Int semantics. **Recommended:** `Int` is 64-bit signed everywhere;
   overflow is an error in *both* backends. The interpreter checks every Int result (`+ - *`, unary
   minus, `shl`, `abs`, `sum`, `quot`/`div` of `i64::MIN` by `-1`, `rem`/`mod` likewise, `to_int`,
   `parse_int`, literals) and raises a new `E_OVERFLOW` with the same message Rust panics with.
   (Alternative: big integers in Rust — slower; justify if chosen.)
2. Builtin precondition failures must coincide: whenever the interpreter raises `E_REQUIRES` for a
   builtin, compiled Rust must panic, with the same message text.
3. Extend `tools/difftest.py` to compare **outcomes**, not only values: an outcome is either a value
   or an error class + message. Generate cases where the interpreter fails, too (today they are
   skipped). Remove the `i64_overflow` special category.
4. Extend the generators (`gen` in `axon.py`) with boundary values: `Int` ±(2^63−1), −2^63, 0, −1;
   `Float` NaN, ±inf, −0.0, subnormals, 1e308; `U64` 0, 2^63, 2^64−1; strings with non-ASCII, `\r`,
   `\x1d`, `\u2028` (all of these broke something before).
5. Add a semantics table to `SPEC.md`: every builtin × {interpreter, Rust} → result or error.

**Proof of done.**
- `examples/semantics.axs`: one function per divergence class (the four historical ones, plus an
  overflow case for every Int operation in point 1), with unit tests. They must pass under **both**
  `axon.py test` and `cargo test` of the transpiled crate (unit tests are transpiled to `#[test]`).
  Show that at least the overflow tests fail on the previous commit.
- `tools/difftest.py` on **every** transpilable example with ≥ 50 cases per function: 0 mismatches,
  *including error outcomes*. Paste the per-example table (cases, values compared, errors compared).
- All examples' `axon.py test` output unchanged, or every change explained (e.g. a function that now
  overflows; fix it with a `requires` or a `domain`, do not hide it).

---

## P1-3 — Modules and imports

**Why.** Every file is a single module and there is no import (`DESIGN.md`: "The prototype implements
it for single modules"). Real software cannot be rewritten in Axon, only isolated components.

**What.**
- `import mod` (surface) / `(import mod)` (core), resolved relative to the importing file;
  qualified names (`mod.f`) or explicit import lists — choose one and document it.
- Types and constructors are importable; optional visibility (`pub`) is welcome.
- Content hashing: a function's hash depends only on its content and its callees' hashes, **not on
  the module it lives in** — moving a function to another module must not change its hash.
- Errors: import cycle (`E_IMPORT_CYCLE`), missing module, name clash, private access.
- All commands work on a module graph: `check`, `test`, `prove`, `mutate`, `verify` (incremental by
  hash), `context`, `impact`, `hash`, `render`, `rust` (one crate, one Rust `mod` per Axon module).

**Proof of done.**
- Split `examples/stdlib.axs` into ≥ 3 modules (lists, strings, numbers) plus one module that imports
  them. All 24 unit tests pass; **every moved function keeps its hash** (show the empty hash diff).
- Negative suite `examples/modules_bad/` (one directory per case: cycle, missing module, name clash,
  private access) with a script that checks each produces the expected error code.
- `axon.py impact` on a function in module A lists its dependents in module B.
- The multi-module crate compiles, `cargo test` passes, `tools/difftest.py` reports 0 mismatches.

---

## P1-4 — Type system: generic sum types, function values, explicit constraints

**Why.** Without these an LLM writes the same code several times — the exact friction recorded in
`INTROSPECTION.md`. Today sum types cannot take type parameters (only the built-in `Option`),
lambdas exist only as the last argument of `map filter fold any all count position` (the `HOF` table
in `axon.py`), there are no function values, and the "Comparable" constraint is inferred implicitly
and hard-coded to `Int`/`Float`/`U64`/`Str`. (Generic *functions* exist and were made sound in v0.58:
renaming apart, rigid type parameters, fixpoint inference of Comparable — do not regress these.)

**What.**
- Generic sum types: `type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)`,
  `type Result<T, E> = Ok(value: T) | Err(error: E)`. Constructor type arguments are inferred;
  `match` exhaustiveness still enforced; type parameters hashed by position (as v0.58 does for
  functions); Rust: generic `enum`s.
- Function types and values: `Fn(Int, Int) -> Int`, lambdas as values, named functions as values,
  closures capturing immutable values. Effects must be part of a function type (or effectful lambdas
  are rejected at first) so purity checking stays sound. Rust: `Rc<dyn Fn>` or monomorphization.
- Explicit constraints: `fn sort<T: Ord>(xs: List<T>)` (names are your choice: `Ord`, `Eq`, `Show`),
  mapped to Rust trait bounds. Keep the implicit inference only as a migration aid with a warning.

**Proof of done.**
- Rewrite `examples/stdlib.axs` using `Tree<T>`, `Result<T, E>` and function values; report how many
  duplicated functions/lines were removed. Its unit tests and property tests pass.
- **Must-not-check suite** (one small file per case, the expected error code in a header comment,
  and a script that verifies the codes): ≥ 30 ill-typed programs — wrong type argument, missing
  `match` arm on a generic sum type, lambda arity/type mismatch, effectful lambda passed where a pure
  function is required, constraint violation, a rigid type parameter used as a concrete type, occurs
  check, wrong number of type arguments.
- **Must-check suite:** ≥ 30 well-typed programs that are accepted.
- Renaming a type parameter of a generic sum type does not change any hash (test like v0.58's).
- All generic examples transpile, compile, pass `cargo test`, and `tools/difftest.py` reports 0
  mismatches.

---

## P2-5 — Performance and limits

**Why.**
- The interpreter is slow: `tools/difftest.py examples/toolkit.axs 20` did not finish in 10 minutes
  (exponential `fib` on random inputs).
- Interpreter recursion is capped at depth 3000 (`Interp.MAX_DEPTH`). That forces loops even for
  simple tail-recursive functions.
- The interpreter's `set` copies the whole list, so heaps and hash maps are O(n²) in the interpreter.
- In compiled Rust, `ax_concat` copies on every string concatenation, so building a string in a loop
  is quadratic.
- Every LIB builtin call runs `_flat`, which copies nested lists even when they contain no ropes.

**What.**
- Self tail calls run in constant stack (trampoline or loop conversion), and non-tail recursion gets
  a much higher limit (e.g. an explicit evaluation stack).
- Interpreter lists get O(log n) or amortized O(1) `get`/`set`/`push`, for example a persistent vector
  or in-place updates when the list is provably unshared. Behaviour must not change.
- Rust: append in place when the string is uniquely owned (like `ax_push` already does with
  `Rc::make_mut`), so `s = s + x` in a loop is amortized O(n).
- `_flat` must not copy lists that contain no ropes.

**Proof of done.**
- A committed benchmark script `bench/perf.py` that measures each pattern at sizes n and 4n:
  - loop append in the interpreter;
  - loop append in compiled Rust;
  - `set` in a loop;
  - a tail recursion of depth 10^6;
  - building a list recursively.
  Linear patterns must show a time ratio ≤ 5 for 4× input. Paste the numbers and the command into
  the CHANGELOG.
- Behaviour is unchanged (G8): the full `axon.py test` JSON is identical and difftest reports 0
  mismatches.
- `tools/difftest.py examples/toolkit.axs 50` completes, and its time is reported.

---

## P2-6 — FFI that works in both backends

**Why.** An `extern` can only run in compiled Rust (the interpreter raises `E_FFI`), so code that
uses one cannot be tested, property-tested or proved. Rewriting everything at once is unrealistic;
gradual migration needs calls into existing C/Rust libraries.

**What.** An extern names a C symbol and its library. The interpreter calls it via `ctypes`, or via a
registered Python reference implementation. Contracts on an extern are checked at the boundary. The
`ffi` effect stays explicit and is never inferred away.

**Proof of done.**
- An example calls zlib's `crc32` through an extern in both backends. Its results match the Axon
  implementation in `examples/checksum.axs` (difftest and property test: 0 mismatches).
- Negative tests: a wrong signature and a missing library each give a clear load-time error.

---

## P3-7 — Fluency for LLMs

**Why.**
- An LLM knows Python and Rust from billions of examples, but Axon only from `SPEC.md`, read again
  every session. Anything that adds noise or ambiguity costs tokens and causes mistakes.
- There are two syntaxes (core S-expressions and surface).
- Generated suffixes leak into user-facing output. `render` shows names like `best__1`, and Rust
  shows names like `codes__0` (from `core_name()` in `axon_surface.py`, used when a user name collides
  with a builtin).
- `W_NAMED_REQUIRED` fires on most recursive helpers with two same-typed parameters (e.g. every
  `probe_*` function in `examples/stbds.axs`), so it is mostly noise.

**What.**
- Surface syntax is the only documented authoring syntax. Core stays a parseable intermediate form
  for tools.
- No `__N` suffix appears in any user-facing output. A collision with a builtin name is either an
  error with a clear fix, or handled by real namespacing.
- `AXON_FOR_LLMS.md`: a cheat sheet of at most 3000 tokens covering the complete surface syntax,
  builtins, contract and test idioms, the edit → `check` → `test` → `prove` loop, and the error codes
  with their fixes.
- `W_NAMED_REQUIRED` only warns when a swap is plausible. For example, warn when an argument is a
  variable named after a *different* parameter of the same type, not on every positional call.

**Proof of done.**
- Over the JSON output of `check`/`test`/`prove`/`render` for all examples, a regex for `__\d+\b`
  finds no matches.
- Warning counts across all examples are reported before and after, with a justification for each
  warning that remains.
- An LLM benchmark using the existing `benchmark/` harness (`harness.py`, `tasks.py`, `tasks2.py`,
  which score Axon and Rust solutions as compiled Rust): a fresh model given only
  `AXON_FOR_LLMS.md` solves the task set. Report its pass rate against the Rust baseline on the same
  harness, before and after.

---

## Already done (do not redo; do not regress)

- v0.51 prover soundness fixes; v0.52 `tools/adversarial.py` and `examples/prove_soundness.axs`.
- v0.57:
  - Rope fixes: builtin boundary, iterative flattening, lazy diagnostics (O(n) appends).
  - Float semantics: `ax_fdiv`, `ax_fmin`/`ax_fmax`, the float literal grammar, the `to_float` range.
  - Restored hashes for `-x` and `/`.
  - Generic functions transpile to Rust.
  - `tools/difftest.py`: per-call `catch_unwind` and line splitting.
  - `tools/pyoracle.py`.
- v0.58:
  - The `U64` type, with `checksum`/`stbds`/`stbds_hash` rewritten and transpiling.
  - Sound generic functions: renaming apart, rigid type parameters, fixpoint Comparable, positional
    type-parameter hashing.
  - Checked Int left shifts in Rust.
  - Rust/Python operator precedence.

## Tool reference

```
python3 axon.py check|test|verify|prove|mutate|context|impact|run|hash|render|rust FILE ...
python3 tools/difftest.py FILE [CASES_PER_FN]   # interpreter vs compiled Rust
python3 tools/adversarial.py [FILE...]          # every symbolic "proved" cross-checked by property tests
python3 tools/pyoracle.py [--cases N] [ORACLE]  # examples vs Python stdlib (math_stats, huffman, regex, checksum)
python3 tools/equivtest.py ...                  # rewrite vs legacy reference
```
