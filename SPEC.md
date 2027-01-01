# Axon language specification (prototype, v0.117)

> This is the **core** language: the canonical, hashed, verified form. Since v0.83 (ToDo P3-7) the
> **surface syntax** ([SURFACE.md](./SURFACE.md), `.axs` files; cheat sheet [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md))
> is the only documented *authoring* syntax; core stays a parseable intermediate form for tools and for
> reading what the surface translates to.

## 1. Lexical

- Comments: `;` to end of line.
- Atoms: integers (`42`, `-7`, arbitrary precision), booleans (`true`, `false`), strings (`"..."` with `\n`, `\t`, `\"`, `\\`), and symbols (any other run of non-space, non-`();"` characters, e.g. `sum-from`, `<=`).
- **Keywords**: symbols starting with `:` (e.g. `:xs`). They are used only for named arguments.
- Lists: `( ... )`.

## 2. Top-level forms

```
(module NAME)                           ; optional; default: the file name (v0.89). Names render, graph and the Rust crate
(import NAME)                           ; a module: NAME(.sub)* resolved relative to this file, see §2.1
(type Name (Ctor (field Type)...)... (invariant Ctor EXPR...)...)   ; user-defined sum type, see §3.1
(fn NAME CLAUSE...)
(extern NAME (params ...) (returns T) (rust "path::to::fn"))   ; foreign Rust function, see §5
(extern NAME (params ...) (returns T) [(requires ...)] [(ensures ...)]
        (c "symbol" "library" (ARG-KIND...) RET-KIND))           ; foreign C function, both backends (v0.82)
(test NAME EXPR)                        ; EXPR : Bool, no io
```

### Function clauses (order free, each at most once)

| Clause | Required | Meaning |
|---|---|---|
| `(params (NAME TYPE)...)` | yes | Parameters; may be empty `(params)`. Names may not start with `:` |
| `(returns TYPE)` | yes | Return type |
| `(effects EFFECT...)` | no | Declared effects; omitted means pure (purity is the default). `(effects)` = pure; `(effects fail)` = untyped (string payload); `(effects (fail T))` = typed failure with values of declared type T |
| `(requires EXPR...)` | no | Preconditions; pure Bool expressions over params |
| `(domain (P LO HI)...)` | no | Property-testing hint: generated values of Int parameter P (or elements of a (List Int) parameter) lie in LO..=HI. Integer literals; not part of the hash |
| `(ensures EXPR...)` | no | Postconditions; may also use `result` |
| `(fails EXPR...)` | no | Only with effect `fail`: the function fails exactly if one of the conditions holds (§5.0, v0.111). Pure Bool expressions over params |
| `(assumes STRING...)` | no | Unconfirmed assumptions (§9.3); not part of the hash |
| `(doc STRING)` | no | Not part of the hash |
| `(pub)` | no | The function is importable from other modules; without it, references from outside its module are `E_PRIVATE` (the surface writes `pub fn ...`) |
| `(body EXPR)` | yes | Exactly one expression |

## 2.1 Modules and imports (v0.65, ToDo P1-3)

A file is one module. `import mod` (surface) / `(import mod)` (core) loads the file
`mod.axs`/`mod.ax` next to the importing file (dots become path separators: `import util.lists`
loads `util/lists.axs`), falling back to the working directory. Every `axon.py` command takes a
root file and works on the whole import graph; imports are memoized by absolute path, so a module
imported by several modules is loaded once.

- **Names.** Imported modules' functions and types register under `prefix.name` (the import name as
  written) and are referenced qualified — `mod.f(...)` / `mod.TypeName`. The root module's own
  names stay unprefixed. Qualified references are validated: `E_IMPORT` when the prefix is not
  imported, `E_PRIVATE` when the function is not `pub`.
- **Errors.** `E_IMPORT_CYCLE` (an import cycle, with the cycle path), `E_IMPORT` (a module that
  cannot be found, with the lookup paths tried), `E_DUPLICATE` (an import name clashing with a
  local function or type), `E_PRIVATE` (above). Constructors are global: two modules defining the
  same constructor clash at load (`E_DUPLICATE`).
- **Hashing.** A function's hash depends only on its content and its callees' hashes — never on
  the module it lives in; moving a function to another module keeps its hash (v0.65 verified this
  for all 40 stdlib functions when splitting them into three modules).
- **Compiled form.** `axon.py rust` emits one crate with one `pub mod` per imported module; calls
  compile to `mod::f`. Tests live with the root module.

## 3. Types

`Int | Float | U64 | Bool | Str | Unit | (List T) | (Option T) | File | Name`, where `Name` is a declared type and `File` is the builtin resource type (an open file handle, only obtainable via `open` inside `with-resource`). `Int` is a **64-bit signed integer** (i64) in both the interpreter and compiled code: every overflowing operation — `+ - *`, unary `-`, `abs`, `sum`, `quot`/`div` of `-2^63` by `-1`, `rem`/`mod` of `-2^63` by `-1`, `shl` that loses bits, and out-of-range integer literals (a load-time error) — raises **`E_OVERFLOW`** with the exact message compiled Rust panics with, e.g. `attempt to add with overflow` (v0.64, ToDo P0-2). `Float` is a 64-bit IEEE-754 float (binary64) in both the interpreter (Python `float`) and compiled code (`f64`), so results agree bit for bit; float literals must be finite. `U64` is an unsigned 64-bit integer with C `uint64_t` semantics: `+ - *`, `neg`, bitwise operators and left shifts wrap modulo 2^64, right shift is logical, and `quot`/`rem`/`fdiv` are unsigned — identical in the interpreter and compiled code (`u64` with wrapping operations). Its literals carry a suffix: `123u64`, `0xcbf29ce484222325u64` (0 to 2^64−1). `U64` and `Int` never mix implicitly; convert with `to_u64`/`to_int`. `(Option T)` has the built-in constructors `(Some x)` and `(None)` and is matched like a sum type. The type `?` stands for an unknown element type, as in `(nil ?)` or `(None)`, and is fixed by context. A loop variable may be declared with type `_`, meaning the type is inferred from its initial value, refined from its `next` value when the initial value is `(nil ?)`. The internal type `Never` (from `fail`) is compatible with any type. There is no subtyping, no implicit conversion and no inference across function boundaries.

**Function types** (v0.79, ToDo P1-4 part 2): `(Fn (T1 ... Tn) R)`, surface `Fn(T1, ..., Tn) -> R`. A function type is **pure**: it carries no effects, so only pure lambdas and pure, non-generic user functions are values. Function values are passed, returned, bound by `let`, captured by lambdas (closures over immutable values) and called (`(f x)`); they cannot be compared (`=`, `<`), shown, or stored in lists, options or declared types yet (`E_TYPE`), and a function type cannot instantiate a type parameter yet. The property tester and difftest skip functions that take function values (they are tested through their callers); the SMT backend reports them `unbounded`. Rust: `Rc<dyn Fn(T1, ..., Tn) -> R>`; a lambda is a `move` closure that clones the locals it captures. Hashes: a function used as a value hashes by the callee's content (renaming it changes no hash); an untyped lambda hashes as before v0.79.

