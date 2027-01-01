# Axon for LLMs — the complete cheat sheet

Write **surface Axon** (`.axs`). It looks like Rust without lifetimes or traits; every function can
carry a contract that is tested, and often proved, automatically. Core S-expressions (`.ax`) are an
intermediate form for tools: read them, don't write them.

## The loop

```sh
python3 axon.py check  f.axs        # types, effects, exhaustiveness -> JSON (errors carry a "fix")
python3 axon.py test   f.axs        # unit tests + property tests of every contract
python3 axon.py prove  f.axs        # proved / refuted (with a counterexample) / unbounded (with a reason)
python3 axon.py diff   f.axs --rev HEAD   # what your edit changed (smallest input old/new differ on), specs you weakened
python3 axon.py run    f.axs fn 1 2 # call one function
python3 axon.py render f.axs        # readable view;  context f.axs fn / impact f.axs fn: what an edit touches
python3 axon.py rust   f.axs out/   # compile to a Rust crate (same semantics; cargo test runs the tests)
```

Edit → `check` until `"ok": true` → `test` → `prove`. Every diagnostic is JSON with `code`, `message`,
`line` and usually `fix`: apply the fix literally. `refuted` comes with input values that break the
contract. `unbounded` with a `reason`/`hint` means "not proved, not refuted". `axon.py evidence f.axs` tells, per
contract, whether it is proved, only tested, or unchecked: say that when you report your work, not just "OK".

## A module

```rust
module shapes                       // optional; the file name is used otherwise
import lists                        // loads lists.axs next to this file; call lists.reverse(xs)

type Shape = Circle(r: Int) | Rect(w: Int, h: Int)     // sum type
type Point { x: Int, y: Int }                          // record (one constructor)
type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)
type Range { lo: Int, hi: Int } invariant lo <= hi     // checked wherever a Range is made

pub fn area(s: Shape) -> Int        // pub: importable by other modules
ensures result >= 0                 // clauses, one per line, before {
{
    match s {                       // every constructor; `_ =>` would hide a later one
        Circle(r) => if r < 0 || r > 1000000 { 0 } else { 3 * r * r },
        Rect(w, h) => if w < 0 || h < 0 || w > 1000000 || h > 1000000 { 0 } else { w * h }
    }
}

fn scale(n: Int, k: Int) -> Int
requires n >= 0 && n <= 1000000 && k >= 0 && k <= 1000
ensures result >= n || k == 0
{ n * k }

fn origin() -> Point { Point(x: 0, y: 0) }   // build a record; read it with p.x

fn first_even(xs: List<Int>) -> Option<Int> {
    for x in xs { if x % 2 == 0 { return Some(x) } }
    None
}

test area_rect: area(Rect(w: 2, h: 3)) == 6
test outside fails E_REQUIRES: scale(5, 2000)
test opt: match first_even([1, 4]) { Some(v) => v == 4, None => false }
```

State a rule about data once, as `invariant EXPR` after a record or a constructor (over its fields; it may call pure functions, `invariant total == sum_of(items)`). A value
that breaks it cannot exist: making one is `E_TYPE_INVARIANT`, random tests use valid values only, and `prove` may rely on it.

**Failures** are in the signature: which one, when, and nothing else (`examples/failures.axs`).

```rust
type BankError = Insufficient(missing: Int) | Frozen
fn withdraw(balance: Int, amount: Int) -> Int
  requires 0 <= amount && 0 <= balance
  effects fail BankError                       // may fail with a BankError; without a type: fail("text")
  fails if amount > balance                    // exactly then: tested, and often proved
{ if amount > balance { fail(Insufficient(amount - balance)) }
  balance - amount }

fn both(b: Int) -> Int requires 5 <= b effects fail BankError { withdraw(withdraw(b, 5), 5) }  // a call passes the failure on
fn left(b: Int, n: Int) -> Int requires 0 <= n && 0 <= b {
  match try withdraw(b, n) { Ok(rest) => rest, Err(_) => b }        // `try` makes it a value: no `effects fail` here
}
```

`try f(x)` is a `Result<T, E>`; `let Ok(v) = try f(x) else { return 0 }` works too. A broken contract is a bug, not a failure: `try` does not catch it.

