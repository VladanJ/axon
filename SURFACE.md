# Axon surface syntax (`.axs`)

A familiar, Rust/Python-like way to write Axon. It translates to core Axon (the S-expressions in SPEC.md),
which remains the verified, hashed form. Every tool works on `.axs` files directly (`check`, `test`, `mutate`,
`context`, `render`, `rust`), and diagnostics report **surface line numbers**.

```rust
type Found = At(index: Int) | Missing

fn bsearch(xs: List<Int>, key: Int) -> Found
    requires is_sorted(xs)
    ensures match result { At(i) => xs[i] == key, Missing => !xs.contains(key) }
{
    var lo = 0
    var hi = xs.len()
    while lo < hi {                      // termination measure inferred: hi - lo
        let mid = lo + (hi - lo) / 2
        if xs[mid] == key { return At(mid) }
        if xs[mid] < key { lo = mid + 1 } else { hi = mid }
    }
    Missing
}

test found: bsearch([1, 3, 5, 7], 5) == At(2)
```

## Items

```rust
module name                                  // optional; default: the file name
import lists                                 // a module: loads lists.axs/.ax next to this file
import util.lists                            // dots become path separators: util/lists.axs
type Shape = Circle(r: Int) | Rect(w: Int, h: Int) | Empty     // sum type
type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)   // generic sum type (v0.66)
type Either<A, B> = Left(value: A) | Right(value: B)           // a generic sum type with two parameters
type Point { x: Int, y: Int }                // record: one constructor named like the type
type Box<T> { value: T }                     // generic record
fn largest<T: Ord>(xs: List<T>) -> T { ... } // a constrained type parameter (v0.80): Ord, Eq, Show
pub fn name(a: Int, b: List<Int>) -> Int     // `pub`: importable from other modules (default: private to this file)
fn name(a: Int, b: List<Str>) -> Option<Int> // `-> T` omitted means Unit
    requires a >= 0                          // optional clauses, one per line, before `{`
    ensures result != None
    effects io                               // default: pure. Others: io, fail, or fail T (typed)
    fails if a > 100                         // only with `effects fail`: it fails exactly then (v0.111)
    domain a in 0..100                       // property-test inputs for Int / List<Int> params
    doc "text"
{ body }
test name: expression                        // or: test name { statements; final Bool expression }
model name { init [s0]; next f; always p }   // every state that can be reached (v0.112, SPEC §6.3); clauses: init next always reaches ends limit
```

Types are always importable (`pub type` is accepted and means the same). Imported functions and types are used qualified: `lists.reverse(xs)`, `lists.Point`. Cross-module
references to non-`pub` functions are `E_PRIVATE`; import cycles are `E_IMPORT_CYCLE`; a missing
module is `E_IMPORT`; an import name that clashes with a local function or type is `E_DUPLICATE`.
Imports resolve relative to the importing file first, then the working directory; a module imported
by several modules is loaded once.

Types: `Int` (64-bit in compiled code; overflow is an error), `Float` (64-bit IEEE-754, e.g. `3.14`, `1e-5`; literals must be finite), `U64` (unsigned 64-bit, wrapping like C's `uint64_t`; literals `123u64`, `0xffu64`; convert with `to_u64(n)` / `to_int(u)`), `Bool`, `Str` (Unicode), `Unit`, `List<T>`,
`Option<T>`, tuples `(Int, Str)`, and declared types. Comments: `// ...`.

## Statements (inside `{ }`, one per line or separated by `;`)

| Statement | Meaning |
|---|---|
| `let x = e` / `let x: T = e` | Immutable binding |
| `var x = e` / `var x: T = e` | Variable that may be reassigned |
| `x = e`, `x += e`, `-=`, `*=`, `/=`, `%=` | Reassign a `var` (assigning a `let` or a parameter is an error) |
| `xs[i] = e` | Replace element i of a `var` list (in place in compiled code) |
| `xs.push(e)`, `xs.pop()` | As statements on a `var` list: append / remove last. As the last line of a block that is used as a value, they are that value: `if c { xs } else { xs.push(n) }` (v0.105) |
| `if c { ... } else if d { ... } else { ... }` | Statement or expression |
| `match e { Ctor(a, b) => ..., Other => ... }` | Covers **every** value. A last `_ => ...` stands for the constructors not listed and warns which it hides (`W_WILDCARD`). See [Patterns](#patterns-v0106) |
| `if let Some(x) = e { ... } else { ... }` | The first block if the pattern fits (v0.106) |
| `let Some(x) = e else { return ... }` | Binds x for the rest of the block; the `else` block must end with `return`, `break`, `continue` or `fail` (v0.106) |
| `while cond { ... }` | Optionally followed by `invariant e` and `decreases e` lines before `{` |
| `for i in a..b { ... }`, `for i in a..=b { ... }` | i = a, a+1, ..., b-1, or up to and including b (bounds evaluated once) |
| `for x in xs { ... }` | Each element of a list |
| `return e` | Anywhere, including inside nested loops and in a branch or case of a value: `let d = match m { 2 => 28, _ => return 0 }` |
| `let (a, b) = e`, `var (a, b) = e`, `let (mut a, b) = e` | Take a tuple apart (v0.107); `_` leaves a part out |
| `(a, b) = (b, a)`, `(xs[i], xs[j]) = ...` | Assign several at once: the right side is computed first |
| `for (a, b) in ps { ... }`, `for (i, x) in xs.enumerate() { ... }` | A list of tuples; each element with its index |
| `break`, `continue` | Leave / skip to the next iteration of the innermost loop |
| `fail("message")` | The `fail` effect (declare `effects fail`); `fail(Ctor(...))` for typed failure (declare `effects fail T`) |
| `try f(x)` | The outcome of a function that may fail, as a value: `Ok(v)` or `Err(e)` of the builtin type `Result<T, E>` (v0.111). See [Failures](#failures-v0111) |
| `assume "text"` | Records an unconfirmed assumption; no runtime effect, listed in every report (also at the top level or as a clause) |
| `??` / `?? : T` | A hole, usable wherever an expression is: `check` says which type is needed, running it is `E_HOLE` |
| `test t replay "FILE": e` | Top level: a test whose clock, files, ... answer as recorded (SPEC §5.1) |
| any expression | e.g. `print(s)` (declare `effects io`) |

The **last expression** of a block is its value (no `return` needed).

### Failures (v0.111)

`effects fail T` says which failure a function may end with, `fails if COND` when. A call of such a function passes the failure on to the caller, who has to
declare it as well; `try` in front of the call makes it a value instead:

```rust
match try withdraw(a, 30) { Ok(b) => b.balance, Err(Insufficient(m)) => -m, Err(Frozen) => 0 }
let Ok(b) = try withdraw(a, 30) else { return 0 }
let r: Result<Account, BankError> = try withdraw(a, 30)
```

`try` takes one call, not a block, and there is no `catch` and no `?`. `Ok`, `Err` and `Result` are ordinary names of a builtin type: values can be returned, compared and
put into lists. A module that declares one of these names itself keeps its own and cannot use `try` (`E_DUPLICATE`). `try` is a keyword only in front of a call;
a variable may still be called `try`. SPEC §5.0 has the rules of `fails if`.

**Every value counts (v0.105).** A value that nothing reads is still checked and computed: `let x = xs[9]` or `let ok = check(n)` breaks a contract although `x`
and `ok` are never used, and `let x = p.typo` is an error. The declared type of a variable is compared with its value and is the type of the variable.
The order is that of the text: `for i in a..b` evaluates `a` and then `b`, and `xs[i] = v` evaluates `v` and then `i`. One freedom remains: if two
statements in the same iteration of a loop break a contract or overflow, the error can name the second one. A declared `fail` keeps its place.

**Names.** A name may not be redeclared in the same scope or shadow one from an enclosing scope (a second
`let x` inside the scope of `x` is an error; use `var` + assignment). Reusing a name in **sibling** scopes is fine:
`Some(i)` in two different match arms, `for j` in two separate loops, `let t` in both branches of an `if`.
There are **no reserved identifiers** beyond the keywords (`fn let var if else while for in return break continue
match type test requires ensures invariant decreases domain effects doc true false forall exists module`): names
like `rem`, `len`, `max`, `take` or `set` are fine as variables.

**Effects.** Every effectful call runs exactly once, in the order written (v0.95, checked against Python by
`tools/check_effects.py`).

### Loops and termination

Every loop should have a termination measure. For `for` loops this is automatic. For `while`, a **measure** is
inferred from the first comparison in the condition (`a < b` → `b - a`, `a <= b` → `b - a + 1`,
`a > b` → `a - b`, `a >= b` → `a - b + 1`). Each iteration checks that the measure is ≥ 0 and strictly
decreases, so an infinite loop is reported at the first stuck iteration, with the loop state. If the condition
has no usable comparison (e.g. `while i != n` or `while !done`), write one explicitly. Without one the loop still
runs, with `W_TERMINATION_UNCHECKED`, and no contract that relies on it can be proved (v0.94):

```rust
while !done && i < xs.len() { ... }          // inferred from `i < xs.len()`
while i != n decreases n - i { ... }         // explicit
while lo < hi invariant 0 <= lo { ... }      // optional invariants, checked every iteration
```

`var xs = []` works when the loop body shows the element type (e.g. `xs.push(1)`); otherwise annotate:
`var xs: List<Int> = []`.

## Expressions

| Syntax | Meaning |
|---|---|
| `+ - *` | Int or Float arithmetic; `+` also concatenates strings and lists |
| `/ %` | Division and remainder **truncating toward zero** for Int (like Rust/C); `/` is real division for Float. Floor versions: `div(a, b)`, `mod(a, b)`. Int→Float: `to_float(n)` |
| `& \| ^ ~` | Bitwise and / or / xor / not; `shl(a, n)` / `shr(a, n)` are left/right shift (`n` in 0..63; a left shift that overflows 64 bits is an error in compiled code, like `*`) |
| `== != < <= > >=` | Compare Int or Str (strings by code point); `==` works on any type. Comparisons don't chain; `(a < b) == c` with parentheses is fine |
| `&& \|\| !` | Boolean logic (short-circuit) |
| `xs[i]` | List element, or the i-th character of a string (as a 1-character `Str`) |
| `s[a..b]`, `s[a..=b]`, `s[a..]`, `s[..b]` | Part of a string or list, as `slice` (v0.106) |
| `p.x` | Record field |
| `(a, b)`, `p.0`, `p.1` | A tuple and its parts (v0.107). See [Tuples](#tuples-v0107) |
| `x.f(args)` | Method style: same as `f(x, args)` (works for library and your own functions) |
| `f(a: 1, b: 2)` | Named arguments, any order |
| `[1, 2, 3]`, `[]` | List literals |
| `'a'` | A 1-character `Str` (escapes `\n \t \r \\ \' \" \0`) |
| `Some(x)`, `None` | Option values; inspect with `match` or `unwrap_or` / `is_some` |
| `if c { a } else { b }` | Conditional expression (else required) |
| `match e { ... }` | Match expression |
| `\|x\| x * 2`, `\|acc, x\| acc + x`, `\|x\| { ... }`, `\|x: Int\| x + 1` | Lambdas (v0.79: values). Untyped parameters take their types from the context: the list of `map`/`filter`/`fold`/`any`/`all`/`count`/`position`, a parameter of type `Fn(...)`, a `let f: Fn(Int) -> Int = ...` annotation, or the return type. A lambda value must be pure; it may use the surrounding values (a closure) |
| `Fn(Int, Int) -> Int` | A function type (pure). `apply(inc, 3)` passes a function as a value; `f(x)` calls a parameter or local of a function type; `adder(3)(4)` calls a returned function |
| `forall i in a..b: cond`, `exists i in a..b: cond` | Quantifiers (mainly for contracts) |
| `result` | The return value, inside `ensures` |

Binary operators, tightest first (as in Rust and Python): `* / %`, then `+ -`, then `&`, `^`, `|`, then the comparisons, then `&&`, then `||`. So `a + b & 255` is `(a + b) & 255`, and `x & 1 == 0` is `(x & 1) == 0` (unlike C, where `==` binds tighter than `&`).

### Patterns (v0.106)

```rust
match month { 2 if leap => 29, 2 => 28, 4 | 6 | 9 | 11 => 30, 1..=12 => 31, _ => 0 }
match points { 90.. => "A", 80..90 => "B", ..80 => "C" }          // complete: no `_` needed
match (n % 3, n % 5) { (0, 0) => "FizzBuzz", (0, _) => "Fizz", (_, 0) => "Buzz", _ => to_str(n) }
match e { Add(Num(0), x) | Add(x, Num(0)) => x, Neg(Neg(x)) => x, _ => e }
```

A pattern is a constructor with patterns for its fields, in their order; a number, string, `true` or `false`; a range `a..b`, `a..=b`, `a..`, `..b`;
a tuple of patterns; a name, which binds the value; or `_`. `p | q` fits if one of them fits (both bind the same names). `if` after a pattern is a guard. `match (a, b)` looks at
several values. The first case that fits counts; the value is computed once.

The cases must cover everything: `E_NONEXHAUSTIVE` names what has no case, such as "other values of A(_)", and a guard covers nothing. A case that can never
match is `E_REDUNDANT_CASE`. `W_WILDCARD` appears where a whole case `_ => ...` stands for constructors, not for `_` or a name inside a pattern.
In a pattern a capitalized name is a constructor, so names of variables start with a small letter there.

### Tuples (v0.107)

```rust
fn div_rem(a: Int, b: Int) -> (Int, Int) requires b != 0 { (a / b, a % b) }
let (q, r) = div_rem(17, 5)                                       // or: let p = div_rem(17, 5), then p.0 and p.1
for (i, (word, n)) in counts.enumerate() { ... }                  // counts: List<(Str, Int)>
counts.map(|(word, n)| word + to_str(n))
let (name, Some(age)) = person else { return 0 }                  // a part that may not fit needs `else`
```

A tuple has 2 to 12 values, of any types. It can stand wherever a value can: in lists, options, fields of types, contracts and type parameters
(`fn swap<A, B>(p: (A, B)) -> (B, A)`). Tuples are equal if all parts are; there is no `<` for them. Parts cannot be assigned (`p.0 = 1`); make a new tuple.
The parameters of a function have names, not patterns. Where the parts mean something, prefer a record: two `Int`s in the wrong order are no error.

### Habits from other languages

These are read as the Axon form, with the warning `W_RUST_SYNTAX` once per kind: `let mut x`; the types `i64`, `f64`, `bool`, `String`, `&str`, `Vec<T>`, `[T]`, `&T`;
`struct P { ... }`, `type P = { ... }`, `P { a: 1 }`; `Type::Constructor`; `fn f(x: Int): Int`; `and`, `or`, `elif`; `# comment` and `#[...]`; a function declared in a
function (it does not see the variables around it). What has no Axon form is an error whose fix says what to write instead: macros and format strings, `as`, `?`, `c ? a : b`,
`x++`, maps, `impl`, `enum`, `while let`, `loop`, `unwrap`, iterators, 32-bit integers. The list is the table in `tools/check_mistakes.py`.

### Named arguments

Arguments may be positional or named (`clamp(x: v, lo: 0, hi: 10)`). If a function has **two or more parameters of
the same type**, a positional call warns (`W_NAMED_REQUIRED`) when a swap is plausible: an argument is a variable named
after a *different* parameter of that type, as in `clamp(lo, x, hi)` (v0.83; literals and other expressions do not
warn). The warning contains the rewritten named call. Named and positional arguments may be mixed: named ones bind
first and positional ones fill the remaining parameters in order (`h("x", n: 5, w: 2)`); the same swap rule applies
to the positional part.

## Library

Lists (`xs.f(...)`): `len`, `push(x)`, `pop()`, `last()`, `set(i, x)`, `slice(a, b)`, `contains(x)`,
`find(x) -> Option<Int>`, `sort()` (Int or Str), `reverse()`, `sum()`, `map(f)`, `filter(p)`, `fold(init, f)`,
`any(p)`, `all(p)`, `count(p)`, `position(p) -> Option<Int>`; `range(n)`, `range(a, b)`.

Strings are sequences of Unicode **code points**: `len`, indices, `slice` and `find` all count code points,
never bytes (`"héllo".len()` is 5, `"héllo"[1]` is `"é"`). Characters are 1-character strings and compare by code
point: `'a' <= c && c <= 'z'` works.

Strings (`s.f(...)`): `len`, `s[i]`, `slice(a, b)`, `contains(sub)`, `find(sub) -> Option<Int>`, `split(sep)`
(keeps empty parts: `"a  b".split(" ")` → `["a", "", "b"]`), `trim()` (spaces, tabs and line ends, as `is_space`), `starts_with(p)`,
`ends_with(p)`, `upper()`, `lower()` (ASCII letters only), `chars()`, `reverse()`, `parse_int() -> Option<Int>`
(strict: an optional `-` then one or more ASCII digits, any number of leading zeros, value must fit in 64 bits;
`+`, spaces, `_` are rejected), `code()` (code point of a 1-char string), `s.code(i)` (code point at index i),
`is_digit()`, `is_alpha()`, `is_alnum()`, `is_space()` (space, tab, newline, CR), `is_upper()`, `is_lower()`
(all **ASCII only**: `"é".is_alpha()` is false; true if the string is non-empty and every character matches); `xs.join(sep)` for `List<Str>`; `to_str(x)` for any value; `str_from_code(n)`.

Numbers: `abs`, `min(a, b)`, `max(a, b)`, `div`, `mod`. Options: `unwrap_or(o, default)`, `is_some`, `is_none`.

Every partial operation has a checked precondition (index in range, divisor ≠ 0, non-empty list for
`pop`/`last`, ...). Violations are reported with the failing values, never as undefined behaviour.

## How it maps to core Axon (why it is still safe)

Values are immutable. `var` and assignment translate to fresh immutable bindings; loops translate to Axon's
verified `loop` form (all loop variables updated simultaneously, with a mandatory termination measure, here
inferred). `return` inside a loop becomes an exit flag. The Rust backend turns this back into in-place updates,
so the generated code is as fast as hand-written loops. Use `axon.py render FILE` or read the core form to see
the translation.

## Testing

- `test name: expr` items run with `./check`-style `axon.py test`. A failing `a == b` shows both values
  (`"got"`/`"expected"`), and for `x && y && ...` the first failing part.
- Every function **with a contract** (`requires`/`ensures`), and every function not called by another one, is
  also **property-tested** on random inputs that satisfy its `requires` (bound them with `domain`). Internal helpers
  without contracts are tested through their callers, so give a helper a `requires` if you want it tested on its own.
- Output is compact: one summary line when everything passes; otherwise only the errors, failed tests and
  counterexamples (`--full` shows everything).

## Tools

```sh
python3 axon.py test   FILE.axs     # type check, unit tests, property tests of contracts (with surface line numbers)
python3 axon.py mutate FILE.axs     # mutation testing: changes to your code that no test/contract notices
python3 axon.py check  FILE.axs     # type and effect check only
python3 axon.py rust   FILE.axs OUT # compile to a Rust crate
```