A local variable or parameter may have the name of a function or builtin. `f(x)` then calls the local if it is a function, and otherwise the function or builtin
of that name; everywhere else the name means the local. Imported modules and the Rust output follow the same rule (v0.103).

**Tuples** (v0.107). `(A, B)` in the surface is the generic record `Tuple__2<A, B>` with the fields `_0` and `_1`; there is one such type for each size from 2 to 12, added to a program that uses it and shared by all its modules. So the rules for records hold: `==`, contracts, random values in `test`, Rust output (a struct) and hashes need nothing of their own. A value is shown, and given to `run`, as `(tuple 1 "a")`.

### 3.1 User-defined sum types

```lisp
(type Found (At (index Int)) (Missing))
(type Tree  (Leaf) (Node (left Tree) (value Int) (right Tree)))   ; recursive types allowed
(type Tree<T> (type-params T) (Leaf) (Node (left (Tree T)) (value T) (right (Tree T))))  ; generic (v0.66)
```

- Type and constructor names must be **capitalized**. Function names must not collide with them. A single-constructor type may name its constructor like the type (a record): `(type Point (Point (x Int) (y Int)))`, with fields read by `(field p x)`.
- Constructors are globally unique within a module. Field names are unique within a constructor.
- A constructor is called like a function: `(At 3)`, `(Missing)`, `(Node :left (Leaf) :value 1 :right (Leaf))`. Nullary constructors are always written in parentheses: `(Missing)`, never a bare `Missing`.
- The named-argument rule (§4.2) applies to constructors exactly as to functions.
- Values compare structurally with `=` and print as `(Node (Leaf) 7 (Leaf))`.
- **Generic sum types and records** (v0.66, ToDo P1-4): `(type Name (type-params T...) (Ctor (field Type)...)...)`;
  the surface writes `type Name<T, ...> = ...` and applies types with `Name<T>` / `Tree<Int>` /
  `Result<Str, Int>`. A bare generic name or a wrong argument count is `E_TYPE_SYNTAX`. Constructor
  type arguments are inferred like function type arguments: `(Ok 3)` types as `Result<Int, ?>`, and
  the context checks it (a rigid type parameter never unifies with a concrete type). Field types are
  instantiated with the type arguments at `match`/`field` sites; exhaustiveness is per constructor
  name and unaffected. Hashing is position-based — renaming a type parameter changes no hash.
- Function type parameters (`fn f<T>(...)`, core `(type-params T)`) are unchanged. A function whose type parameter is compared (`>`, `<`, `<=`, `>=`) carries an implicit **Comparable constraint**: a call site binding it to anything other than `Int`/`Float`/`U64`/`Str` is `E_TYPE`.
- **Explicit constraints** (v0.80, ToDo P1-4 part 3): `fn f<T: Ord>(...)`, `fn g<T: Eq + Show, U>(...)`; core `(type-params (T Ord) (U Eq Show) V)`. `Ord`: ordered (`< <= > >=`; `Int`, `Float`, `U64`, `Str`), Rust bound `PartialOrd`. `Eq` (`==`) and `Show` (`show`) hold for every type a type parameter can stand for, so they document intent. A type parameter **with** declared constraints gets exactly those: comparing a `T: Eq` is `E_TYPE`. One **without** keeps the inferred Comparable constraint and gets the warning `W_IMPLICIT_CONSTRAINT` (a migration aid: declare `T: Ord`). A declared `Ord` is enforced at every call site even when the body does not compare (`constraint violated: 'f' requires T: Ord, got Bool`). An unknown constraint is `E_TYPE_SYNTAX`. Hashing: a declared `Ord` that the body already implies changes no hash (making an inferred constraint explicit is free); one the body does not need is part of the hash.

### 3.2 Invariants (v0.109)

`(invariant Ctor EXPR...)` in a type declaration, `invariant EXPR` after a record or a constructor in the surface, says what holds for the fields of every value made with `Ctor`:

```rust
type Order { items: List<Item>, total: Int }
  invariant total == sum_of(items)
type Shape = Circle(r: Int) invariant r > 0 | Rect(w: Int, h: Int) invariant w > 0 invariant h > 0 | Empty
```

- The expression is a pure Bool over the fields and may call pure functions of the module, but nothing that makes a value of the same type (`E_FORM`). It has no holes and no loops
  of its own. In the surface, `|` ends the invariant of a constructor; write `(a | b)` for the operation on numbers.
- **It is checked where a value is made, and only there**: every constructor call, in functions, tests, contracts and arguments of `run`. A violation is `E_TYPE_INVARIANT` at the
  constructor call. There is no way to change a field of a value, so a value that exists satisfies its invariant. If evaluating the invariant fails, that error is the result.
  Values that foreign Rust code returns are not checked.
- Compiled Rust checks it in a generated function `ax_make_Ctor`, under the same switch as the other contracts. Rust code that builds the variant directly bypasses it.
- `test` and `diff` only generate values that satisfy the invariants. A field that follows from the others, as `total` above, is computed; other rules are met by local search,
  and if none is found, `W_WEAK_COVERAGE` says so.
- `prove` may assume the invariants of parameters, results and list elements, and has to show them for every value the function makes, also without a contract.
- An invariant is part of the type's content hash. `diff` lists changed invariants, and `--spec-gate` fails if one is removed or replaced.

## 4. Expressions

