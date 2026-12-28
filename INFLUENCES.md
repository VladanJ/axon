# Influences

Axon has almost no original ideas. Its value is in **which** proven ideas were combined, and in judging each one by a single criterion: *does it make an LLM author more efficient or more correct?*

Below, each language lists what was borrowed, how Axon uses it, and what was deliberately **not** taken. Features marked *(planned)* are in the design but not yet in the prototype.

---

## Lisp family: Lisp, Scheme, Clojure, Racket

| Borrowed | In Axon |
|---|---|
| S-expressions as the canonical (intermediate) form | All code is `(head args...)` under the hood: no precedence, no indentation rules, unambiguous parsing; the surface syntax (v0.8, below) compiles to it |
| Code is data | The program is a tree, so diagnostics address nodes by path (`fn:clamp/body/3/2`) |
| Prefix operators | `(+ a b)`, `(<= lo hi)`: the structure is always explicit |
| Kebab-case identifiers | `sum-from`, `is-sorted` |
| Persistent (immutable) collections, from Clojure | `push` returns a new list; values are never mutated |
| `do` for sequencing, from Clojure (`progn`/`begin` elsewhere) | `(do e1 ... en)` |
| Contracts with **blame**, from Racket | A `requires` violation blames the *caller* (path = call site); an `ensures` violation blames the *function* |

**Not taken:** macros (they destroy locality: code no longer means what it says), dynamic typing, `nil` punning.

## Unison

| Borrowed | In Axon |
|---|---|
| Content-addressed code: a definition *is* the hash of its normalized AST | `hash(fn)` = SHA-256 of the canonical form; names and docs excluded |
| Dependencies referenced by hash, not name | Calls inside a hashed body become `@<callee-hash>` |
| Renaming is free; duplicates are detectable | `axon.py hash` reports `max-of` and `bigger` as the same function |
| A codebase as a database, not text files *(planned)* | A content-addressed store with structural edits |

## Eiffel

| Borrowed | In Axon |
|---|---|
| Design by Contract | `(requires ...)` / `(ensures ...)` on every function |
| `Result` as the name of the return value in postconditions | `result` in `ensures` |
| Runtime checking of contracts | Every call checks its contracts |

## Dafny (also Why3, Boogie)

| Borrowed | In Axon |
|---|---|
| `requires` / `ensures` as part of the signature, meant for machine verification | The same keywords and meaning |
| Loop `invariant` | `(invariant ...)` in `loop`, checked every iteration |
| `decreases` termination measures | Mandatory `(decreases M)` in every loop; `E_DECREASES` when it fails to shrink |
| Pure, first-order specification functions | Helpers like `is-sorted` and `is-permutation` used inside contracts |
| Static proof with an SMT solver (Z3) | `axon.py prove` proves contracts over unbounded inputs (obligations, induction, modular calls since v0.70); `verify` re-proves only what changed |

## SPARK / Ada

| Borrowed | In Axon |
|---|---|
| A deliberately restricted language subset so everything is verifiable | No exceptions, no aliasing, no mutation, no implicit conversions |
| `Pre` / `Post` contracts plus loop invariants and variants | The same trio: `requires/ensures`, `invariant`, `decreases` |

## Koka (also Eff, Frank)

| Borrowed | In Axon |
|---|---|
| Effect types in function signatures | `(effects ...)` declared only when impure; purity is the default (`(effects)` = pure) |
| Effect **inference** for bodies, checked against the declaration | The checker infers effects, including callees', and reports the first offending node |
| Effect polymorphism for higher-order functions *(planned)* | Effects that flow through `map`/`fold` |
| User-defined effects and handlers *(planned)* | `state`, `async`, and custom effects |

## Haskell

| Borrowed | In Axon |
|---|---|
| Purity by default; effects visible in types | Pure unless declared; contracts and tests may not do I/O |
| **QuickCheck**: property-based testing from types | `axon.py test` generates typed inputs for every function, filtered by `requires` |
| Exhaustive pattern matching | ADTs with mandatory full coverage (`E_NONEXHAUSTIVE`; see the ML family row) |

