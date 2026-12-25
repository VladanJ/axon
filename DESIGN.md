# Axon design rationale

The design starts from one question: **what actually makes an LLM slow or wrong when it writes code?** Not "what would look elegant". Each section below names a failure mode and the language feature that addresses it.

For the *external* sources that independently reach the same conclusions, see
[SYNTHESIS.md](./SYNTHESIS.md) — the LLM-programming literature's findings mapped to these
features — and [INFLUENCES.md](./INFLUENCES.md) for the PL literature each feature came from.

Rule: human readability has zero weight. Human views are generated (`render`) when needed.

---

## 1. Failure: limited context → *every function describes itself*

When I edit a function in a real codebase, I often have to read 5–20 other files to learn what the callees do, whether they throw, mutate or do I/O, and what inputs they accept. That uses up my context and is where I guess wrong.

**Axon:** the function header is a complete, checked interface:

```lisp
(fn sum-from
  (params (xs (List Int)) (i Int)) (returns Int) (effects)
  (requires (>= i 0) (<= i (len xs)))
  ...)
```

- Types are mandatory at function boundaries (no inference across functions), so the signature never depends on the body.
- **Effects default to pure.** An omitted `(effects ...)` means the function is pure; `(effects)` is a *checked promise* of purity, and any actually-performed effect must be declared.
- `requires`/`ensures` say what "correct use" means, in the same language as the code.

The result is that the context I need to use a function is its header, not its implementation and not its call sites.

## 2. Failure: hidden behavior → *nothing is implicit*

Hallucinated behavior comes from things that aren't written down: implicit conversions, exceptions, operator overloading, truthiness, null, shadowing, default arguments, macros, monkey-patching.

**Axon removes them:**

| Removed | Why it hurts an LLM |
|---|---|
| Implicit conversions / truthiness | `if xs:` means something different in every language |
| Exceptions | Hidden control flow. Replaced by the declared `fail` effect |
| `null` | Not in the language |
| Shadowing (`let x` when `x` is bound) | Error `E_SHADOW`: one name has one meaning within a scope |
| Partial operations without a stated contract | `div`, `mod` and `get` carry **preconditions** that the verifier must discharge |
| Multiple syntaxes for one thing | One form per concept: `(let NAME VALUE BODY)`, no variants |
| Operator precedence | Prefix only; the structure is explicit |

## 3. Failure: syntax ambiguity and fragile edits → *S-expressions as the canonical form*

Why S-expressions and not something Python-like?

- **Zero ambiguity:** there are no precedence rules or indentation sensitivity, and no fragility around semicolons or commas.
- **The tree is the text:** each subterm has a stable *path* (`fn:clamp/body/3/2`). Errors point at paths, and edits can target paths.
- **Token-efficient enough:** prefix forms are compact. The extra parentheses cost less than the tokens I spend recovering from layout and precedence mistakes.
- **I know them well:** Lisp/Scheme/Clojure and WASM text are in my training data. A totally new notation would make me *worse*.

What I did **not** do: compress to cryptic symbols or bytecode. My understanding works on meaningful tokens; `sum-from` is cheaper *for me to think with* than `σ₁`. **Names stay descriptive because they help the model, not because they help humans.**

## 4. Failure: renames and duplicates churn the codebase → *content-addressed identity*

A function's identity is the SHA-256 of its **canonical form**:

- parameter and local names → positional indices (`$p0`, `$l1`)
- calls to other functions → *the callee's hash*
- docs → excluded

Consequences:
- **Renaming is free:** no hash changes, no "find all references" risk.
- **Duplicates are detected mechanically** (`axon.py hash`). LLMs generate near-duplicate helpers all the time; this makes it visible.
- **Caching:** verification results can be keyed by hash. If a hash hasn't changed, its proof hasn't either.
- **Exact dependency tracking:** a changed function changes the hashes of exactly its transitive callers.

(This comes from Unison. The prototype implements it for single modules.)

## 5. Failure: the slow write → run → read logs → guess loop → *machine-oriented diagnostics*

Every diagnostic is JSON with:

```json
{"code": "E_EFFECT", "message": "...", "path": "fn:log-double/body/1",
 "fix": "declare it: (effects io)", "declared": [], "inferred": ["io"]}
```

- `code`: a stable identifier, so I can learn its exact meaning.
- `path`: the exact AST node. I can edit without searching.
- `fix`: the concrete suggested change, when one can be computed (typo suggestions, effect sets).
- Extra structured fields (`args`, `result`, `declared`, `inferred`) so I don't have to parse prose.
- The checker reports **all** function-level errors in one pass, not just the first.