| Form | Type rule | Notes |
|---|---|---|
| literal / `unit` | Int, Float, U64 (`123u64`), Bool, Str / Unit | |
| `NAME` | type of binding | params, `let` locals, loop vars, match binders, `result` (in `ensures` only) |
| `(if C T E)` | C:Bool, T and E same type | Both branches mandatory |
| `(let NAME V BODY)` | type of BODY | One binding; shadowing is an error |
| `(let ((N1 V1) (N2 V2)...) BODY)` | type of BODY | Sequential bindings (each sees the previous); sugar for nested `let` |
| `(cond (C1 E1)... (else E))` | common type | Sugar for nested `if`. The `else` clause is **mandatory**, so no case is left unhandled |
| `(do E1 ... En)` | type of En | Sequencing |
| `(loop CLAUSE...)` | type of `result` | Verified iteration in constant stack; see §4.1 |
| `(match E (case (Ctor b...) BODY)...)` | common type of the bodies | Exhaustive, no catch-all; see §4.3 |
| `(forall (N LO HI) BODY)`, `(exists (N LO HI) BODY)` | Bool | N:Int ranges over `LO .. HI-1`; BODY: pure Bool. Short-circuits. Mainly for contracts: `(forall (i 1 (len xs)) (<= (get xs (- i 1)) (get xs i)))` |
| `(fail VALUE)` | Never | VALUE must match the declared fail type (`Str` for untyped `(effects fail)`, or a value of T for `(effects (fail T))`); adds effect `fail` |
| `(try (F ARGS...))` | `(Result T E)` | F: a function that may fail with E (`Str` if untyped) and returns T. The outcome as a value, §5.0. Removes effect `fail` of this call; the arguments may not fail |
| `(model :init E :next F ...)` | Bool | Only as the whole expression of a test: searches every state that can be reached, §6.3 |
| `(with-resource HANDLE ACQUIRE BODY RELEASE)` | type of BODY | HANDLE is bound to the `File` from ACQUIRE (which must be `(open PATH)`) in BODY and RELEASE (which must be `(close HANDLE)`). RELEASE is guaranteed to run after BODY, even if BODY fails. Adds `io` |
| `(field E NAME)` | the field's type | E must be a record (one constructor) |
| `(lambda (X...) BODY)`, `(lambda ((X T)...) BODY)` | `(Fn (T...) R)`, or as the last argument of `map filter fold any all count position` | v0.79: a lambda is a value. As the last HOF argument its parameter types come from the list (as before); elsewhere each parameter is annotated `(X T)` or typed by the expected function type (a parameter of type `Fn`, the return type). A lambda value must be pure (function types carry no effects); `fail` is not allowed inside any lambda |
| `F` (a function name) | `(Fn (T...) R)` | v0.79: a pure, non-generic user function used as a value |
| `(V ARGS...)` | R | v0.79: a call through a local or parameter `V` of type `(Fn (T...) R)`; positional arguments only |
| `(list E1 ... En)` | (List T) | n ≥ 1, all elements of type T |
| `(nil T)` | (List T) | Empty list (type is explicit) |
| `(F ARGS...)` | F's return type | User function or constructor; adds F's declared effects; see §4.2 |

### Builtins

| Name | Signature | Precondition | Effect |
|---|---|---|---|
| `+` | Int Int Int... → Int; Float Float... → Float; U64 U64... → U64 (wrapping); Str Str... → Str; (List T) (List T)... → (List T) | | Variadic (2+): adds Ints/Floats, concatenates strings/lists |
| `*` | Int Int Int... → Int; Float Float... → Float; U64 U64... → U64 (wrapping) | | Variadic (2 or more) |
| `-` | Int Int → Int; Float Float → Float; U64 U64 → U64 (wrapping) | | |
| `div mod` | Int Int → Int (floor) | divisor ≠ 0 | |
| `quot rem` | Int Int → Int (truncating, like C/Rust); U64 U64 → U64 | divisor ≠ 0 | `(quot -7 2)` = -3, `(rem -7 2)` = -1 |
| `fdiv` | Int Int → Int (truncating); U64 U64 → U64; Float Float → Float (real division) | divisor ≠ 0 | Surface `/`; `(fdiv 7 2)` = 3, `(fdiv 7.0 2.0)` = 3.5 |
| `to_float` | Int → Float | \|n\| < 2^1024 | `(to_float 3)` = 3.0; rounds to nearest. The precondition is vacuous for a 64-bit Int (always fits) but is enforced in both backends |
| `neg` | Int → Int; Float → Float; U64 → U64 (wrapping) | | Unary minus; surface `-x` |
| `to_u64` | Int → U64 | | Modulo 2^64, like C's `(uint64_t)` cast: `(to_u64 -1)` = 18446744073709551615u64 |
| `to_int` | U64 → Int | value ≤ 2^63−1 | |
| `& \| ^ << >>` | Int Int → Int; U64 U64 → U64 (shifts: U64 Int → U64) | shift count in 0..63 | Bitwise and / or / xor / shift-left / shift-right. An Int left shift is multiplication by 2^n (an `E_OVERFLOW` in both backends, like `*`); a U64 left shift drops the high bits and its right shift is logical. In surface syntax `<<`/`>>` are written `shl`/`shr` (the `>>` tokens collide with `List<List<Str>>`) |
| `~` | Int → Int; U64 → U64 | | Bitwise not |
| `shl shr` | Int Int → Int | 0 ≤ shift < 64 | Surface names for `<<`/`>>` |
| `< <= > >=` | Int Int → Bool; Float Float → Bool; U64 U64 → Bool (unsigned); Str Str → Bool | | |
| `=` | T T → Bool | | |
| `and`, `or` | Bool Bool Bool... → Bool | | Variadic (2 or more), short-circuit |
| `not` | Bool → Bool | | |
| `concat` | Str Str → Str | | |
| `show` | T → Str | | |
| `len` | (List T) → Int | | |
| `get` | (List T) Int → T | 0 ≤ i < len | |
| `push` | (List T) T → (List T) | | (persistent, returns a new list) |
| `cons` | T (List T) → (List T) | | Prepend: a new list with `x` at the front. Forward list construction without a `reverse` helper |
| `cat` | (List T) (List T) → (List T) | | Concatenate two lists |
| `set` | (List T) Int T → (List T) | 0 ≤ i < len | Persistent update: a new list with element i replaced. The Rust backend does it in place when the list is uniquely owned |
| `range` | Int → (List Int) | n ≥ 0 | `0 .. n-1` |
| `last` | (List T) → T | list not empty | |
| `pop` | (List T) → (List T) | list not empty | Without the last element; in place in Rust when uniquely owned |
| `slice` | (List T) Int Int → (List T) | 0 ≤ from ≤ to ≤ len | Elements `from .. to-1` |
| `code` | Str → Int | str-len = 1 | Character code: `(code "a")` = 97 |
| `codes` | Str → (List Int) | | All code points of the string, in order |
| `text` | (List Int) → Str | every element a Unicode scalar value | A string from a list of code points (inverse of `codes`) |
| `str-index-of` | Str Str → (List Int) | | Code-point index of the first occurrence, or empty |
| `str-trim` | Str → Str | | Removes leading/trailing U+0020 spaces only |
| `min`, `max` | Int Int → Int; Float Float → Float; U64 U64 → U64 | | `(min a b)` is `b` if `b < a`, else `a` (`max` likewise with `>`), so a `NaN` or `-0.0` argument gives the same result in the interpreter and compiled code |
| `str-len` | Str → Int | | Length in Unicode code points |
| `str-code` | Str Int → Int | 0 ≤ i < str-len | Code point at index i |
| `str-char` | Str Int → Str | 0 ≤ i < str-len | One-character string at index i |
| `str-from-code` | Int → Str | a Unicode scalar value | One-character string |
| `str-sub` | Str Int Int → Str | 0 ≤ from ≤ to ≤ str-len | Code points `from .. to-1` |
| `str-split` | Str Str → (List Str) | separator ≠ "" | Keeps empty parts: `"a  b"` split on `" "` → `("a" "" "b")` |
| `str-join` | (List Str) Str → Str | | |
| `str-to-int` | Str → (List Int) | | Strict: optional `-`, then ASCII digits only, must fit in 64 bits. One element on success, empty otherwise |
| `str-lt` | Str Str → Bool | | Code-point (lexicographic) order |
| `print` | Str → Unit | | `io` |
| `open` | Str → File | file exists | `io`; only as the ACQUIRE of `with-resource` |
| `read` | File → Str | | `io`; the whole file as one string |
| `close` | File → Unit | | `io`; only as the RELEASE of `with-resource` |

