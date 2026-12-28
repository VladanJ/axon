# Axon and Blood

A comparison with [Blood](https://github.com/anomalyco/blood), another young language that has coding agents among its users: what each is for, how the same things are written, and what Axon took over.

**Basis.** Blood at commit `7c7526c33` (2026-12-28): documentation, examples, and parts of the source. It was **not installed, compiled or run**, so everything about it is what its own documents and code say. The Axon programs below
are checked by `tools/check_docs_blood.py`. No model has been measured writing both languages; nothing here says which one models write better.

## In short

| | Axon | Blood |
|---|---|---|
| Aim | Small functions whose correctness matters: contracts, tests, proofs | A general-purpose language: servers, tools, user interfaces, WebAssembly |
| State | Prototype, one implementation in Python (interpreter, checker, prover) and a compiler to Rust | "Early pre-alpha", "do not use in production"; its own compiler, native code |
| Size | About 13,000 lines | Several million lines of Blood, with libraries for SQL, HTTP, UI and more |
| Memory | Values never change; no pointers, no ownership | Ownership checked at compile time, no garbage collector, no lifetime parameters; its security notes list known gaps |
| Contracts | Tested with random inputs, proved for all inputs where Z3 can, checked at run time | `requires`, `ensures`, `where` on types: checked at run time |
| Order of events | `model` (v0.112) | `pkg/verify`, much larger: liveness, symmetry, linearizability, real code against a model |
| Concurrency, networking, packages | None, except a simulated clock, files and `http_get` | Tasks with scopes, replaceable services, capabilities per package |
| Speed of the tools | A Python program; fine for files of hundreds to some thousands of lines | Incremental checks and cached test results |

They answer different questions. Blood: how does an agent build a whole program quickly? Axon: how does anyone know that a function an agent wrote does what was asked?

## The same things, written in both

| | Axon | Blood |
|---|---|---|
| Function | `fn f(x: Int) -> Int { x + 1 }` | `fn f(x: u64) -> u64 { x + 1 }` |
| Variable | `let` is fixed, `var` can change | `let` can always change |
| Numbers | `Int` (64 bits, overflow is an error), `U64` (wraps), `Float` | `u8`..`u64`, `i8`..`i64`, `f32`, `f64`; overflow is an error |
| Record | `type Point { x: Int, y: Int }`, `Point(x: 1, y: 2)` | `struct Point { x: i64, y: i64 }`, `Point { x: 1, y: 2 }` |
| Variants | `type Shape = Circle(r: Int) \| Empty` | `enum Shape { Circle { r: u64 }, Empty }` |
| Match | `match s { Circle(r) => r, Empty => 0 }` | `match s { .Circle { r } => r, .Empty => 0 }` |
| Option | `Some(3)`, `None`, `unwrap_or(o, 0)` | `.Some(3)`, `.None`, `o ?? 0` |
| Closure | `v.filter(\|x\| x % 2 == 0)` | `v.filter { x => x % 2 == 0 }` |
| Text | `"hi " + name + to_str(n)` | `"hi $name$n"` |
| Changing an argument | Not possible: return the new value | `mut n: T` in the head, `mut n` at the call |
| May fail | `effects fail TooBig` | `fails { TooBig }`, several types possible |
| When it fails | `fails if n > 100` (v0.111) | In a comment |
| Fail | `fail(TooBig(n))` | `fail TooBig { n }` |
| Pass a failure on | `f(x)`, the head says it | `f(x)?` |
| Handle a failure | `match try checked(x) { Ok(v) => v, Err(_) => 0 }` | `try { checked(x)? } catch { TooBig { .. } => 0 }`, `checked(x) ?? 0`, `try checked(x)` |
| Outside world | `effects fs` | `needs { std.sys.Fs }`, replaced in tests with `provide` |
| Contract | `requires n >= 0`, `ensures result >= n` | `requires n >= 0`, `ensures { r => r >= n }` |
| Rule of a type | `type Percent { n: Int } invariant n <= 100`, over several fields too | `type Percent = u64 where self <= 100` |
| Test | `test add: f(1) == 2` | `test "add" { assert f(1) == 2 }` |

### A function that may fail

Axon:

```rust
type TooBig = TooBig(n: Int)

fn checked(n: Int) -> Int
  effects fail TooBig
  fails if n > 100
{
  if n > 100 { fail(TooBig(n)) }
  n
}

fn use(x: Int) -> Int {
  match try checked(x) { Ok(v) => v, Err(_) => 100 }
}
```

Blood (`docs/guide/effects.md`, shortened, MIT licence):

```text
@derive(Copy, Show) struct TooBig { n: u64 }

fn checked(n: u64) -> u64 fails { TooBig } {
    if n > 100 { fail TooBig { n } } else { n }
}

fn use(x: u64) -> u64 {
    try { checked(x)? } catch { TooBig { .. } => 100 }
}
```

Blood shows at the call that it may fail (`?`), which Axon does not. Axon says when it fails, and `prove` shows for all inputs that this is true.

### Every reachable state

Axon:

```rust
model counter {
  init [0]
  next |n| if n < 3 { [n + 1] } else { [] }
  next |n| if n > 0 { [n - 1] } else { [] }
  always |n| 0 <= n && n <= 3
}
```

Blood describes a model as an implementation of a trait (`pkg/verify/model.blood`, shortened):

```text
pub trait Model<S, A> {
    fn init(m: Self, mut out: Vec<S>);
    fn actions(m: Self, s: S, mut out: Vec<A>);
    fn step(m: Self, s: S, a: A) -> Option<S>;
    fn check(_m: Self, _s: S, mut _broken: Vec<FailureId>) {}
}
```

Blood separates the action from its effect, so an action can be named, counted and replayed against real code. Axon has one function per step and calls the program's own functions in it.

## What Axon took over

| Idea | In Blood | In Axon |
|---|---|---|
| A failure is handled or declared | `fails { E }`, `?`, `catch`, `try f()` as a `Result` | v0.111: `try f(x)` as a `Result`. New in Axon: `fails if`, the exact condition |
| A swallowed failure is suspicious | Lints `SilentCatch`, `EmptyCatchSwallow` | v0.111: `W_FAILURE_IGNORED` |
| Search all states of a small model | `pkg/verify` | v0.112: `model` |
| A result says what it covers | `Proved`, `Bounded`, `Sampled`, `Violated`, `Unknown` | `evidence` had such levels since v0.93; models now have "every reachable state" and "not every state" |

## Worth a look later

In the order in which they would help Axon, each only after a measurement shows the need:

1. **Remember test results.** Blood skips tests whose results cannot have changed. Axon has the hashes for it: `verify` does it for one file, `test` runs everything again.
2. **Several types of failure in one function.** Today a caller of two functions with different failures has to translate one with `try`. That is explicit, but long.
3. **Properties of a step and "eventually".** "A version number never goes down" and "every request is answered in the end" cannot be said in a `model`.
4. **A marker at a call that may fail.** Blood's `?` shows where a function can be left early. In Axon only the head of the called function tells.
5. **Capabilities per package**, once Axon has packages.

## Not for Axon

- **Ownership and `move`.** Axon's values never change, so there is nothing to own. This is also what makes its proofs simple.
- **Services and layers.** Powerful for servers, but a function's meaning then depends on what was provided elsewhere. Axon's simulated world covers tests.
- **Several forms for one thing** (`?`, `??`, `catch`, `try`). Axon keeps one form per concept.
- **A large library.** Code that needs SQL or a user interface can call Axon compiled to Rust.

## What this comparison does not show

- Blood's claims about speed, memory safety and size were not checked.
- Axon's proofs depend on Z3, on its own translation to Z3, and for compiled code on its translation to Rust and on `rustc`. False proofs were found and fixed as late as v0.108. Neither language is ready for critical software.