## 6. Failure: "probably correct" code → *contracts that are checked automatically*

Writing code is cheap for me; **knowing it is correct** is expensive. So correctness claims are part of the program and are checked by tools.

Prototype, in three layers:
1. **Static:** types, effects, contract purity (contracts may not perform effects).
2. **Property testing:** `axon.py test` generates inputs for *every* function, filters them by `requires`, runs the function, and checks `ensures` and every callee/builtin precondition. Any violation returns a **minimal concrete counterexample**.
3. **Runtime:** every call checks its contracts and reports structured errors.

The full design's middle layer exists since v0.63: `axon.py prove` sends the verification conditions
to an SMT solver (**Z3**, optional) and reports each contract as *proved*, *refuted with a replayed
counterexample*, or *unknown → fall back to testing*. See §16 for the trusted core and its scope.

Note what this changes about review: a human (or another model) reviews the **contracts**, which are short, and the tools check that the body meets them.

## 7. Failure: side effects leaking anywhere → *effect system*

- Effects in the prototype: `io` and `fail`, where `fail` may be **typed** (`(effects (fail T))` carries a value of a declared sum type) or untyped (`(effects fail)` carries a string). The planned set adds `state`, `nondet`, `async`, and later user-defined ones.
- The checker *infers* the actual effects of a body, including those of its callees, and compares them to the declared set:
  - undeclared effect → error, with the path of the first expression that performs it
  - declared but unused → warning, with a fix
  - a typed failure must be the same type everywhere a function propagates it; mixing two fail types in one function is an error
  - a resource (`File`) is opened with `(with-resource HANDLE (open PATH) BODY (close HANDLE))`, which scopes the handle and guarantees the release runs after the body, even on `fail` — `open` and `close` are only accepted in those positions, so a file cannot leak
- Tests and contracts may not do I/O.

This means "is it safe to call this / reorder this / cache this?" is answered by the header, mechanically.

## 8. Loops: verified iteration, not `while`

The first version had no loops, which was a mistake. Recursion was simpler to implement, but it limits input size to the stack depth (the recursive `sum` fails at 5,000 elements), and a hang was only detected after 3,000 calls.

Axon's loop is designed around the bugs LLMs actually make in loops:

| Common loop bug | Loop feature that addresses it |
|---|---|
| Infinite loop / missing `+ 1` | Mandatory `(decreases M)`, checked every iteration → `E_DECREASES` at the **first** stuck iteration, with `state` and `previous_state` |
| Off-by-one, broken loop state | Optional `(invariant ...)`, checked every iteration → `E_INVARIANT` with the iteration number and state |
| Order-dependent updates (`a = b; b = a + b` bugs) | `(next ...)` assigns all variables **simultaneously**; no mutation |
| Hidden exits | No `break`/`continue`; the only exit is `until`, the only value is `result` |
| Repeated subexpressions | `(with ...)` per-iteration bindings (added during the binary-search port) |
| Stack overflow | Runs in constant stack (200,000 iterations in the test suite) |

The measure is also exactly what an SMT backend needs to *prove* termination statically. The runtime check is the prototype's stand-in for that proof.

Honest cost: loops did **not** reduce code size in the binary-search port (546 lexemes vs 450 recursive), because every loop carries a measure and I added more invariants. Loops buy safety, not brevity.

## 9. Failure: specs that are too weak → *mutation testing and coverage warnings*

Contracts only help if they are strong enough. My most dangerous failure is not a failing check; it is **a check that passes because it checks almost nothing**. Two examples from this project: `gcd` promised only `(>= result 0)`, and `bsearch` (which requires a sorted list) was "passing" property tests that rejected almost every random input.

**`axon.py mutate`** makes small single-point changes to each function body (`+ → -`, `< → <=`, `n → n+1`, swapped `if` branches, ...) and reruns all contracts, unit tests and callers' property tests. A mutant that nobody notices is reported with its exact path:

```json
{"fn": "fizz", "score": 0.33, "survivors": [{"path": "fn:fizz/body/3/1/1/2", "mutation": "3 -> 4"}, ...]}
```

This converts "my spec is weak" from an invisible condition into a concrete, located finding. In the case study it found two real gaps that I had missed: `fizz` had no meaningful checks (0.33 → 1.0 after adding 4 tests), and the spec helper `is-permutation` was never tested on inputs it should *reject*. That last one is the classic "who tests the tests" problem, and no amount of ordinary testing reveals it.

