<p align="center"><img src="./assets/logo.svg" alt="Axon logo: a neuron inside S-expression parentheses whose axon ends in a verification check" width="560"></p>

# Axon: a programming language for code that AI writes

[![CI](https://github.com/VladanJ/axon/actions/workflows/ci.yml/badge.svg)](https://github.com/VladanJ/axon/actions/workflows/ci.yml)

Code written by an AI nearly always looks right. In Axon a program also says what it promises, and the
tools answer with a proof, or with the exact input that breaks the promise. The answer is JSON with a
line and a suggested fix, so that the model that wrote the code can repair it.

> **Axon is looking for someone to carry it on.** It works, it is tested, and it is free (MIT or
> Apache-2.0). I have stopped developing it, because a new language is more than one person can build,
> and I am taking its ideas into tools for Rust. If you want to take over the language, build on
> it or sponsor its development, please [open an issue](https://github.com/VladanJ/axon/issues).

## See it in five minutes

- **[Looks right. Is it?](./showcase/tour/README.md)** Eight short programs, some with a mistake in them.
  You guess, Axon answers. The real checker and prover run in your browser, and you can change every
  program.
- **[Try to crash this station](./showcase/station/README.md)** A railway station whose signals are set by
  104 lines of Axon. All 498 situations it can get into were checked. Of 170 planted mistakes, ordinary
  tests notice 105. Axon's tools together notice all 170.

```rust
/// A number between two others.
fn middle(a: Int, b: Int) -> Int
    requires a <= b
    ensures a <= result && result <= b
{
    (a + b) / 2
}
```

```console
$ python3 axon.py prove middle.axs        # shortened
"fn": "middle", "status": "refuted", "a": "1", "b": "9223372036854775807",
"obligation": "Int result fits in i64 (E_OVERFLOW)", "line": 6
```

## What is here

| Question | Axon's answer |
|---|---|
| Does the function keep its promise? | `test` tries random inputs, `prove` covers all of them (z3) |
| Can bad data exist at all? | `invariant` on a type, checked wherever a value is made |
| When does it fail? | `fails if` in the signature, checked in both directions |
| What if things happen in another order? | `model` goes through every order of a few steps and shows the shortest way to a mistake |
| What did this edit change? | `diff` shows the smallest input it finds on which old and new code differ |
| Is the promise strong enough? | `mutate` plants mistakes and lists those that nobody notices |
| What is still unknown? | `??` for a missing part, `assume "..."` for a guess; every report lists them |
| Can I use it in a real project? | `rust` compiles it to safe Rust |

## What is known, and what is not

- **It runs.** One Python program without dependencies (z3 is optional), over 100 versions, and a test run
  that also plants mistakes in the tools themselves.
- **The prover has been wrong.** Several false proofs were found and fixed in the last versions. A second
  prover, written separately, now compares its answers on thousands of random programs.
- **It is not shown that models write better programs in Axon than in Rust.** In my benchmarks both solve nearly
  everything, and Axon costs more tokens ([small tasks](./BENCHMARK.md),
  [changes to existing programs](./maintenance/results/2026-12-26-hard/README.md)).
- **A small model can learn it.** After one short training run, a small open model went from 6% to 56% of
  small tasks solved ([training](./training/README.md)). The same training in Python gives 66% in Python.
- **It is a prototype.** Few libraries, no package manager, and no known users.

## Documents

| File | Contents |
|---|---|
| [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md) | **Start here when writing Axon**: the complete surface syntax, library, contract and test idioms, the check → test → prove loop and every error code with its fix, in under 3,000 tokens |
| [DESIGN.md](./DESIGN.md) | Rationale: what makes LLMs inefficient, and how each feature addresses it |
| [SURFACE.md](./SURFACE.md) | The surface syntax (`.axs`), the only authoring syntax: how to write Axon day to day |
| [SPEC.md](./SPEC.md) | Core language reference (the intermediate form tools read and `render`/`context` print; write surface `.axs` instead): grammar, types, effects, contracts, hashing, error format, CLI |
| [INFLUENCES.md](./INFLUENCES.md) | **The influence audit**: ~20 languages, what was borrowed from each, and what was deliberately rejected — nothing in Axon is original |
| [AXON_VS_BLOOD.md](./AXON_VS_BLOOD.md) | Axon next to Blood, another language for coding agents: aims, syntax side by side, what was taken over |
| [SYNTHESIS.md](./SYNTHESIS.md) | **The synthesis**: the LLM-programming literature's findings, each mapped to the Axon feature that implements it, with the in-repo proof |
| [axon.py](./axon.py) | Reference implementation: checker, interpreter, hasher, property tester and CLI (Python, no dependencies; `axon_surface.py` translates the surface syntax, `axon_smt.py` is the optional z3 prover) |
| [RUST_BACKEND.md](./RUST_BACKEND.md) | Axon → Rust transpiler: translation, ownership strategy, differential testing, benchmark vs C. Axon compiles to Rust deliberately — to ride on cargo's tooling and the crate ecosystem — while the ambition is an ecosystem of its own; that choice has shaped the language (e.g. checked 64-bit `Int`, so both backends mean exactly the same thing) |
| [maintenance/](./maintenance/README.md) | The maintenance benchmark: an agent changes an existing program, in Axon or Rust, with tools on or off. So far nearly everything is solved in both languages, and Axon costs more ([results](./maintenance/results/2026-12-26-hard/README.md)) |
| [training/](./training/README.md) | A small open model before and after one short training run on Axon: 6% of small tasks solved before, 56% after. The same training in Python gives 66% in Python |
| [axon_rust.py](./axon_rust.py), [tools/difftest.py](./tools/difftest.py), [tools/equivtest.py](./tools/equivtest.py), [tools/adversarial.py](./tools/adversarial.py), [tools/pyoracle.py](./tools/pyoracle.py), [bench/](./bench) | Rust backend, interpreter-vs-Rust differential tester, rewrite equivalence oracle, prover soundness oracle, Python-stdlib differential oracles, benchmark |
| [examples/](./examples) | `basics.ax` (working code), `buggy.ax` (6 planted bugs), `dedup.ax` (content hashing), `binsearch.*` (C vs Axon), and the rewrites: `md4c_text.axs`, `rewrite_json.axs`, `json.axs`, `csv.axs`, `utf8.axs`, `base64.axs`, `checksum.axs`, `sha256.axs`, `stbds.axs` |
| [CASE_STUDY_BINSEARCH.md](./CASE_STUDY_BINSEARCH.md) | Binary search + insertion sort ported from C: bugs caught, size cost, mutation score, honest assessment |
| [CASE_STUDY.md](./CASE_STUDY.md) | A legacy date/text module rewritten in Axon: check → test → prove → mutate → equivalence oracle, and what 5k lines would need |
| [STUDY.md](./STUDY.md) | A synthetic 720-function / 5,000-line study: does the toolchain scale, and how many planted bugs each tier catches |
| [REWRITE.md](./REWRITE.md) | Real rewrites: cJSON's parser core and md4c's entity/escaping foundation, both verified against the compiled originals |
| [BENCHMARK.md](./BENCHMARK.md) | Controlled experiment: the same model in Rust, Rust + verification tools, and Axon, graded by hidden tests |
| [CHANGELOG.md](./CHANGELOG.md) | How the design evolved, and which experiment motivated each change |
| [LICENSE-MIT](./LICENSE-MIT), [LICENSE-APACHE](./LICENSE-APACHE) | Dual license: MIT or Apache-2.0, at your option (see [License](#license)) |

## Quick start

```sh
python3 axon.py check   examples/basics.ax          # types, effects, exhaustiveness, named args -> JSON
python3 axon.py test    examples/basics.ax          # unit tests + property tests of every contract
python3 axon.py verify  examples/binsearch.ax       # re-verify only what changed since last verify
python3 axon.py prove   examples/v06.ax             # prove contracts exhaustively over their (domain ...)
python3 axon.py evidence examples/binsearch.ax      # per contract: proved, tested (n cases), assumed or unchecked
python3 axon.py mutate  examples/basics.ax          # are the contracts strong enough? (mutation score)
python3 axon.py context examples/binsearch.ax sort  # minimal text needed to edit `sort`
python3 axon.py diff    examples/csv.axs --rev HEAD~1   # what an edit changed: smallest differing input, weakened specs
python3 axon.py impact  examples/binsearch.ax sort  # what an edit to `sort` would break (dependents, tests)
python3 axon.py run     examples/basics.ax gcd 12 18
python3 axon.py hash    examples/dedup.ax           # content hashes, duplicate detection
python3 axon.py render  examples/binsearch.ax       # optional human-readable view
python3 axon.py test    examples/buggy.ax           # watch all 6 bugs get caught
python3 axon.py rust    examples/binsearch.ax out/bs && (cd out/bs && cargo test)   # compile to Rust
python3 axon.py test    examples/stdlib/main.axs      # modules: main.axs imports stdlib/{lists,strings,numbers}.axs
python3 axon.py impact  examples/stdlib/main.axs lists.max2  # cross-module dependents (numbers.sum_list)
python3 tools/check_modules_bad.py                   # negative module suite: cycle/missing/clash/private -> 4/4
python3 tools/check_all.py --quick                   # the regression gate without difftest/cargo (~10 min)
python3 tools/check_all.py                           # the full gate (~35 min; needs z3 and cargo)
python3 tools/recheck_cvc5.py                        # asks a second solver about every proof (needs z3 and cvc5)
python3 tools/second_prover.py                       # compares `prove` with a second prover, written separately
python3 tools/tour_page.py                          # builds the tour of the language for the browser (showcase/tour)
python3 tools/station_mistakes.py                    # plants every small mistake in examples/station.axs: who notices it, and what would happen
```

**Continuous integration** ([`.github/workflows/ci.yml`](./.github/workflows/ci.yml)): every push
and pull request runs the quick gate once per supported z3 (4.9.0, the minimum; 4.13.4; 5.4.1) and
once without z3, plus the full gate (interpreter-vs-Rust difftest and `cargo test` of every
transpilable example). A nightly job runs the prover fuzzer with a date-derived seed. Each job
writes its gate report to the run summary and uploads the JSON as an artifact.

## What it looks like

Since v0.8 you write Axon in a familiar **surface syntax** ([SURFACE.md](./SURFACE.md), `.axs` files) that translates
to the verified core shown below:

```rust
fn bsearch(xs: List<Int>, key: Int) -> Found
    requires is_sorted(xs)
    ensures match result { At(i) => xs[i] == key, Missing => !xs.contains(key) }
{
    var lo = 0
    var hi = xs.len()
    while lo < hi {                      // termination measure inferred and checked: hi - lo
        let mid = lo + (hi - lo) / 2
        if xs[mid] == key { return At(mid) }
        if xs[mid] < key { lo = mid + 1 } else { hi = mid }
    }
    Missing
}
```

The core form (S-expressions):

```lisp
(fn gcd
  (params (a Int) (b Int)) (returns Int) (effects)
  (requires (>= a 0) (>= b 0))
  (ensures (>= result 0))
  (body (if (= b 0) a (gcd :a b :b (mod a b)))))      ; named: a and b share a type

(type Found (At (index Int)) (Missing))              ; no -1 sentinel

(fn bsearch
  (params (xs (List Int)) (key Int)) (returns Found) (effects)
  (requires (is-sorted xs))
  (ensures (match result                              ; must handle every case
             (case (At i)    (= (get xs i) key))
             (case (Missing) (not (contains xs key)))))
  (body (loop (vars (lo Int 0) (hi Int (len xs)) (found Found (Missing)))
          (invariant (<= lo hi))                      ; (abridged; see examples/binsearch.ax)
          (decreases (- hi lo))                       ; termination is checked
          (until (or (>= lo hi) (is-at found)))
          (with (mid (+ lo (div (- hi lo) 2))) (v (get xs mid)))
          (next (if (< v key) (+ mid 1) lo)
                (if (> v key) mid hi)
                (if (= v key) (At mid) (Missing)))
          (result found))))
```

Each function states everything about itself in one place: its types, its **effects** (pure by default; declared only when impure), its **preconditions** and its **postconditions**. To use `gcd` you never need to read its body.

## Features at a glance

| Feature | Prevents |
|---|---|
| Purity by default; `(effects ...)` only when impure, inferred and checked | Hidden I/O and failure |
| `requires` / `ensures`, checked at runtime and by property tests | Silent semantic errors |
| `loop` with a checked `decreases` (without one: a warning, and nothing is proved), optional `invariant` | Infinite loops, stack overflow, off-by-one |
| Sum types + exhaustive `match`; `_` is expanded and warns what it hides | Forgotten cases, sentinel values |
| Typed failure `(effects (fail T))` → `Result<_, T>` | Stringly-typed errors, forgotten error handling |
| `clock`, `random`, `fs`, `net` effects, simulated in tests, `--record` / `--replay` | Flaky or untested code at the edges |
| `with-resource` RAII: release runs even on `fail` | Leaked files, forgotten cleanup |
| Named arguments, required when parameters share a type | Swapped arguments |
| Content hashes (names excluded) | Rename churn, duplicate helpers |
| JSON diagnostics with AST path + `fix` | Guessing what to change |
| `mutate`: mutation testing of contracts | Specs too weak to catch bugs |
| `W_WEAK_COVERAGE` | "Passed" tests that tested almost nothing |
| `context`: minimal headers for an edit | Reading whole files |
| `impact`: what an edit breaks (transitive dependents, affected tests) | Not knowing the blast radius of a change |
| `diff`: the smallest input on which old and new code differ, and contracts or tests that got weaker | Unnoticed behaviour changes; passing a check by weakening it |
| `verify`: hash-keyed incremental re-verification of only what changed | Re-running the whole suite on every edit |
| `prove`: bounded exhaustive over `(domain ...)`; unbounded inputs via an SMT backend (z3: Int/Bool/Str/List/U64/Float, tuples, records, sum types, recursion, loops) | Sampling instead of knowing a contract holds |
| `fails if` next to `effects fail`: when a function fails, checked in both directions; `try f(x)` makes the failure a value | A failure that callers do not know about, or one that is swallowed |
| `model`: every state that a small number of steps can reach, over the program's own functions, with the shortest way to a mistake | A mistake that needs a certain order of events: a lost answer, a second request, two writers |
| `invariant` on a type, checked wherever a value is made, used by the random tests and by `prove` | A change that breaks a rule which is written down somewhere else |
| `evidence`: how each contract was established, and the weakest link it relies on | "OK" that means 300 random cases, or nothing |
| `??` holes and `assume "..."`: unknowns that every report lists | Guesses that look like decisions |
| Minimal counterexamples (shrunk) | Debugging from oversized failing inputs |
| `rust`: transpile to safe Rust (no `unsafe`, no lifetimes) | Choosing between verification and performance |

## What the toolchain gives the LLM

From `buggy.ax`, every defect comes back as structured, actionable JSON:

```json
{"code": "E_EFFECT", "message": "body performs undeclared effect 'io'",
 "path": "fn:log-double/body/1", "fix": "declare it: (effects io)"}

{"code": "E_UNBOUND", "message": "unknown function 'sum-frm'",
 "path": "fn:total/body", "fix": "did you mean 'sum-from'?"}

{"fn": "clamp", "status": "counterexample", "input": {"x": "1", "lo": "0", "hi": "0"}, "minimal": true,
 "error": {"code": "E_ENSURES", "message": "postcondition of 'clamp' violated: (<= result hi)", "result": "1"}}

{"fn": "average", "status": "counterexample", "input": {"xs": "(nil ?)"},
 "error": {"code": "E_REQUIRES", "message": "precondition of builtin 'div' violated: divisor != 0"}}

{"code": "W_NAMED_REQUIRED", "path": "fn:clamp-score/body",
 "message": "'clamp' has several parameters of type Int; positional arguments could be swapped without a type error",
 "fix": "write (clamp :x s :lo 100 :hi 0)  (check that each value goes to the intended parameter)"}

{"code": "E_NONEXHAUSTIVE", "path": "fn:reply-value/body",
 "message": "match on Reply does not handle: Denied", "fix": "add (case (Denied reason) ...)"}
```

And `mutate` reports where the *spec* is too weak, which no ordinary test can show:

```json
{"fn": "fizz", "score": 0.33, "survivors": [{"path": "fn:fizz/body/3/1/1/2", "mutation": "3 -> 4"}, "..."],
 "fix": "no contract, test or caller noticed these changes: strengthen (ensures ...), add a (test ...), or confirm the mutant is equivalent"}
```

The *path* points to the exact AST node (`body/1` = the second element of the body form), so the fix is a precise edit, not a guess.

Content hashing (`dedup.ax`): `max-of(a,b)` and `bigger(left,right)` have the same hash because names and docs are not part of a function's identity. Their callers `max3-a` and `max3-b` also hash equally.

## Honest status

This prototype demonstrates the *shape* of the idea, not a production language. The main deliberate shortcuts:

- `Int` is **64-bit signed in both backends** (i64): overflow is an `E_OVERFLOW` error in the
  interpreter with the exact message compiled Rust panics with, and `tools/difftest.py` compares
  outcomes — values *and* errors — on every transpilable example (ToDo P0-2, v0.64;
  `examples/semantics.axs` pins the semantics under both `test` and `cargo test`). `U64` is `u64`
  (wrapping, for hashes and checksums). Contracts run in debug builds only unless
  `--features contracts`. Generated sort and search code run on par with C and hand-written safe
  Rust; see RUST_BACKEND.md.
- Contracts are verified by **property testing plus runtime checks**, and by **`prove`** in two ways:
  over an explicit `(domain ...)` by bounded exhaustive verification, and over unbounded inputs by
  an **SMT backend** (optional: `pip install "z3-solver>=4.9.0"`; an older z3, e.g. Ubuntu's
  `python3-z3` 4.8.12, is treated as missing because its timer can deadlock — without z3, `prove`
  answers `unbounded` and only the bounded
  `(domain ...)` prover can say "proved", and `AXON_NO_Z3=1` simulates that) that proves contracts
  for the Int/Bool/Str/List/U64/Float
  fragment, structural recursion (with termination), and `while` loops with `invariant`/`decreases`
  clauses (ToDo P0-1, v0.63). Every SMT "refuted" carries a counterexample that is **replayed in the
  interpreter** and must actually fail, and the hand-written symbolic provers are kept only as a
  cross-check — they may never be the only reason for "proved". See DESIGN.md §6 and §16.
- Sum types and records (single-constructor types with named fields) exist, including **recursive,
  mutually recursive and generic** types — `type Tree<T> = ...`, `type Result<T, E> = ...`,
  `type Box<T> { value: T }` (v0.66, ToDo P1-4 part 1; see `examples/generic_types.axs` and the
  must-not suite in `examples/generic_bad/`). Functions may be generic (`fn f<T>(...)`, v0.33).
  Functions are values (v0.79): `Fn(A) -> B` types, lambdas, closures and named functions, in both
  backends. Type parameters can be constrained (`T: Ord`, v0.80). Iteration uses a verified `loop`
  form; values are immutable (the interpreter and Rust update lists in place only when no one can
  observe it, v0.86–v0.87).
- Self tail calls run in constant stack; other recursion may go 100,000 calls deep (v0.81, v0.88).
- C functions can be called from both backends through `(extern ... (c "symbol" "library" ...))` (v0.82).
- **Modules and imports** (v0.65, ToDo P1-3): a file is one module; `import mod` / `(import mod)`
  loads a file relative to the importing one, imported functions are called qualified (`mod.f`),
  `pub` marks them importable, and every command works on the whole import graph — with
  `E_IMPORT_CYCLE` / `E_IMPORT` / `E_DUPLICATE` / `E_PRIVATE` for cycles, missing modules, name
  clashes and private access (negative suite in `examples/modules_bad/`, run by
  `tools/check_modules_bad.py`). The stdlib is split across `examples/stdlib/{lists,strings,numbers}.axs`
  with its tests in `examples/stdlib/main.axs`; hashing is module-independent — moving a function to
  another module does not change its hash.
- A `Float` type (v0.53, 64-bit IEEE-754 in both the interpreter and compiled code) with polymorphic
  arithmetic and `to_float`; the SMT backend verifies Float contracts over IEEE-754 doubles
  (proofs assume non-NaN inputs; `match`/sum types and calls to other functions report "unbounded").
- Mutation testing can't recognize equivalent mutants; the author judges survivors.
- The md4c rewrite (`examples/md4c_text.axs`) is exact on its 83-construct corpus, but differential
  fuzzing against the compiled md4c found escaping bugs (single quotes, backslashes, URLs) that are
  now fixed; ~26/400 fuzz inputs still diverge on deeper CommonMark rules (nested-paren URLs,
  empty/nested code spans, block-level HTML, tables, some list/emphasis edge cases). See REWRITE.md.
- Strings are immutable, but concatenation (`s1 + s2`) now builds a **rope** in the interpreter (v0.56;
  effective in loops since v0.57), so renderers that append in a loop are O(n), not O(n²). Since v0.87 the Rust backend appends to a
  growable `String` in loops, so compiled string building is linear too (`bench/perf.py`).
- Code is stored as text files of canonical S-expressions. The intended design is a content-addressed store edited through structural operations.
- Mutual recursion falls back to name-based hashing.

## Does it work? (measured)

A controlled benchmark ([BENCHMARK.md](./BENCHMARK.md)) had the same model solve 19 logic-heavy tasks (2,776 hidden
test cases) in plain Rust, in Rust with proptest/clippy/cargo-mutants, and in Axon.

- **Correctness:** every setup passed **100%** of the hidden cases. The tests are not weak: single-point mutants of
  the round-2 Rust solutions were rejected 34 of 37 times (92%).
- **Cost:** in the original S-expression syntax Axon took about 2× Rust's implementation tokens. In the surface
  syntax (v0.8+) the gap shrank to 9–15%: 3,638 (v0.9) and 3,842 (v0.83) tokens against Rust's 3,332 on the same
  7 tasks. Plain Rust still needed the fewest tool runs (8, against 11–14).
- **Learnability:** a fresh model given only the 2,412-token cheat sheet [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md)
  (no other docs, no examples) passed all 1,078 hidden cases of round 2 (v0.83, "round 2d").
- **Small local models:** a 14B model on a 16 GB consumer GPU could not get from the cheat sheet alone to
  working Axon — 0/7 compile with one checker-feedback pass, 4/7 with a worked example and four passes; a
  30B MoE (Qwen3-Coder-A3B, CPU-offloaded) reaches one fully-correct task (wrap_text 144/144) but stays far
  from the frontier 7/7 (rounds 3–4 in [BENCHMARK.md](./BENCHMARK.md); raw data in `benchmark/results/round*-local*`).
- **What it does not show:** on small, well-specified tasks the model made essentially no bugs in any setup, so
  verification had nothing to catch; Axon brings no measurable benefit there. Its remaining case is maintenance
  at scale (large codebases, refactoring, evolving specs), which is not yet measured.

## License

Axon is licensed under either of

- Apache License, Version 2.0 ([LICENSE-APACHE](./LICENSE-APACHE) or <https://www.apache.org/licenses/LICENSE-2.0>)
- MIT license ([LICENSE-MIT](./LICENSE-MIT) or <https://opensource.org/licenses/MIT>)

at your option.

**Your programs are yours.** Code you write in Axon, and the Rust code `axon.py rust` generates from it
(including the `ax_*` runtime helpers copied into every generated crate), is not covered by these terms: you
may license it however you like.

**Contributions.** Unless you explicitly state otherwise, any contribution intentionally submitted for
inclusion in Axon by you, as defined in the Apache-2.0 license, shall be dual licensed as above, without any
additional terms or conditions.