**Library (v0.8)**, not reserved (a user function with the same name takes precedence): `map`, `filter`,
`fold` (init, then `(lambda (acc x) ...)`), `any`, `all`, `count`, `position` (→ `(Option Int)`), `contains`,
`find` (→ `(Option Int)`; lists and substrings), `sort` (Int or Str lists), `reverse`, `sum`, `chars`, `split`,
`join`, `trim`, `starts_with`, `ends_with`, `upper`, `lower`, `parse_int` (→ `(Option Int)`), `is_digit`,
`is_alpha`, `is_space`, `is_upper`, `is_lower` (ASCII), `to_str`, `unwrap_or`, `is_some`, `is_none`, `abs`.
`len`, `get` and `slice` also accept strings (code points); `+` concatenates strings and lists; `< <= > >=` compare
strings by code point; `range` also takes `(range a b)`.

### 4.5 One semantics (v0.64, ToDo P0-2): interpreter ↔ compiled Rust

The interpreter and compiled Rust must agree on **values and errors**; `tools/difftest.py` compares
outcomes (a value, or an error whose message equals the Rust panic text) on every transpilable
example with boundary values (Int ±2^63 boundaries, Float NaN/±inf/−0.0/subnormals, U64 0/2^63/2^64−1,
strings with `\r`, `\x1d`, `\u2028`). `examples/semantics.axs` pins one function per divergence class
under both `axon.py test` and `cargo test`.