Surviving mutants may be *equivalent* (same behavior). In `bsearch`, `(div (- hi lo) 2) → 3` survives because a 1/3 split is still a correct search: the contracts say nothing about **complexity**. The tool can't decide equivalence; it gives me a short, precise list to judge.

**`W_WEAK_COVERAGE`** fires when more than 90% of generated inputs are rejected by `requires`. It turns a misleading "passed (300 cases)" into "only 12 cases actually ran; write a harness".

## 10. Failure: swapped arguments → *named arguments, required exactly where swaps are invisible*

`(bsearch-range xs key lo hi)`: if I swap `lo` and `hi`, or `key` and `lo`, every type still matches. Argument swaps of the same type are one of my most frequent bugs, and type checkers cannot catch them.

**Rule (v0.28):** if a callee has two or more parameters of the same type, a positional call is **allowed but warned** with `W_NAMED_REQUIRED`, whose `fix` is the complete named rewrite. The rule was an error from v0.3 through v0.27; it became a warning after the rewrites showed that the friction it caused (every recursive helper with an accumulator pattern) vastly outweighed the bugs it caught — because the author of a module writes both the signature and every call site, so a swap is self-inflicted and immediately visible. And once the call is no longer blocked, a genuine swap is caught with a concrete counterexample by property testing rather than a syntax error.

The diagnostic contains the complete named rewrite of the call. When I first turned the rule on it flagged 23 ambiguous call sites across the existing examples, and each fix was copy-paste from the diagnostic. In `buggy.ax`, the rewrite `(clamp :x s :lo 100 :hi 0)` makes a real swapped-bounds bug visible at a glance — and, after the downgrade, that same bug is caught as a property-test counterexample on `clamp-score`.

Named arguments are resolved to declaration order before hashing, so the call style never changes a function's identity.

## 11. Failure: forgotten cases and sentinel values → *sum types with exhaustive `match`*

The first `bsearch` returned `-1` for "not found": a C habit where nothing forces the caller to check. Now:

```lisp
(type Found (At (index Int)) (Missing))
...
(ensures (match result
           (case (At i)    (= (get xs i) key))
           (case (Missing) (not (contains xs key)))))
```

- `match` must list **every** constructor exactly once (`E_NONEXHAUSTIVE`, `E_REDUNDANT_CASE`). The fix lists skeleton cases with field names as binders.
- There was **deliberately no catch-all case** until v0.94 (see the end of this section). A default branch would silently absorb a newly added constructor, which is the exact moment when I'm most likely to forget a call site. Without one, adding `Denied` to `Reply` breaks every `match` on `Reply` until it is handled.
- Since v0.94 a last `_` is accepted, because models write it by habit and an error costs them a turn. It is expanded to the missing constructors, and `W_WILDCARD` names them. The guarantee is weaker for those matches: a new constructor shows up as a changed warning, not as an error.
- Constructors follow the named-argument rule, so `(Node :left a :value 1 :right b)` can't swap the two subtrees.
- Property testing generates values of user types automatically, with recursion depth bounded.

## 12. Failure: limited context, part 2 → *the `context` command*

Section 1 made headers self-describing; `axon.py context FILE FN` delivers exactly the headers I need and nothing else. That means FN's full definition, its callees' *headers*, the headers of everything those contracts mention, the types involved, and FN's callers (what an edit could break). The output is Axon text, not JSON, because the language's own syntax is the most compact form.

One rule came out of using it: **a callee without `ensures` gets its body included**, because then the body is its only specification. This creates a useful pressure: strong `ensures` make context smaller, and mutation testing measures whether they are strong.

Measured on `binsearch.ax` (1,451 lexemes): the context for `bsearch` is 470 lexemes (3.1× smaller) and for `sort` 617 (2.4× smaller). Both pull in spec helpers without `ensures` (`is-sorted`, `is-sorted-prefix`, `contains`), whose bodies must be included.

