# Axon → Rust backend

`axon.py rust FILE OUTDIR` turns a checked Axon module into a Cargo crate (`Cargo.toml` + `src/lib.rs`). Axon remains the language I write and verify in; Rust provides native speed, memory safety, Cargo and crates.io.

```sh
python3 axon.py rust examples/binsearch.ax out/binsearch
cd out/binsearch
cargo test                          # Axon (test ...) forms + all contracts, invariants, measures
cargo build --release               # contracts compiled out (zero cost)
cargo build --release --features contracts   # contracts kept in release
```

Only modules that pass `axon.py check` are transpiled. A module with errors is refused, with the usual JSON diagnostics.

## Why transpile to Rust instead of compiling directly

| Axon provides | Rust provides |
|---|---|
| Contracts, termination measures, effects, mutation testing, named arguments, exhaustive `match` without catch-all, LLM-oriented diagnostics | Native performance, memory safety, ownership-based resource safety, a mature optimizer (LLVM), Cargo, crates.io, tooling |

Axon's semantics map onto **safe** Rust without any `unsafe` and without a single lifetime annotation: values are immutable, there is no aliasing of mutable state, and effects are explicit. These are the hard parts of Rust for an LLM, and the generated code never needs them.

## Translation

| Axon | Rust |
|---|---|
| `Int` | `i64`, with `overflow-checks = true` forced in the release profile: overflow **panics**, it never wraps |
| `Bool`, `Unit` | `bool`, `()` |
| `U64` | `u64` with `wrapping_add`/`wrapping_sub`/`wrapping_mul`/`wrapping_neg`; `shl`/`shr` via `ax_ushl`/`ax_ushr` (shift count checked, high bits dropped, logical right shift) |
| `Float` | `f64`; `min`/`max` via `ax_fmin`/`ax_fmax`, which follow Python's `min`/`max` on `NaN` and `-0.0` |
| `Str` | `Rc<str>` (cheap clone); inside loops, a string that is only appended to becomes a `String` ("String mode", below) |
| `(List T)` | `Rc<Vec<T>>`; inside loops, eligible list variables become a plain `Vec<T>` ("Vec mode", below) |
| `(type T (C (f X))...)` | `#[derive(Clone, Debug, PartialEq)] enum T { C(X), ... }`; fields of declared types are `Rc<...>`, so recursive types work |
| constructor call (positional or named) | `T::C(args...)` in declaration order |
| `match` | `match &x { T::C(b) => { let b = b.clone(); ... } }`: exhaustive in Rust too, no `_` arm generated |
| generic `fn f<T>` | `pub fn f<T: Clone + PartialEq + Debug + AxShow>`, plus `PartialOrd` when `T` carries the Comparable constraint; call sites are inferred |
| `fn` with `(effects)` or `(effects io)` | `pub fn f(...) -> R`; `io` is erased (`print` → `println!`) |
| `fn` with `(effects fail)` | `pub fn f(...) -> Result<R, AxFail>`; calls to it get `?`; `(fail msg)` → `return Err(AxFail(msg))` |
| `fn` with `(effects (fail T))` | `pub fn f(...) -> Result<R, T>` (T is the declared enum); `(fail v)` → `return Err(v)`; calls get `?` |
| `File` (resource) | `Rc<AxFile>` where `AxFile` wraps `std::fs::File`; `open` → `ax_open`, `read` → `ax_read`, `close` → `ax_close` |
| `(with-resource H ACQUIRE BODY RELEASE)` | a block binding `H`, plus an `AxGuard` whose `Drop` runs RELEASE — so the resource is released on any exit (return, `?`, panic) |
| `requires` | `ax_check!(cond, "precondition of f violated (caller is to blame): ...")` at entry |
| `ensures` | `let result = { body }; ax_check!(...); result` |
| `loop` | `loop { invariants; if until { break result; } measure check; with...; next temporaries; rebind }` |
| `shl`, `shr` on Int | `ax_shl`/`ax_shr`: the shift count must be in 0..63, and a left shift that loses bits panics like any other i64 overflow (Rust's own `<<` would silently drop them) |
| `div`, `mod` | `ax_div`, `ax_mod`: **floor** semantics (like Axon), panic on zero divisor |
| `fdiv` (surface `/`) | Int: `ax_quot` (truncating); Float: `ax_fdiv`, which panics on a zero divisor like the interpreter instead of returning IEEE `inf`/`NaN` |
| `get` | `ax_get`: bounds-checked, panics with the precondition message |
| `push`, `set` | `ax_push`, `ax_set`: `Rc::make_mut`, in place when uniquely owned; `ax_vpush`, `ax_vset` on Vec-mode variables (see below) |
| `(test name e)` | `#[test] fn t_name() -> Result<(), AxFail> { assert!(e); Ok(()) }` |
| doc + content hash | `/// Axon: \`name\` #hash [effects]` on every function, for traceability back to the source |

Identifiers are mangled (`is-sorted` → `is_sorted`, Rust keywords get a trailing `_`). The output is formatted with `rustfmt` when available.

### Names (v0.90, ToDo P3-7)

The surface translator gives each reassignment of a variable a new core name (`best` → `best__1`)
and renames a user function that collides with a builtin (`max` → `max__0`). The generated Rust
uses the names as written. A version is plain Rust shadowing (`let best = best + 1;`,
`let mut out: String = String::from(&*out);`) wherever that cannot change which binding a name
refers to. Otherwise it becomes `best_1`. That happens when the new binding would hide another
variable still referenced in its scope, including the emitter's hidden references: loop variables
are reassigned at the end of each iteration, and parameters at each tail self call. A renamed
function keeps its written name unless a local somewhere in the module has that name. Contract
messages and the `/// Axon:` doc comments show the written names too. The gate checks that no
generated crate contains a `name__N` identifier. Over the examples, 177 versions are shadowing,
22 are `x_N`, and 10 functions got their names back.

### Contracts: debug by default, optional in release

`ax_check!` is active when `cfg!(any(debug_assertions, feature = "contracts"))`. So contracts run in `cargo test` and debug builds, and compile to nothing in `cargo build --release`, unless you build with `--features contracts`. Loop measures follow the same rule. Builtin preconditions (`get` bounds, zero divisor, `range` of a negative number) are **always** checked, because they protect memory safety and correctness, not just the spec.

### Ownership strategy: "functional but in place"

Axon lists are immutable, and `(push xs x)` returns a new list. A naive translation copies the whole vector on every `push`. Instead:

1. `ax_push` takes the list **by value** and calls `Rc::make_mut`, which mutates in place when the reference count is 1 and copies only when the list is shared.
2. The emitter **moves** a variable into its last use instead of cloning it, so the count really is 1. `uses(name, expr)` counts how often a variable may be consumed along one execution path. The branches of `if`/`match` take the maximum. A use in a nested loop's *initial values* counts once, since they run once; a use in any other clause of a nested loop counts as "many". Axon's no-shadowing rule makes this syntactic count exact.
   - Function parameters used once in the body (and not in `ensures`) are moved.
   - Within a loop iteration, the `with` bindings and `next` values are separate statements evaluated in order. A variable is moved in the **last statement that mentions it**, if it occurs there exactly once: earlier statements have finished borrowing or cloning it, and loop variables are rebound right after.
   - Loop variables used once in `result` are moved into the `break`.
   - Everything else is borrowed in read positions (`len`, `get`, `=`, `show`, `concat`, `match` scrutinee) or cloned (an `Rc` refcount increment).

Example: Axon's `(if here (push (push acc x) v) (push acc v))` becomes `if here { ax_push(ax_push(acc, x), v) } else { ax_push(acc, v) }`, with `acc` moved in both branches, so the vector grows in place.

This is the idea behind Koka's and Lean's "functional but in-place" reuse, done here as a simple syntactic analysis in the emitter.

### Vec mode: list loop variables without `Rc`

In-place `Rc::make_mut` was not enough for tight loops. A list threaded through `set` on every iteration still costs a reference-count check plus a double indirection (Rc → Vec → buffer) per access, and LLVM cannot hoist them. That made the generated insertion sort about 5.5× slower than C, while hand-written safe Rust (with bounds and overflow checks) matched C.

So a list loop variable is represented as a **plain `Vec<T>`** inside the loop when all of these hold:

1. its `next` value threads it through `set`/`push` (or a nested loop, or an `if` of those);
2. on the per-iteration path (`until`, `with`, `next`) it is only **borrowed** by `get`/`len`, except for one final move in the last statement that mentions it;
3. contract-only clauses (`invariant`, `decreases`) may use it freely: there it is wrapped in a fresh `Rc` (a copy), which costs something only when contracts are enabled.

It is unwrapped once on entry (`Rc::unwrap_or_clone`, free when uniquely owned) and wrapped once on exit (`Rc::new`, O(1)). Nested loops pass the `Vec` straight through. Otherwise it stays `Rc`, which is always correct. Examples from the adversarial test module: a `push` accumulator and an in-place `reverse` become `Vec`. Kept as `Rc` (correctly): a list passed to a function every iteration, a list compared with `=` in `until`, and a list both moved and borrowed in the same statement (which Rust would reject anyway).

### Recursion depth (v0.88, ToDo P2-5)

The interpreter allows 100,000 nested calls. Compiled code recurses on the native stack, which
the test threads of `cargo test` (2 MiB by default) exhaust after a few thousand frames in debug
builds. `axon.py rust` therefore also writes `.cargo/config.toml` with `RUST_MIN_STACK = 1 GiB`
(a virtual reservation). 128 MiB measured enough for 100,000 frames of the recursive functions in
`examples/deep_recursion.axs`, including closures passed to `any`/`fold`. `tools/difftest.py` runs its
cases in a thread with a 1 GiB stack for the same reason. Code that calls deep recursion from its own
threads must give them a large enough stack.

### String mode: appending to a Str loop variable (v0.87, ToDo P2-5)

`Rc<str>` cannot grow, so `s = s + x` in a loop copied the whole string every time: building a
string was quadratic (`bench/perf.py` `str_append`: 38.7 s for 800,000 appends). A Str loop
variable is now a **`String`** inside the loop when all of these hold:

1. its `next` value appends to it: `s + x`, `concat(s, x)`, under `if`, and through the `let` chains
   the surface translator produces for several appends in one iteration
   (`(let s1 (if c (+ s "\n") s) (let line ... (+ s1 x)))`);
2. on the per-iteration path it is only borrowed by `len`/`get`/`slice`, except for the final move;
3. contract-only clauses may use it (a copy, only when contracts are enabled).

Each append is `push_str` on the moved `String` (amortized O(1)). The variable is copied into an
`Rc<str>` once when it leaves the loop. Kept as `Rc<str>`: an alias of the old value (`t = s`) and a
self-concatenation (`s + s`); see `examples/inplace.axs`. `str_append` at 800,000 appends: **0.0103 s**
(t(4n)/t(n) = 3.81).

Generated inner loop of the insertion sort:

```rust
let mut b: Vec<i64> = a;                       // moved in from the outer loop, no copy
loop {
    if (j == 0) || (ax_get(&b, j - 1) <= x) { break ax_vset(b, j, x); }
    let prev: i64 = ax_get(&b, j - 1);
    let __ax_n21: Vec<i64> = ax_vset(b, j, prev);   // b moved, written in place
    ...
}
```

The helpers are `#[inline(always)]`, and their panic paths sit in a `#[cold]` function so they don't block optimization.

## Verification of the backend

1. **Axon's own tests in Rust.** All `(test ...)` forms become `#[test]`s. Results: `basics` 8/8, `binsearch` 8/8, `binsearch_recursive` 4/4, `dedup` (no tests) builds.
2. **Differential testing** (`tools/difftest.py FILE [N]`): every pure function runs on the same random inputs (filtered by `requires`) in the interpreter and in the compiled crate, and the printed results are compared.

   | Module | Cases | Mismatches |
   |---|---|---|
   | basics | 250 | 0 |
   | binsearch | 500 | 0 |
   | binsearch_recursive | 650 | 0 |
   | dedup | 200 | 0 |
   | corner cases (negative `div`/`mod`, recursive `Tree`, nested `show` of strings/bools/trees) | 600 | 0 |
   | Vec-mode adversarial cases (push accumulators, in-place reverse, escapes to functions, `=` in `until`, nested loops, lists of lists) | 700 | 0 |

   Separately, `fail` → `Result` + `?` was checked: `use_safe(1, 0) == Err(AxFail("zero"))`.
3. **Bugs stay caught.** `binsearch_buggy`: the out-of-bounds bug that *silently returns 5* in C **panics** in the generated Rust (`precondition of builtin 'get' violated: 0 <= index < len (index 5, len 5)`). `buggy.ax` is refused at transpile time (4 static errors).

## Benchmark (`bench/run.sh`)

Workload: insertion-sort N values `(i*7919) mod 10007`, then M binary searches; every implementation prints the same checksum (`hits`).

| Implementation | N | M | Sort | Searches | Hits |
|---|---|---|---|---|---|
| C, `gcc -O2` | 5000 | 1,000,000 | 0.0032 s | 0.050 s | 499,650 |
| Rust generated from Axon, release | 5000 | 1,000,000 | **0.0022 s** | **0.031 s** | 499,650 |
| Rust generated from Axon, `--features contracts` | 500 | 10,000 | 0.0007 s | 0.0081 s | 500 |
| Axon interpreter (contracts always on) | 500 | 10,000 | 10.8 s | 162 s | 500 |

At N = 50,000 (sort only, the O(N²) part): C 0.306 s, hand-written safe Rust 0.239 s, generated Rust **0.229 s**.

Reading the numbers honestly:

- **Generated Rust is on par with C and with hand-written safe Rust** for both sort and search. It came out slightly faster than C on this machine; don't read more into that than "on par". All versions do the same work and print the same checksum.
- **How the sort got there**, as measured during the fix:

  | Generated sort, N = 5000 | Time | vs C |
  |---|---|---|
  | v0.3: `insert` rebuilt the list on every insertion | 0.036 s | ~10× slower |
  | + `set` builtin, shifting algorithm, in-place `Rc::make_mut` | 0.0177 s | ~5.5× slower |
  | + inlined helpers, cold panic paths | 0.0142 s | ~4.5× slower |
  | + **Vec mode** for list loop variables | **0.0022 s** | on par |

  Hand-written safe Rust with bounds checks *and* overflow checks ran at 0.0026 s, which showed that the remaining gap was generated-code overhead (refcount checks and double indirection), not the cost of safety.
- **Contracts cost real time when enabled:** the sort's invariant `(is-sorted-prefix a i)` is O(N) per outer iteration, and every `bsearch` re-checks `(is-sorted xs)`. Checked runs therefore use a smaller workload; release builds drop contracts by default.
- **Interpreter vs compiled, same workload, both with contracts:** about **15,000× faster** compiled for the sort and **20,000×** for the searches. The interpreter's `set` copies the list (it is the simple reference semantics), which also makes it a good oracle for differential testing.

## Limitations

- `Int` is `i64`, not unbounded. Values beyond i64 panic instead of producing wrong results, but programs that rely on big integers behave differently. Integer literals outside i64 are rejected (`E_RUST_RANGE`).
- Deep recursion uses the Rust stack (no `E_DEPTH` diagnostic; a stack overflow aborts). Use `loop`.
- Moving and Vec mode are decided syntactically; when in doubt the emitter clones or keeps `Rc`, which is correct but may copy a list on `push`/`set`.
- Property testing and mutation testing still run on the Axon side; the Rust crate gets unit tests and contract checks.
- Mutual recursion, type parameters and FFI are not covered (Axon doesn't have them yet).
- The output is valid, formatted Rust, but it is generated code: edit the `.ax` source, not `lib.rs`.

## Files

| File | Purpose |
|---|---|
| [axon_rust.py](./axon_rust.py) | The backend (~470 lines) |
| [tools/difftest.py](./tools/difftest.py) | Differential tester: interpreter vs compiled Rust |
| [bench/](./bench) | `bench.c`, `main.rs` (Rust driver), `bench_axon.py`, `run.sh` |