Other clauses: `effects io` (print/files),
`domain n in 0..100` (property-test range for an Int or List<Int> parameter), `doc "text"`.

## Types

`Int` (i64; overflow is the error `E_OVERFLOW`, never wraps), `Float` (f64), `U64` (wrapping, literals
`5u64`), `Bool`, `Str` (Unicode code points), `Unit`, `List<T>`, `Option<T>` (`Some(x)`, `None`),
tuples `(Int, Str)`, declared types, function types `Fn(Int, Int) -> Int`. There are no implicit conversions: use
`to_float`, `to_int`, `to_u64`. Generic functions: `fn largest<T: Ord>(xs: List<T>) -> T`, with the
constraints `Ord` (comparable with `< <= > >=`: Int, Float, U64, Str), `Eq` and `Show`.

## Statements and expressions

```rust
let x = e            var y: List<Int> = []        y = y.push(3)      y[0] = 7      y.push(4)
if c { a } else if d { b } else { e }             // an expression: the last line of a block is its value
while i < n invariant i >= 0 decreases n - i { ... }   // measure inferred from `i < n` if omitted
for i in 0..n { ... }      for i in 1..=n { ... }      for x in xs { ... }    return e     break     continue
let Some(x) = o else { return 0 }                 if let Some(x) = o { ... } else { ... }
fail("msg")                print(s)   // needs effects io
```

**Tuples** (v0.107): `fn f() -> (Int, Str) { (1, "a") }`, `let (n, s) = f()`, `p.0`, `(a, b) = (b, a)`, `for (a, b) in pairs { ... }`,
`for (i, x) in xs.enumerate() { ... }`, `pairs.map(|(a, b)| a + b)`. For values with a meaning of their own prefer a record.

**Patterns** (v0.106): the first case that fits counts, and the cases must cover everything.

```rust
match n { 0 => "zero", 1 | 2 => "few", 3..=9 => "some", x if x < 0 => "negative", _ => "many" }
match c { "a" | "e" => 1, "0"..="9" => 2, _ => 0 }                  // characters are strings
match (a, b) { (Some(x), Some(y)) => x + y, (Some(x), None) | (None, Some(x)) => x, (None, None) => 0 }
match e { Add(Num(0), x) => x, Neg(Neg(x)) => x, _ => e }           // nested; fields by position, no names
```

A `while` needs a measure: it is inferred only from comparisons (`i < n` gives `n - i`, `i < n && j < m` the
sum of both). Any other condition (`while !done`, `while err > 0.001`), and a loop that also moves away from its end (a queue that
grows, `n = 3 * n + 1`), runs without one, with `W_TERMINATION_UNCHECKED`, and nothing that reaches it can be
proved; `decreases EXPR` fixes that. Before every iteration that runs, the measure must be ≥ 0 and
smaller than before; the exiting check is not measured.

**When you do not know something, say so instead of guessing:**
- `??` or `?? : T` is a hole: `check` tells you the type it needs and what is in scope, the rest of the
  program still runs, and `test` says INCOMPLETE until it is filled.
- `assume "amounts are in cents"` (top level, clause or statement) has no effect at runtime and appears
  in every report. Use it for each guess about the requirements.

No shadowing: a second `let x` in scope is an error; use `var` and assign. Operators: `+ - * / %`
(`/` and `%` truncate; `div`/`mod` floor), `== != < <= > >=`, `&& || !`, `& | ^ << >> ~`. `+` joins
strings and lists. Indexing `xs[i]`, `s[i]` (a 1-char Str); parts `s[a..b]`, `s[a..=b]`, `s[a..]`, `s[..b]`. Method style: `x.f(a)` is `f(x, a)`.
Named arguments: `clamp(x: v, lo: 0, hi: 10)`.

**What Axon does not have:**
- Format strings and macros: build strings with `+` and `to_str(x)`: `"n = " + to_str(n)`.
- Maps and sets: use a list of records, or `List<Bool>` / `List<Int>` indexed by a number.
- Methods and `impl`: write functions; `p.f(x)` calls `f(p, x)`.
- `?`, `unwrap`, exceptions: a call of a function with `effects fail` passes the failure on by itself; `match try f(x) { Ok(v) => ..., Err(e) => ... }` handles it.
- `==>`, or `=>` for "implies": write `!a || b`.
- References, `as`, `x++`, `c ? a : b`, `while let`, `loop`, iterators.