`context` answers "what do I need to read before editing?"; its post-edit twin is `axon.py impact FILE FN`, which answers "what will this edit break?" — the transitive dependents (whose content hashes change along with FN's), their contracts at risk, the tests affected, and FN's transitive callees (its interface). Because hashing embeds callee hashes, the impact set is exactly the set of hashes that change when FN changes.

## 13. Performance and ecosystem → *transpile to Rust*

Nobody ships production code on a tree-walking interpreter: it ran the binary-search workload about 19,000× slower than compiled code. Rather than build a compiler, Axon **transpiles to Rust** (`axon.py rust`, see [RUST_BACKEND.md](./RUST_BACKEND.md)):

- Axon keeps what helps the LLM author: contracts, measures, effects, exhaustiveness, named arguments, mutation testing, diagnostics.
- Rust contributes what Axon lacks: native speed, LLVM, memory safety, Cargo, crates.io.
- Axon's model (immutable values, no aliasing, explicit effects) maps onto **safe Rust without `unsafe` and without lifetime annotations**, the parts of Rust where LLMs waste the most iterations.
- Immutability normally costs copies. The emitter moves each variable into its last use, and `push` uses `Rc::make_mut`, so updates happen in place when a value is uniquely owned: "functional but in place".
- Contracts compile to checks in debug builds and `cargo test`, and to nothing in release (or stay on with `--features contracts`).
- The translation is validated by differential testing: 2,900 random cases, interpreter vs compiled Rust, 0 mismatches.

Result on the benchmark: after adding the `set` builtin and "Vec mode" (list loop variables become plain `Vec<T>` when they're only borrowed or threaded through `set`/`push`), the generated sort and search are **on par with C and with hand-written safe Rust**. This is the only optimization in the backend that needed real analysis, and it came from measuring a 5.5× gap against hand-written Rust.

## 14. Writing cost → *a familiar surface over the verified core*

The benchmark (BENCHMARK.md) showed Axon costing about 2× the tokens of Rust, with no correctness gain on small
tasks. Asked why, the model's answer was: prefix syntax costs attention, there is no standard library, and every
loop needs ceremony. Section 3's choice of S-expressions was right for the **stored** form (unambiguous, hashable,
addressable by path) but wrong as the **written** form, because the author's fluency comes from training data in
Rust/Python-like notation.

v0.8 separates the two:

- `.axs` **surface syntax** with `let`/`var`, assignment, `while`/`for`, `return`, infix operators, method calls,
  lambdas, records, `Option`. A translator turns it into the unchanged verified core, so hashing, contracts,
  mutation testing, `context` and the Rust backend all keep working.
- **Mutation is only notation.** `var` + assignment become fresh immutable bindings (SSA), loops become the
  verified `loop` form with simultaneous updates, and `return` in a loop becomes an exit flag. Each variable's
  next value is computed from a **slice** of the loop body (only the statements it depends on), and the Rust
  backend turns the result back into in-place updates. The surface insertion sort compiles to code as fast as C.
- **Ceremony is inferred, not dropped:** the termination measure of a `while` comes from its condition (the
  runtime check stays), named arguments are not required when variable names already match parameter names, and
  `var xs = []` learns its element type from the loop.
- **Diagnostics speak the surface language:** errors carry surface line numbers, contract violations are printed in
  surface notation, and fixes are written as surface code.

What stayed: contracts, effects, exhaustive `match` (a catch-all is only shorthand since v0.94), no shadowing, checked preconditions,
mandatory termination (now usually inferred), content hashing.

## 15. What was deliberately left out (for now) and why

| Feature | Status | Reasoning |
|---|---|---|
| Sum types + exhaustive match | **done** (§11) | |
| `Option`, records | **done** (v0.8) | |
| User-defined generic functions and types | functions **done** (v0.33), types planned | Generic functions (`fn f<T>(xs: List<T>)`) instantiate at call sites; sum types cannot be parameterized yet |
| Catch-all `match` case | **as shorthand** (v0.94) | Expanded, with a warning that names the constructors it hides (§11) |
| Higher-order functions | **partly done** (v0.8) | Lambdas as arguments of library functions only; their effects flow to the call. First-class functions: not yet |
| Mutation | maybe never in the core | Replace with a `state` effect plus linear/unique types |
| Macros | **never** | They destroy locality: code means something other than what it says |
| Overloading / implicit typeclasses | **never** | Resolution is hidden behavior |
| Inheritance | **never** | Behavior spread across files: the worst case for context |

## 16. Intended evolution

1. ~~SMT backend for `prove`~~ — **done** (v0.63, ToDo P0-1): see "The trusted core" below. Still out of scope: `match`/sum types, calls to other functions (modular), `code`/`text`/`split`/shifts, Float proofs for NaN inputs.
2. ~~Type parameters~~ — **functions done** (v0.33): `fn f<T>(xs: List<T>)` instantiates at call sites (unification + substitution). Sum-type parameters still planned. Typed failure `(effects (fail NotFound ParseError))`.
3. A content-addressed store replacing files; edits as structural operations (`replace path`, `rename`, `add-param` with automatic call-site updates).
4. `render` targets: Python-like, TypeScript-like and prose, so a human audits **intent and contracts**.
5. ~~Transpile to Rust~~ (done, §13). Next: typed `fail` mapped to Rust error enums, affine resource types mapped to Rust ownership, and FFI to crates as an explicit effect.

### The trusted core of `prove` (SMT backend, `axon_smt.py`)

When `z3` is installed and a function has no `(domain ...)`, `prove` trusts only the SMT backend for
"proved": the hand-written provers (`symbolic_prove`, `inductive_prove`, `ordered_prove`) may only
**refute** (a concrete counterexample, confirmed by replaying it in the interpreter) and **may never
be the only reason for "proved"** (ground rules G6, R4). **Requirements (R3):** `pip install
"z3-solver>=4.9.0"`. Anything older is detected at import and treated as missing: z3 < 4.9.0 can
deadlock in its `scoped_timer` (Z3Prover/z3#5990), so on Ubuntu's `python3-z3` 4.8.12 even
`fn f(a: Int) -> Int ensures true { a + 100 }` hangs `prove` forever. Without z3, `prove` answers `unbounded`
(reason `z3 not installed` / the version) for every function without a `(domain ...)`; the bounded
exhaustive prover over `(domain ...)` remains the only prover that can say "proved", and an SMT
crash is reported as `unknown` with an `internal: smt error: …` reason (the gate fails on it) —
never `E_INTERNAL`. `AXON_NO_Z3=1` simulates a missing z3.

The trusted core is small on purpose:

- **Translation (~200 lines):** each AST node into Z3 terms, with the exact Axon semantics — `Int` as
  i64 with explicit overflow obligations (v0.64: mathematical-integer *results* were removed — every
  overflowing operation contributes an obligation), `U64` as 64-bit bit-vectors, `Float` as IEEE-754
  doubles (with Python's -0.0 == +0.0, and **non-NaN inputs as obligations**, not assumptions —
  v0.64), `Str`/`List<Int>` as Z3 sequences, `quot`/`rem` truncating
  and `div`/`mod` floor, and every partial operation (`get`, `slice`, `pop`, `/`, `to_float`,
  `to_int`) contributing a precondition **obligation**.
- **Verification conditions (~80 lines):** per path, `requires ∧ path ∧ ¬ensures` UNSAT plus all
  obligations implied; structural induction for recursion (base + step with the contract as the
  hypothesis, termination proved); loops via `invariant`/`decreases` (initiation, preservation,
  termination, exit — all universal over an arbitrary iteration state).
- **Counterexample certification (~70 lines):** every "refuted" model is replayed in the
  interpreter and must actually fail; if not, the assignment is blocked and the solver re-asked
  (with a minimizing last resort), otherwise the result is honestly downgraded to "unknown".

**Soundness over completeness:** anything outside the fragment (`match`, calls to other functions,
non-structural recursion, …) returns "unknown", never "proved". A per-obligation 5 s timeout also
returns "unknown". The bounded-exhaustive `(domain ...)` prover is unchanged.

**Deliberately out of scope:** user-defined sum types (Z3 datatypes would be exact but the match
translation is not yet written), modular verification of calls to other functions, bit-exact
verification for NaN inputs (IEEE NaN breaks `==`-reflexivity, so no equality contract can hold for
NaN; proofs assume non-NaN Float inputs), and string indexing builtins.

## 17. Did the edit change more than I meant? (v0.92)

`impact` predicts what an edit *may* break; `diff` shows what it *did* change. It needs no annotations and helps
even where contracts are weak: both versions run on the same inputs, and the smallest disagreement is the report.
The second half guards the checks themselves. A model under pressure to get to green can loosen an `ensures`,
tighten a `requires` or edit an expected value, and every other tool then reports success. `diff` lists such edits
separately, and `--spec-gate` turns the list into a failure. The approved spec is a git revision, not a marker in the
file: a marker the author can edit protects nothing.

## 18. The trade-offs I'm least sure about

- **Training data:** a new language starts with none. Mitigation: a familiar S-expression core; synthetic corpora from translating existing code.
- **Verbosity:** mandatory headers cost tokens. I bet that one header token saves many tokens of reading bodies and debugging.
- **Spec correctness:** if no one reads bodies, the contracts must be right. The bottleneck moves to specifications. That is the right place for it, but it doesn't go away.
- **Equivalent mutants:** mutation testing produces some survivors that are not bugs. If there are too many, I might learn to ignore the report. So far the ratio is good: 4 equivalent survivors out of 101 mutants in `binsearch.ax`.