**Not taken:** laziness (hard to predict), implicit resolution (hidden behavior), point-free style
(too dense to reason about reliably). The v0.80 constraints (`T: Ord`, `T: Eq + Show`) are the
explicit slice of typeclasses: declared at each type parameter, enforced at every call site.

## F\* and Lean

| Borrowed | In Axon |
|---|---|
| Specifications and code in one language | Contracts are ordinary Axon expressions |
| Termination by well-founded measure (Lean's `termination_by`, F\*'s `decreases`) | Mandatory loop measures; recursion terminates by automatic structural decrease in `prove` |
| Effects and verification combined (F\*) | Effects are checked together with contracts |

## Rust

| Borrowed | In Axon |
|---|---|
| No `null` | Not in the language |
| Stable, documented error codes (`E0308`) | `E_TYPE`, `E_EFFECT`, `E_DECREASES`, ... |
| Diagnostics that suggest the fix ("help: ...") | The `fix` field in every diagnostic, where computable |
| Machine-readable compiler output (`--error-format=json`) | All Axon tool output is JSON |
| Explicit over implicit: no implicit numeric conversions | Same |
| FFI into existing code | `extern (rust "path")` compiles to a direct call; `extern (c ...)` (v0.82) links a C library in compiled code and runs in the interpreter via `ctypes` (see Python) |

**Since v0.3 Rust is also Axon's compilation target** (see RUST_BACKEND.md): `Result` + `?` for `fail`, `#[derive]`d enums for sum types, `Rc::make_mut` for in-place updates of uniquely owned values, `overflow-checks = true` in release, Cargo features to keep contracts in release, and `cargo test` for Axon tests.

**Not taken (and reversed):** Rust *allows* shadowing (`let x = x + 1`); Axon **forbids** it (`E_SHADOW`), because one name with two meanings in a scope is a classic source of LLM confusion. The borrow checker isn't needed without mutation. Linear/unique types for a future `state` effect are under consideration.

## Blood