`let mut`, `struct`, `Type::Ctor`, `P { a: 1 }`, `i64`, `String`, `Vec<T>` and `&str` are read as the Axon form with a warning (`W_RUST_SYNTAX`);
write `var`, `type`, `Ctor`, `P(a: 1)`, `Int`, `Str`, `List<T>`. `_ => ...` in a `match` on constructors gives `W_WILDCARD`: a constructor
added later would be hidden, so prefer listing them.

Lambdas and function values: `|x| x + 1`, `|acc, x| acc + x`, `|x: Int| x * 2`. A lambda without
annotations must appear where a function type is expected (the list functions below, a parameter
`f: Fn(Int) -> Int`, `let g: Fn(Int) -> Int = |x| ...`, a return type). Pure named functions are
values: `apply(inc, 3)`; call a value with `f(x)` or `adder(3)(4)`. Function values must be pure and
cannot be compared, shown, or put into lists or types.

## Library

Lists: `xs.len()`, `push(x)`, `pop()`, `last()`, `set(i, x)`, `slice(a, b)`, `contains(x)`,
`find(x) -> Option<Int>`, `sort()`, `reverse()`, `sum()`, `map(f)`, `filter(p)`, `fold(init, f)`,
`any(p)`, `all(p)`, `count(p)`, `position(p) -> Option<Int>`, `cons(x, xs)`, `cat(a, b)`,
`range(n)`, `range(a, b)`.
Strings: `len`, `s[i]`, `slice(a, b)`, `contains`, `find`, `split(sep)`, `join(sep)` (on List<Str>),
`trim`, `starts_with`, `ends_with`, `upper`, `lower`, `chars`, `reverse`, `parse_int() -> Option<Int>`,
`code()`, `codes(s)`, `str_from_code(n)`, `is_digit` `is_alpha` `is_alnum` `is_space` `is_upper`
`is_lower` (ASCII), `to_str(x)`, `show(x)`. `<` on Str is lexicographic by code point (`"B" < "a"`,
`"a" < "ab"`). `"".split(",")` is `[""]`, `"a,,b".split(",")` is `["a", "", "b"]`; an empty separator
is `E_REQUIRES`. `parse_int` accepts an optional `-` and decimal digits (leading zeros allowed); `+`,
spaces, an empty string or an i64 overflow give `None`.
Numbers: `abs`, `min(a, b)`, `max(a, b)`, `div`, `mod`, `shl`, `shr`. Options: `unwrap_or(o, d)`,
`is_some`, `is_none`, or `match`.
Every partial operation (index, divisor, `pop` of `[]`) has a checked precondition: a violation is
`E_REQUIRES` with the failing values, never undefined behaviour.

Outside world (declare the effect): `now_ms()` (`clock`), `random_int(lo, hi)` inclusive (`random`),
`read_file(p) -> Option<Str>` and `write_file(p, text) -> Bool` (`fs`), `http_get(url) -> Option<Str>`
(`net`). Tests run in a simulated world: files start empty, and property tests make reads and writes fail. For
real files use `axon.py run FILE FN ARGS --allow fs`; `--record t.json` saves what the world answered, and
`test name replay "t.json": f(1) == 2` repeats it.

## Contracts and tests that work

- **State the property, not the algorithm**: `ensures result >= 0 && result <= xs.len()`,
  `ensures result == xs.len() + ys.len()`. A contract is executable code; `result` is the return value.
- Give every **recursive or partial** function a `requires` that bounds its inputs
  (`requires n >= 0 && n <= 1000`, `requires i < xs.len()`). The property tester only generates inputs
  that satisfy it. Unbounded recursion fails with `E_DEPTH` at 100,000 frames; self calls in tail
  position (`if n == 0 { acc } else { f(n - 1, acc + n) }`) run in constant stack.
- `test name: expr` for examples, `test name fails CODE: expr` for expected errors (`E_OVERFLOW`,
  `E_REQUIRES`, `E_ENSURES`, `E_FAILS`, `E_INVARIANT`, `E_TYPE_INVARIANT`, `E_DECREASES`, `fail`).