| Operation | Interpreter | Compiled Rust |
|---|---|---|
| Int `+ - *`, unary `-`, `abs`, `sum`, `shl` overflow | `E_OVERFLOW`, message = Rust panic (`attempt to add/subtract/multiply/negate/shift left with overflow`) | panic (checked, also in release: `overflow-checks = true`) |
| Int `quot`/`div`/`fdiv` (surface `/`) of −2^63 by −1 | `E_OVERFLOW` `attempt to divide with overflow` | panic (checked `a / b`) |
| Int `rem`/`mod` of −2^63 by −1 | `E_OVERFLOW` `attempt to calculate the remainder with overflow` | panic (`a % b`) |
| Int `quot`/`rem`/`fdiv` | truncation toward zero (C-style) | `a / b`, `a % b`, `ax_quot`/`ax_rem` |
| Int `div`/`mod` | floor (Python-style) | `ax_div`/`ax_mod` (floor, no overflowing intermediate) |
| Int `>>`/`shr`, `<<`/`shl` count | `E_REQUIRES` `precondition of builtin '…' violated: 0 <= shift < 64` | `ax_shift_fail` panic, same text |
| Int literal out of i64 range | load-time error `integer literal … does not fit in i64 (Int is 64-bit signed)` | same load-time error (both backends share the loaders) |
| `to_int` (U64 > 2^63−1) | `E_REQUIRES` `precondition of builtin 'to_int' violated: value <= 9223372036854775807` | `ax_to_int` panic, same text |
| `to_float` (\|n\| ≥ 2^1024) | `E_REQUIRES` `precondition of builtin 'to_float' violated: \|n\| < 2^1024` | vacuous for i64 (cannot trigger); the interpreter enforces it for parity |
| U64 `+ - * neg & \| ^ <<` | wraps modulo 2^64 (`U64` dunders) | `wrapping_*` operations |
| U64 `>>` | logical shift | `a >> n` (u64) |
| U64 `quot`/`rem`/`fdiv` | unsigned division | `a / b`, `a % b` (u64) |
| Float arithmetic | Python `float` (binary64, RNE) | `f64` (IEEE-754, RNE) |
| Float `/` by 0.0 (incl. −0.0) | `E_REQUIRES` `precondition of builtin 'fdiv' violated: divisor != 0` | `ax_fdiv` panic, same text |
| Float `min`/`max` with NaN/±0 | `b < a ? b : a` (Python's order) | `ax_fmin`/`ax_fmax` (same order, never `f64::min/max`) |
| Float `show` (NaN, ±inf, subnormals, exponents) | `str(float)` | `ax_show_float` (same shortest-decimal form) |
| Division/modulo/`get`/`slice`/`pop`/`last`/shifts preconditions | `E_REQUIRES`, `precondition of builtin '…' violated: …` | panic with the identical text |
| `show` of a Str | the string itself at the top level (quoted only when nested in a list) | `AxShow::show_top` (same) |
| `str-to-int` / `parse_int` | `[-2^63, 2^63)` strict decimal, else empty/`None` | `i64::from_str`, same range |
| String indexing | Unicode code points (never bytes) | `s.chars()` (UTF-8, code points) |

The runtime **contracts** (`requires`/`ensures`/loop `invariant`/`decreases`) are checked in the
interpreter always and in compiled code in debug builds (or with `--features contracts`); difftest
therefore compares only errors from function *bodies*, never from contract evaluation.

Builtins take **positional** arguments only. Builtin names, special forms (`if let do loop match case list nil fail and or forall exists`), `_`, `unit` and `result` are reserved.

All string operations work on Unicode code points, never bytes, so slicing can never produce invalid text. String literals support exactly four escapes: `\\`, `\"`, `\n`, `\t`; every other character, including non-ASCII, is written as-is. Diagnostics and `show` print strings the same way, so they can be pasted back into source.

### 4.1 Loops

```lisp
(loop
  (vars (NAME TYPE INIT)...)     ; required; INIT evaluated in the enclosing scope
  (invariant EXPR...)            ; optional; pure Bool
  (decreases EXPR)               ; required; pure Int measure, or `_`: termination unchecked (v0.94)
  (until EXPR)                   ; required; Bool
  (with (NAME EXPR)...)          ; optional; sequential per-iteration bindings, visible only in next
  (next EXPR...)                 ; required; exactly one new value per var, assigned simultaneously
  (result EXPR))                 ; required; the loop's value
```

Each iteration: (1) check every invariant; on failure `E_INVARIANT`. (2) If `until` holds, evaluate `result` and stop. (3) Evaluate the measure; it must be ≥ 0 and strictly smaller than in the previous iteration, otherwise `E_DECREASES`. (4) Evaluate `with`, then all `next` values, then rebind the vars. There is no mutation, `break` or `continue`. Loop and `with` names follow the no-shadowing rule. Diagnostics include `iteration`, `state` and `previous_state`.

Because of rule (3), a non-terminating loop is caught at the first iteration that fails to make progress.

**The inferred measure.** A surface `while` without `decreases` gets one from the comparisons that its condition joins with `&&`: `a < b` gives `b - a`, `a <= b` gives `b - a + 1`, and several are added up (v0.110), leaving out those whose variables the body never assigns and, if others remain, those that read an element (`xs[j] > x`). There is none, `_`, if the body plainly works both ways, towards the end and away from it (`q.push(x)` while `q` is emptied, `n = 3 * n + 1`), or if some way through the body stands still while a variable changes that decides which way is taken (`if n % d == 0 { n = n / d } else { d += 1 }`). A loop that only stands still or only runs away keeps its measure, so that `E_DECREASES` names it. If a variable is bounded on both sides (`i >= 0 && i < n`), only the bound that it moves to counts, and there is no measure if its step is a variable (`i += d`). Only distances between `Int`s count: `while y < 3.0` has no measure (until v0.109 it was refused with `E_TYPE`). The guess decides only what is checked, never what a program computes.

**Loops without a measure (v0.94).** `(decreases _)`, which is also what a surface `while` means when no measure is given and none can be inferred, skips rule (3). `check` reports `W_TERMINATION_UNCHECKED`; `prove` never reports a contract as proved if the function can reach such a loop; a unit test that can reach one is stopped after 10 s with `E_TIMEOUT`.

### 4.2 Named arguments

A call to a user function or constructor is **positional** `(f a b)`, **named** `(f :x a :y b)`, or a mix of both. Named arguments may come in any order. They bind first; the positional ones fill the remaining parameters in order, so `(f :y b a)` is `(f a b)`. Each parameter must be given exactly once.

**Rule:** if a callee has **two or more parameters of the same type**, a positional call emits `W_NAMED_REQUIRED` when a swap is **plausible** (v0.83, ToDo P3-7): an argument is a variable named after a *different* parameter of the same type, as in `clamp(lo, x, hi)` for `clamp(x, lo, hi)`. Literals, expressions and unrelated names do not warn (until v0.82 every such positional call warned: 109 warnings over the examples, nearly all noise). The warning's `fix` contains the complete named rewrite of the call, which reveals the swap:

```json
{"code": "W_NAMED_REQUIRED", "path": "fn:clamp-score/body",
 "fix": "write (clamp :x s :lo 100 :hi 0)  (check that each value goes to the intended parameter)"}
```

It is a warning rather than an error because the author of a module wrote both the signature and every call site, so a swap is self-inflicted and immediately visible — and, in practice, a genuine swap is caught with a concrete counterexample by property testing once the call is no longer blocked. Named arguments are resolved to declaration order before hashing, so the call style never changes a hash.

### 4.3 Pattern matching

```lisp
(match result
  (case (At i)    (= (get xs i) key))
  (case (Missing) (not (contains xs key))))
```

- The scrutinee must have a declared type.
- Each constructor of that type must appear **exactly once**. A missing constructor is `E_NONEXHAUSTIVE`, with a `fix` listing skeleton cases that use the field names as binders. A duplicate is `E_REDUNDANT_CASE`. An unknown constructor is `E_TYPE`, listing the valid `constructors`.
- Adding a constructor to a type therefore makes every `match` on it fail until it is updated. A last case `(case (_) BODY)` (surface: `_ => ...`) is accepted since v0.94 as shorthand: it is expanded to the missing constructors when the module loads, so it hashes like the written-out match, and `W_WILDCARD` lists the constructors it hides, because a later one would be hidden silently.
- A pattern binds every field positionally. Use `_` to ignore a field. Binders follow the no-shadowing rule.
- The core has only this form. The other patterns of the surface (literals, ranges, `|`, nested patterns, guards, several values; `if let`, `let ... else`; v0.106, SURFACE.md "Patterns") are translated to it and to `if`: a `match` on numbers has the hash of the same chain of `if`s. The translation decides whether the cases are complete (`E_NONEXHAUSTIVE`, naming a value without a case) and whether each can be reached (`E_REDUNDANT_CASE`).
- All case bodies must have the same type (`Never` is compatible).

## 5. Effects

Effects: `io`, `fail`, `ffi`, and since v0.96 `clock`, `random`, `fs`, `net` (§5.1). Purity is the default: an omitted `(effects ...)` clause means pure. For every function, *inferred effects(body)* must be a subset of the *declared effects*. A user call contributes the callee's **declared** set. Contracts must be pure, and tests may not use `io`. A declared effect that is never performed produces warning `W_UNUSED_EFFECT`.

`ffi` is contributed by calling an `(extern ...)`. A foreign **Rust** function, declared with `(rust "path")`, type-checks and compiles to Rust but cannot run in the interpreter (`E_FFI`).

A foreign **C** function (v0.82, ToDo P2-6), declared with `(c "symbol" "library" (ARG-KIND...) RET-KIND)`, runs in both backends: the interpreter calls it through `ctypes`, compiled Rust through a `#[link(name = "library")]` block and a generated wrapper.
- **Argument kinds** take the extern's parameters in order: `long`/`int` (Int), `ulong`/`uint` (Int or U64), `double` (Float), and `bytes` (a `List<Int>`, passed as `x & 0xff` bytes, or a `Str`, as UTF-8), which passes a pointer and its length (`unsigned int`). The result kind is one of the scalar kinds.
- **Load-time errors** (`E_FFI`): the library or the symbol is not found, or the kinds do not match the parameter or result types.
- **Contracts:** the extern's `(requires ...)` and `(ensures ...)` are checked at the boundary in both backends.
- **Effects:** `ffi` stays explicit in every caller. A function or test whose externs are all C-bound is property-tested and difftested like a pure one.

`fail` may be **typed**: `(effects (fail T))` declares that the function fails with a value of declared sum type T, and `(fail value)` must produce a value of exactly T. Untyped `(effects fail)` keeps the string payload. A function may declare at most one fail type, and a caller that propagates a callee's failure must declare the same type (calling callees with two different fail types is `E_EFFECT`).

### 5.0 Handling and describing failures (v0.111)

**`(try (f args...))`** evaluates the call and gives `Ok(v)` if it returns `v` and `Err(e)` if it fails with `e`, of the builtin type `Result<T, E> = Ok(value: T) | Err(error: E)`
(core names `Result__0`, `Ok__0`, `Err__0`). Its type arguments are the return type and the fail type of `f`.

- Only `(fail ...)` is caught. A broken contract, an overflow, or a wrong index is an error in the program and ends it, inside `try` as outside.
- An argument that may fail has to be computed before, or in a `try` of its own: `(try (f (g x)))` would not say whose failure it is.
- A `try` whose value nothing reads is `W_FAILURE_IGNORED`.

**`(fails C1 ... Cn)`** (surface: `fails if C`, repeatable) says when: with these conditions evaluated on entry, after `requires`,

- the function fails if at least one of them holds, and
- it returns if none of them holds.

Both directions are checked, by `test`, at every call and in compiled Rust, and proved by `prove`. A violation is `E_FAILS`, blamed on the function. Without the clause, a declared `fail`
says only that a failure is possible, as before. `ensures` still speaks about returned values only.

- The clause is part of the function's hash, `context` and `render` show it, and `diff` compares old and new conditions: `weakened` / `strengthened` / `changed` with an input.
- `prove` uses the clause at calls: after a call that passed, no condition held; `Ok` and `Err` of a `try` are the two cases. Without a clause it knows nothing about when a callee fails.
  Which error value a function fails with is not stated and not known to callers.
- Not proved, but tested: functions that may fail and contain a loop or call themselves (`unbounded`, with the reason).

### 5.1 The outside world (v0.96)

| Operation | Type | Effect | Meaning |
|---|---|---|---|
| `(now_ms)` | Int | `clock` | Milliseconds since 1970 |
| `(random_int LO HI)` | Int | `random` | Uniform in LO..=HI; `E_REQUIRES` if LO > HI |
| `(read_file PATH)` | (Option Str) | `fs` | The UTF-8 text, or `None` if it cannot be read |
| `(write_file PATH TEXT)` | Bool | `fs` | Creates or replaces the file; false if that fails |
| `(http_get URL)` | (Option Str) | `net` | The body of a successful GET (10 s, at most 10 MB), else `None` |

A function of the module with the same name takes precedence. Who answers depends on who runs the program:

- **Unit tests** (both backends): an empty file system that keeps what is written, a clock that ticks 1 ms per call, a
  fixed random sequence, no network.
- **Property tests and `diff`:** arbitrary answers, including failing reads and writes, that depend only on the arguments of
  the tested function. A counterexample lists them under `world`. `diff` also compares the files written.
- **`run`:** the real world. `fs` and `net` need `--allow fs,net`, otherwise `E_CAPABILITY`. `io` (`open`, `print`) predates
  this and is not restricted, so `--allow` is not a sandbox for modules that declare `io` or `ffi`.
- **Compiled Rust:** the real world outside tests; `net` is not available (`E_RUST_UNSUPPORTED`).

`run ... --record FILE` writes every operation and its answer to a JSON file, also when the run fails; the file contains
whatever was read, so do not commit one with secrets in it. `run ... --replay FILE`, and
`(test NAME (replay "FILE") EXPR)`, in the surface `test NAME replay "FILE": EXPR` with FILE relative to the module,
give the same answers again. A call that differs from the recording, or is missing, is `E_REPLAY`. In Rust such tests are ignored.

`prove` skips functions with any of these effects: equal arguments do not mean equal results.

## 6. Contracts and testing

- `requires` is checked on every call. A violation is `E_REQUIRES`, blamed on the **caller** (`path` = the call site, `callee` = the clause).
- `ensures` is checked on every return. A violation is `E_ENSURES`, blamed on the **function**.
- Builtin preconditions behave exactly like user `requires`.
- If call depth exceeds 100,000 (until v0.87: 3,000; ToDo P2-5), the result is `E_DEPTH`, blamed on the function that occurs most often on the call stack, with its last 3 argument sets in `recent_calls`. Compiled Rust recurses on the native stack: the generated `.cargo/config.toml` gives `cargo test` threads a 1 GiB stack (`RUST_MIN_STACK`), enough for that depth; a program calling deep recursion from its own threads must give them a large enough stack. Python's own recursion limit (only reachable with values nested more deeply than this) is also reported as `E_DEPTH`.
- **Self tail calls** (v0.81, ToDo P2-5) do not count: a call of the function itself in tail position (through `if`, `let`, `do`, `match`) runs in constant stack in the interpreter (a trampoline) and in compiled Rust (a loop over `mut` parameters). `requires` is checked on every call; each frame's `ensures` is checked on the way out, innermost first. A non-terminating self tail recursion therefore loops instead of raising `E_DEPTH`: the property tester reports it as `W_SLOW` with the number of tail iterations ("it may not terminate"), and `prove` checks termination.
- Values inside diagnostics are truncated (lists after 8 elements: `(list 0 1 ... ...+4992 more)`).
- **Cost of list updates** (v0.86, ToDo P2-5). Lists are values: `push`, `set`, `+` and `cat` return a new list and never change the old one. The interpreter still updates a list in place when the old value can never be observed again, so building or updating a list in a loop is linear. This applies in two cases. (1) A loop iteration whose `with` binding or `next` value ends in an update of a variable, where no later binding or `next` value of that iteration mentions any name of that list. (2) A list that only the builtin's argument holds, such as the result of a call (`build(n - 1).push(n)`). An exact reference count proves that nothing else holds the list, and the loop diagnostics' `previous_state` still shows the old value. Compiled Rust gets the same costs from `Rc::make_mut`, from the Vec mode for list loop variables, and (v0.87) from the String mode for Str loop variables that are only appended to (RUST_BACKEND.md).

### 6.1 Property testing (`test`)

Every non-`io` function gets 300 random inputs that satisfy its `requires`, with a deterministic seed. Inputs can be bounded with the `(domain ...)` clause. Each case has a 2-second limit and each function a 30-second budget; exceeding either gives `W_SLOW` with the offending input. A case that runs out of time while its call stack is deeper than 3,000 calls (the depth limit until v0.87) is an `E_DEPTH` counterexample instead ("call depth was N … when the case ran out of time"). It is not minimized, because each shrinking attempt would take the full 2 seconds. A shrinking attempt that runs out of time ends the shrinking and keeps the counterexample found so far. Progress is printed to stderr, one line per function. Unit tests that call (directly or indirectly) a function with type errors are reported as `skipped`, not run. An unexpected interpreter failure is reported as `E_INTERNAL`, never as a Python traceback. Generators exist for all types, including declared sum types; recursive types are depth-bounded. A `fail` outcome is allowed (it is declared). Any contract violation is reported as a counterexample, **minimized** (shrunk to the smallest input that still fails) before being reported.

**Coverage warning.** If more than 90% of generated inputs are rejected by `requires`, or fewer than 300 valid cases are found, the result carries `W_WEAK_COVERAGE`: a "passed" result would otherwise hide that almost nothing was tested. The usual fix is a harness function that builds valid inputs (as `search-any` sorts a random list before calling `bsearch`).

### 6.2 Mutation testing (`mutate`)

Mutation testing answers *"are my contracts and tests strong enough to notice a wrong body?"* For each function, every single-point mutation of its body is generated:

| Mutation | Example |
|---|---|
| Arithmetic operator | `+ → -`, `- → +`, `* → +` |
| Comparison | `< → <=`, `< → >`, `<= → <`, `<= → >=`, `> → >=`, `> → <`, `>= → >`, `>= → <=` |
| Logic | `and ↔ or` |
| Equality | `(= a b) → (not (= a b))` |
| Integer literal | `n → n+1`, `n → n-1` |
| Boolean literal | `true ↔ false` |
| Conditional | swap the `then`/`else` branches of `if` |

Contracts, loop `invariant`s and `decreases` measures are **never** mutated: they are the judges. A mutant is **killed** if it fails to type-check, if any unit test fails, or if property testing (40 cases per judge) finds a counterexample in the mutated function or in any function that transitively calls it. Otherwise it **survives** and is reported with its path and description.

A surviving mutant means one of two things. Either no contract, test or caller distinguishes the change, so the spec is too weak; or the mutant is *equivalent* (same behavior, such as `x < 0` vs `x <= 0` in `abs`). The tool cannot tell these apart; the author must decide.

### 6.3 Models: every state that can be reached (v0.112)

A property test draws single inputs. A model is about sequences: what can happen after what, in every order.

```rust
model payment {
  init [start()]                    // the states it starts in: a List<S>. S can be any type without functions
  next send                         // Fn(S) -> List<S>: the states that this step can lead to, [] if it is not possible now
  next arrive                       // at least one `next`; the names appear in a trace
  always charged_once               // Fn(S) -> Bool: holds in every reachable state
  reaches |w| w.paid                // Fn(S) -> Bool: holds in some reachable state, so the model is not empty talk
  ends |w| w.paid || w.tries == 3   // Fn(S) -> Bool: only here may no step be possible; elsewhere that is a mistake ("stuck")
  limit 5000                        // stop after so many states
}
```

In the core it is a test: `(test payment (model :init E :next F :next G :always P ...))`, and it is allowed only there.

- **Search.** Breadth first, so the trace to a mistake has as few steps as possible. Two states are the same if they are equal; `0.0` and `-0.0` are two states. `always` and `reaches` are
  evaluated when a state is found, `next` and `ends` when it is its turn.
- **What the model runs is the program.** The steps call ordinary functions, whose contracts and type invariants are checked at every call. A broken one, or an overflow, is reported with the
  steps that lead to it.
- **What the result claims.** `every reachable state: N states, ...` only if the search came to its end. With `limit` it can end before: `not every state, stopped at the limit`, which passes, because the author has
  asked for it. Without `limit`, more than 100,000 states or 60 seconds are `incomplete`, which does not pass; the same if a `reaches` was not found before the limit.
- It is a statement about this model, for its numbers: three tries, one payment. It is no proof for four.
- `test` runs models, `verify` those whose functions changed, `mutate` uses them to judge mutants, `evidence` lists them, `diff` shows changed and removed ones. Compiled Rust has the same
  search as a `#[test]`, without the trace and the time limit.
- Not expressible: that something happens *eventually* under fair scheduling, and properties of a step rather than of a state (keep the old value in the state).

## 7. Content hash

`hash(fn) = "#" + sha256(json(canon))[:12]`, where

```
canon = ["fn", param_types, return_type, sorted_effects,
         canon(requires), canon(ensures), canon(body)]
```

and `canon` replaces parameters with `$p<i>`, `let`/loop/`with`/match-binder locals with `$l<depth>`, `result` with `$r`, recursive self-calls with `@self`, calls to other functions with `@<callee hash>` (functions that call each other in a cycle are hashed as a group, so each hash depends on all of them, v0.101), and constructors with `ctor:Type.Ctor`. Named arguments are put in declaration order, and match cases are sorted by constructor. Docs and all local names are excluded. Prototype limitations: mutual recursion hashes by name (`@cycle:NAME`), and type and constructor names (not their structure) are part of the hash.

## 8. Diagnostics

All tool output is JSON (except `context` and `render`), and starts with a one-line `summary` field, such as `"OK: 0 errors, 10/10 unit tests passed, 8/8 functions property-tested"`. Mutation survivors are reported as source snippets: `"(< n 0) -> (<= n 0)"`. A diagnostic is:

```json
{"code": "E_...", "message": "...", "path": "fn:NAME/body/3/1", "fix": "...", "line": 12, "file": "...", "...": "extra fields"}
```

A path is `fn:NAME/<clause>[/i]...` (or `type:NAME/...`, `test:NAME`), where each integer is a child index into the S-expression (index 0 = head). For named calls, the path of an argument points to its value, not its keyword.

| Code | Meaning |
|---|---|
| `E_PARSE` | Malformed S-expression |
| `E_FORM` | Malformed form or clause |
| `E_MISSING_CLAUSE` | Required fn or loop clause absent |
| `E_RESERVED`, `E_DUPLICATE` | Name is reserved / defined twice |
| `E_TYPE_SYNTAX`, `E_TYPE` | Unknown type / type mismatch (also unknown constructor in a pattern) |
| `E_ARITY` | Wrong number of arguments, binders or `next` values |
| `E_UNBOUND` | Unknown name, function, or named parameter |
| `E_SHADOW` | Rebinding an existing name |
| `E_NAMED_REQUIRED` | (removed in v0.28 — now a warning, `W_NAMED_REQUIRED`) |
| `E_NONEXHAUSTIVE`, `E_REDUNDANT_CASE` | `match` misses a constructor or value, or a `let` pattern may not match / a case that can never match |
| `E_EFFECT`, `E_EFFECT_SYNTAX`, `E_IMPURE_CONTRACT` | Effect violations |
| `E_REQUIRES`, `E_ENSURES` | Contract violations at runtime |
| `E_OVERFLOW` | An Int operation overflowed (Int is 64-bit signed in both backends); the message is the exact panic text of compiled Rust, e.g. `attempt to add with overflow` |
| `E_FAILS` | A function failed although none of its `fails if` conditions holds, or returned although one does (§5.0) |
| `E_TYPE_INVARIANT` | A value would break the invariant of its type (§3.2) |
| `E_INVARIANT`, `E_DECREASES` | Loop invariant violated / measure not decreasing |
| `E_DEPTH` | Recursion too deep or non-terminating |
| `E_HOLE` | The program reached a hole, with the type needed (`expected`) and the values `in_scope` (§9.3) |
| `E_CAPABILITY` | `run` without `--allow` for an operation that needs it |
| `E_REPLAY` | A recording is unusable, or the program called the outside differently than recorded |
| `E_TIMEOUT` | A unit test ran for 10 s in code that can reach a loop without a measure |
| `E_USAGE`, `E_INTERNAL` | CLI misuse / interpreter bug |
| `E_RUST_RANGE` | Integer literal does not fit the Rust backend's `i64` (use `U64` and a `u64` literal for unsigned 64-bit values) |
| `W_HOLE` | A hole: the type it needs and the names in scope |
| `W_BUILTIN` | The program declares `Option<T>`, which is builtin (v0.104). The declaration is ignored |
| `W_TERMINATION_UNCHECKED` | A loop without a measure |
| `W_FAILURE_IGNORED` | Nothing reads the value of a `try` (§5.0) |
| `W_WILDCARD`, `W_RUST_SYNTAX` | A case `_` and the constructors it hides / syntax of another language and how it was read (SURFACE.md) |
| `W_UNUSED_EFFECT` | Declared effect never performed |
| `W_WEAK_COVERAGE` | Property test rejected > 90% of inputs |
| `W_SLOW` | A property-test case or function exceeded its time limit |

## 9. CLI

```
axon.py check   FILE              static checks -> {ok, errors, warnings, functions: {name: hash}}
axon.py test    FILE              check + unit tests + property tests (+ coverage warnings)
axon.py verify  FILE [FN...]      hash-keyed incremental verification: re-check/test only what changed since the last verify
axon.py prove   FILE [FN...]      contracts: bounded exhaustive over (domain ...); without a domain, an SMT backend (z3) for Int/Bool/Str/List/U64/Float and, since v0.108, tuples, records, sum types and Option of these (not of Float, and no type that contains itself) (recursion with proved termination, loops with invariant/decreases); each contract proved / refuted (replayed counterexample) / unbounded
axon.py evidence FILE [FN...|--full]  how well each contract is established: proved | proved_in_domain | tested | assumed | unchecked | refuted, with the weakest link (§9.2)
axon.py mutate  FILE [FN...]      mutation testing -> {score, mutants, killed, functions: [...survivors]}
axon.py context FILE FN           minimal Axon text needed to edit FN (see below)
axon.py diff    OLD NEW [FN...]   what an edit changed: the smallest input on which the two versions of a function differ, contracts/tests/domains that got weaker (§9.1); `diff FILE --rev REV` compares with a git revision
axon.py impact  FILE [FN]         what an edit to FN would break: transitive dependents, affected tests, contracts at risk (the whole call graph when FN is omitted)
axon.py run     FILE FN ARG...    ARG are Axon expressions, e.g. "(list 1 2 3)"; positional; [--allow fs,net] [--record FILE | --replay FILE] (§5.1)
axon.py hash    FILE              {hashes, duplicates}
axon.py render  FILE              optional human-readable view (not parseable)
axon.py rust    FILE OUTDIR       transpile to a Cargo crate (see RUST_BACKEND.md); only checked modules
```

### 9.1 `diff` output (v0.92)

`diff OLD NEW [FN...]` or `diff FILE --rev REV [FN...]`; options `--cases N` (300), `--seconds S` per function (10),
`--spec-gate`. Functions are matched by name, and a function that only changed its name by content hash (`renamed`).
Every function whose hash changed gets one entry in `functions`:

| `status` | Meaning |
|---|---|
| `changed` | `input` is a minimized input on which the versions differ, `old` and `new` are the outcomes (a value, `fail(...)`, an error code, printed text), `differs` is `k/n` cases |
| `no_difference_found` | `cases` inputs gave equal outcomes. This is a sample, **not** a proof of equivalence |
| `not_compared` | the `reason`: the signature changed, it takes a function value, reads files, or does not check |

`edited` is true if the function's own text changed (then `affects` lists its dependents) and false if only a callee
did (then `via` names the edited ones). `now_rejected` / `now_accepted` is an input that only the old / only the new
precondition admits. Inputs are random, biased toward the constants of the changed code, plus the arguments of
unit tests; both preconditions must hold. A generic function is compared at `Int`.

`contracts` compares `requires` and `ensures` clause by clause. The verdict (`weakened`, `strengthened`, `narrowed`,
`widened`, `equivalent`, `different`) comes from set inclusion, from an example (`now_allowed`: a result the new
`ensures` accepts and the old one did not), or from the SMT backend; without either it is `changed, review it`.
`spec_review` lists what may have made checks pass by asking for less: `ensures` not shown to be at least as
strong, `requires` not shown to accept at least as much, removed or changed tests, narrowed domains, removed
functions with contracts. With `--spec-gate` a non-empty list fails the command (exit 1): run it in CI against the
approved revision, where the author of the edit cannot change the baseline.

### 9.2 How certain is a result? (v0.93)

`evidence FILE [FN...]` gives every contract the strongest level this run reached. Without names, functions that have no contract and rest on nothing weaker than `tested` are only named (`no_contract`); `--full` describes them all (v0.103).

| Level | Meaning |
|---|---|
| `proved` | holds for all inputs (SMT) |
| `proved_in_domain` | holds for every input inside the declared `domain`, not outside it |
| `tested` | held on `cases` random inputs; `not_proved` says why there is no proof, `weak` that few inputs qualified |
| `assumed` | the contract of an `extern`: a statement about foreign code |
| `unchecked` | nothing ran |
| `refuted` | an input breaks it (the command fails) |

A function without a contract is `no_contract`. `weakest_link` names the weakest function among its transitive callees
if that is weaker than the function's own level.

`prove` summaries start with `OK` only if every contract was proved (`complete: true`), with `INCOMPLETE` if some
were, and with `NOTHING PROVED` if none was; the last is not `ok` (exit 1). `verify` records only what passed, so a
failure is reported on every run until it is fixed, and a test runs again when its own text changes.

### 9.3 Explicit unknowns (v0.94)

**Holes.** `(??)` or `(?? TYPE)`, in the surface `??` or `?? : TYPE`, stands for an expression that is not written yet. It
type-checks; its type comes from the context, or is stated. `check` succeeds and lists every hole (`W_HOLE`) with the
type needed and the names in scope. Everything that does not reach the hole runs as usual: `test` and `verify` report
`INCOMPLETE` (exit 1) with, per function, the number of cases that passed and that reached a hole; evaluating a hole
is `E_HOLE`. A function that can reach a hole is never `proved`, and a module with holes cannot be compiled or
mutation-tested.

**Assumptions.** `assume "TEXT"` in the surface (at the top level, among the clauses of a function, or as a statement,
where it belongs to the enclosing function); in the core `(assume "TEXT")` or the clause `(assumes "TEXT"...)`. It
records something the author believes but nobody confirmed. It has no runtime effect and is not part of the content hash;
`check`, `test`, `verify`, `prove` and `evidence` list it under `assumptions`, `evidence` also per function (`assumes`,
including those of its callees), and `diff` reports added and removed ones. The tools do not judge whether it is true.

### `context` output

`context FILE FN` prints valid Axon text (S-expressions are more compact than JSON) containing:

1. the declarations of the types involved;
2. the **headers** of FN's direct callees, with bodies omitted because their contracts are their interface;
3. the headers of every function mentioned in those contracts, transitively;
4. for callees **without `ensures`**, their body as well, since the body is then the only specification;
5. FN's full definition;
6. FN's direct callers, with hashes (everything an edit could affect);
7. a size line comparing the context with the whole file, e.g. `257 lexemes vs 1327`.

Exit code is 0 on success and 1 on any error, counterexample or failed test. `mutate` exits with 0 even when mutants survive: survivors are information, not failures.