[Blood](https://github.com/anomalyco/blood) is a general-purpose language, public since December 2026, that also names coding agents as its users. Read at commit `7c7526c33`: its documentation, examples and parts of its source; not installed or run.
[AXON_VS_BLOOD.md](./AXON_VS_BLOOD.md) compares both languages.

| Borrowed | In Axon |
|---|---|
| A caller must handle or declare every failure (`fails { ... }`, `?`, `catch`); `try f()` makes it a `Result` | `effects fail T` declares it since v0.12; `try f(x)` handles it since v0.111, as a `Result` that `match` has to cover |
| Lints for a swallowed failure | `W_FAILURE_IGNORED` |
| Model checking in the language's own tests: `Model<S, A>` with `init`, `actions`, `step`, `check` (`pkg/verify`) | `model` (v0.112): `init`, `next`, `always`, `reaches`, `ends` |
| Verdicts that do not claim too much: `Proved`, `Bounded`, `Sampled`, `Violated`, `Unknown` | "every reachable state", or "not every state, stopped at the limit"; a search that gives up does not pass |

**Axon's own twist:** `fails if COND` also says *when*, in both directions, tested and where possible proved. Blood's signature says only what may go wrong. In a `model`, contracts and type invariants of the called functions are checked in every state.

**Not taken:** ownership and `move`, services (`needs`, `provide`), several ways to handle one failure (`?`, `??`, `catch`, `try {}`), a large standard library. From its model checker: liveness under fairness, symmetry,
linearizability, and checking real code against a separate model. The last one is less needed here, because a model calls the real functions.

## Elm

| Borrowed | In Axon |
|---|---|
| Compiler errors designed for the reader, with concrete suggestions | "did you mean 'sum-from'?" |
| No runtime exceptions in well-typed code | Failure only through the declared `fail` effect |
| One obvious way to do things | One form per concept, e.g. a single `let` shape |

## Zig

| Borrowed | In Axon |
|---|---|
| "No hidden control flow" | No exceptions, no operator overloading, no destructors, no `break`/`continue`; the only loop exit is `until` |
| "No hidden allocations" (as a spirit) | Every effect is visible in the header |

## Go

| Borrowed | In Axon |
|---|---|
| A single canonical format (`gofmt`) | The canonical S-expression form is also what gets hashed |
| A small language with few concepts | The whole core fits in one page of SPEC.md |

## Python

| Borrowed | In Axon |
|---|---|
| `ctypes` for foreign calls | An `extern` C function (`(c "symbol" "library" ...)`, v0.82) runs in both backends: the interpreter calls it through `ctypes`, compiled Rust links the library and its contracts are checked at the boundary |
| Floor division and modulo semantics | `div` and `mod` |
| Readable block syntax | The `render` command's human-readable view looks Python-like |

**Not taken (anymore):** arbitrary-precision `Int`. Axon started unbounded, then v0.64 made `Int`
a checked 64-bit integer in *both* backends so the interpreter and compiled Rust mean exactly the
same thing: the `(lo+hi)/2` overflow now raises `E_OVERFLOW` with Rust's exact panic text, and
`prove` treats "fits in i64" as a proof obligation.

## WebAssembly (text format)

| Borrowed | In Axon |
|---|---|
| S-expressions as the canonical textual form of a low-level, machine-first IR | The same stance: the textual form is a faithful serialization of the tree |
| Compilation target *(planned)* | Compile Axon to WASM for portability |

## Functional loop forms: Scheme named `let`, Clojure `loop/recur`, SISAL/Lucid

| Borrowed | In Axon |
|---|---|
| Iteration as rebinding loop variables, not mutation | `(next ...)` gives new values for all variables **simultaneously** |
| A loop that yields a value | `(result ...)` |

## ML family: Standard ML, OCaml, F#, and Rust/Swift enums

| Borrowed | In Axon |
|---|---|
| Algebraic data types (sum types with typed fields) | `(type Found (At (index Int)) (Missing))` |
| Exhaustiveness checking of pattern matches | `E_NONEXHAUSTIVE`, with skeleton cases in the `fix` |
| Redundant-case detection | `E_REDUNDANT_CASE` |
| `_` to ignore a field | `(case (Node l _ r) ...)` |
| Capitalized constructors (OCaml/Haskell) | Constructors and types must be capitalized |
| `Option`/`Result` instead of sentinels (Rust `Option`, OCaml `option`) | `bsearch` returns `Found` instead of `-1` |
| First-class function values | `Fn(T, U) -> R` (v0.79): lambdas as values, calls through a value, `Rc<dyn Fn(...)>` in Rust |

**Not taken (deliberately stricter):** the wildcard/default case `| _ -> ...`. ML and Rust allow
it, and it silently absorbs newly added constructors. Axon has no catch-all, so adding a
constructor breaks every `match` until it is handled — even with generics (v0.66). Type parameters
were added later rather than not taken.

## Named arguments: Smalltalk, Objective-C, Swift, Ada, OCaml labels, Python keyword arguments

| Borrowed | In Axon |
|---|---|
| Argument labels at call sites (Smalltalk/Swift `clamp(x:lo:hi:)`) | `(clamp :x s :lo 0 :hi 100)` |
| Named association in any order (Ada `F(Lo => 0, Hi => 9)`, Python `f(lo=0, hi=9)`) | Named arguments in any order, resolved to declaration order |
| Keyword syntax `:name` (Common Lisp, Clojure) | `:lo`, `:hi` |

**Axon's own twist:** named arguments are *required* exactly when a callee has two or more parameters of the same type, the only case where a swap is invisible to the type checker. Swift makes labels mandatory everywhere (more tokens); Python and Ada make them always optional (no protection). Axon spends the tokens only where they prevent a bug.

## Mutation testing: Mothra (1980s), PIT (Java), mutmut (Python), Stryker (JS/C#)

| Borrowed | In Axon |
|---|---|
| Mutation analysis (DeMillo, Lipton and Sayward, 1978): a test suite is adequate if it "kills" small faulty variants | `axon.py mutate` |
| Standard operators: arithmetic, relational, logical, constant replacement, branch swap | Same set (SPEC §6.2) |
| Mutation score | `score` per function and overall |

**Axon's own twist:** the judges are not only unit tests but the *contracts* and the property tests of every transitive caller. Contracts, invariants and measures are never mutated, since they are what is being evaluated. In Axon, mutation testing measures **specification strength**, not just test-suite strength.

## Property-testing health checks: Hypothesis (Python)

| Borrowed | In Axon |
|---|---|
| Hypothesis's `filter_too_much` health check: fail when most generated data is rejected by `assume()` | `W_WEAK_COVERAGE` when > 90% of inputs are rejected by `requires` |

## Interface files: C headers, OCaml `.mli`, Ada package specs, Modula-2 definition modules

| Borrowed | In Axon |
|---|---|
| Separating a module's interface from its implementation | `axon.py context` prints callee **headers** without bodies |
| The interface is enough to use the code | Contracts make headers complete enough to stand in for bodies |

**Axon's own twist:** the interface is *derived* per edit, not maintained by hand, and it's minimal. It contains only the headers relevant to one function, plus its callers. A callee without `ensures` gets its body included, because then the body is its only specification.

## Koka and Lean 4: "functional but in place" (Perceus reference counting)

| Borrowed | In Axon |
|---|---|
| Purely functional updates that reuse memory in place when the value is uniquely referenced (Koka's Perceus, Lean 4's reset/reuse) | The Rust backend moves each variable into its last use and implements `push` with `Rc::make_mut`: in place when the count is 1, a copy only when the list is shared |

## Surface syntax (v0.8): Rust, Swift, Kotlin, Python; SSA compilers

| Borrowed | In Axon |
|---|---|
| Rust/Swift-style blocks, `let`/`var`, `fn ... -> T`, `match` arms with `=>`, closures `\|x\| ...` | `.axs` surface syntax |
| Swift's argument labels at call sites, `name: value` | Named arguments `f(lo: 0, hi: 9)` |
| Kotlin/Rust method-call syntax for free functions (extension functions, UFCS) | `x.f(a)` means `f(x, a)` |
| Rust's truncating `/` and `%` | Surface `/ %` map to `quot`/`rem` |
| Static single assignment (SSA) form from compilers (Cytron et al.) | `var` and assignment are translated to fresh immutable bindings |
| Program slicing (Weiser) | Each loop variable's next value is computed from only the statements it depends on |
| Dafny's inference of `decreases` for simple loops | Termination measures inferred from the loop condition |

## Anti-influences: things C, C++, JavaScript and Java taught me *not* to do

| Source | Problem | Axon's answer |
|---|---|---|
| C | Undefined behavior (out-of-bounds reads return plausible garbage) | Every partial operation has a checked precondition (`get`, `div`, `mod`, `range`) |
| C / Java | Fixed-width integer overflow (the famous `bsearch` bug) | Checked 64-bit: overflowing arithmetic raises `E_OVERFLOW` with Rust's exact panic text, and `prove` treats "fits in i64" as a proof obligation — the bug becomes a loud error instead of silent corruption |
| C / C++ | Preprocessor macros | No macros |
| C++ | Overloading and implicit conversions | One meaning per name |
| JavaScript / Python | Truthiness (`if xs:`) | `if` requires an actual `Bool` |
| Java / C# | Exceptions as hidden control flow | The declared `fail` effect |
| Java / C++ | Inheritance (behavior spread across files) | No inheritance; each function is self-contained |
| Most languages | Statement order inside loops changes meaning | Simultaneous `next` |

---

## The one idea that is (mostly) Axon's own

**Making the LLM the explicit design target.** Every borrowed feature was kept only if it helps an LLM: it saves context, removes ambiguity, makes errors actionable, or lets the tools check the work. This is why diagnostics carry AST paths, minimal counterexamples, previous and current loop state, and are truncated to save tokens. These were tuned from what confused me during the case studies, not from what humans find pleasant to read. The criterion is now measured, not just asserted: BENCHMARK.md round 2d grades models writing Axon from a 3,000-token cheat sheet against Rust with verification tools.