- `prove` handles Int/Bool/Str/List/U64/Float, tuples, records, sum types and `Option` (not with a Float inside, not recursive types), recursion with a structural decrease (`n - 1`,
  `xs.slice(1, xs.len())`), loops with `invariant`/`decreases`, and calls to proved functions (a pure helper without `ensures` is read through, so small helpers need no contract). For a
  loop, write the invariant that makes the `ensures` follow.
- Keep a helper's contract **as strong as its callers need**: callers may only assume what it ensures.

**Order of events: `model`** (v0.112, `examples/models.axs`). For protocols, retries, locks and workflows, where single inputs are not enough: `test` looks at every state that can be
reached and shows the shortest way to a mistake. Let the steps call the real functions of the program, not copies, and keep the numbers small.

```rust
model counter {
  init [0]                              // list of the first states (any type: usually a record)
  next |n| if n < 3 { [n + 1] } else { [] }     // Fn(S) -> List<S>, a step; several `next` for several actors
  next |n| if n > 0 { [n - 1] } else { [] }
  always |n| 0 <= n && n <= 3           // in every reachable state
  reaches |n| n == 3                    // in at least one: guards against a model in which nothing happens
}                                       // `ends p`: where no step may be possible; `limit N`: stop there, then it is not every state
```

## Error codes and their usual fix

| Code | Meaning | Usual fix |
|---|---|---|
| `E_SYNTAX` / `E_FORM` | malformed code | follow the `fix` text |
| `E_UNBOUND` | unknown name, field or function | check spelling (the `fix` suggests one) or import it |
| `E_TYPE` | type mismatch | convert explicitly or change the declaration |
| `E_TYPE_SYNTAX` | bad type, e.g. `Tree` without `<T>` | write `Tree<Int>` |
| `E_ARITY` | wrong number of arguments or binders | match the signature |
| `E_NONEXHAUSTIVE` | a `match` misses constructors or values | add the case that the message names |
| `E_REDUNDANT_CASE` | a case can never match | remove it or move it up |
| `E_SHADOW` | a name redeclared | rename, or use `var` + assignment |
| `E_EFFECT` | undeclared effect (`io`, `fail`, `ffi`, `clock`, `random`, `fs`, `net`) | add `effects ...` or remove the effect |
| `E_REQUIRES` | a precondition failed (yours or a builtin's) | the caller must establish it |
| `E_ENSURES` | a postcondition failed | fix the body or the contract |
| `E_FAILS` | the function failed although no `fails if` holds, or returned although one does | correct the condition or the body; callers rely on it |
| `E_OVERFLOW` | i64 overflow | bound the inputs with `requires`, or use U64 for wrapping |
| `E_TYPE_INVARIANT` | a value would break the `invariant` of its type | compute the fields that it mentions together, in one constructor call, or refuse the input before; do not weaken the rule |
| `E_INVARIANT` / `E_DECREASES` | a loop invariant broke / the measure did not decrease | fix `next` values, the invariant, or the measure |
| `E_DEPTH` | recursion too deep or non-terminating | bound the input, make it a tail call, or use a loop |
| `E_IMPORT` / `E_PRIVATE` / `E_IMPORT_CYCLE` | module problems | import it / mark it `pub` / break the cycle |
| `W_TERMINATION_UNCHECKED` | no measure can be inferred for a `while` | add `decreases EXPR` |
| `W_HOLE` / `E_HOLE` | a hole `??` is left / was reached | write an expression of the `expected` type |
| `E_TIMEOUT` | a test ran 10 s in a loop without a measure | add `decreases EXPR`: the error then shows the stuck iteration |
| `W_NAMED_REQUIRED` | a positional argument looks swapped | use the named call in the `fix` |
| `W_FAILURE_IGNORED` | nothing reads the result of `try f(x)` | `match` it, or drop `try` and let the failure pass on |
| `W_WEAK_COVERAGE` | the property test rejected > 90% of inputs (`requires`) | add `domain`, or test through a wrapper that builds valid inputs |
| `W_SLOW` | one property-test case took > 2 s | bound the inputs; if it says "may not terminate", check the decrease |
| `W_IMPLICIT_CONSTRAINT` | a generic `T` is compared without `T: Ord` | declare `fn f<T: Ord>` |
