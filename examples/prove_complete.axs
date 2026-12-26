// Prover completeness suite (ToDo P0-1). Every contract here is TRUE (so `test` finds no
// counterexample); `prove` should report as many as possible as "proved". The goal is to show what
// the provers *can* prove and to guard against regressions in coverage. Since v0.63 the SMT backend
// (z3) proves all but one of the original 30, and since v0.108 also that one, a `match` on an Option;
// the short-circuit cases were added by the review of v0.75.
module prove_complete

// ---- linear integer arithmetic (symbolic_prove) ----
fn clamp(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn abs(n: Int) -> Int
requires n > -9223372036854775808
ensures result >= 0
{ if n < 0 { neg(n) } else { n } }

fn sign(n: Int) -> Int
ensures result >= -1 && result <= 1
{ if n < 0 { -1 } else if n > 0 { 1 } else { 0 } }

fn max2(a: Int, b: Int) -> Int
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn min2(a: Int, b: Int) -> Int
ensures result <= a && result <= b
{ if a < b { a } else { b } }

fn inc(n: Int) -> Int
requires n < 9223372036854775807
ensures result == n + 1
{ n + 1 }

fn double(n: Int) -> Int
requires n >= -4611686018427387904 && n <= 4611686018427387903
ensures result == 2 * n
{ n + n }

fn neg_twice(n: Int) -> Int
requires n > -9223372036854775808
ensures result == n
{ neg(neg(n)) }

fn avg_hi(a: Int, b: Int) -> Int
requires a <= b
ensures result <= b && result >= a
{ if a > b { a } else { b } }

// ---- list length (symbolic_prove length fragment) ----
fn double_len(xs: List<Int>) -> Int
ensures result == 2 * xs.len()
{ cat(xs, xs).len() }

fn append_len(a: List<Int>, b: List<Int>) -> Int
ensures result == a.len() + b.len()
{ cat(a, b).len() }

fn cons_len(xs: List<Int>) -> Int
ensures result == xs.len() + 1
{ cons(7, xs).len() }

fn push_len(xs: List<Int>, x: Int) -> Int
ensures result == xs.len() + 1
{ push(xs, x).len() }

fn list_lit_len() -> Int
ensures result == 3
{ [1, 2, 3].len() }

// ---- string length ----
fn concat_len(s: Str, t: Str) -> Int
ensures result == s.len() + t.len()
{ (s + t).len() }

// ---- string order (ordered_prove) ----
fn max2_str(a: Str, b: Str) -> Str
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn clamp_str(x: Str, lo: Str, hi: Str) -> Str
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn min2_str(a: Str, b: Str) -> Str
ensures result <= a && result <= b
{ if a < b { a } else { b } }

// ---- structural induction (inductive_prove), recursion with termination ----
fn append_len_rec(a: List<Int>, b: List<Int>) -> Int
ensures result == a.len() + b.len()
{ if a.len() == 0 { b.len() } else { 1 + append_len_rec(a.slice(1, a.len()), b) } }

fn list_len_rec(xs: List<Int>) -> Int
ensures result == xs.len()
{ if xs.len() == 0 { 0 } else { 1 + list_len_rec(xs.slice(1, xs.len())) } }

fn count_ones_rec(xs: List<Int>) -> Int
ensures result <= xs.len()
{ if xs.len() == 0 { 0 } else if xs[0] == 1 { 1 + count_ones_rec(xs.slice(1, xs.len())) } else { count_ones_rec(xs.slice(1, xs.len())) } }

// ---- loops (SMT: invariant/decreases clauses) ----
fn sum_loop(n: Int) -> Int
requires n >= 0 && n <= 100000
ensures result == n * (n + 1) / 2
{ var i = 0; var acc = 0;
  while i <= n
  invariant 0 <= i
  invariant acc * 2 == i * (i - 1)
  invariant i <= n + 1
  { acc = acc + i; i = i + 1 }; acc }

fn count_loop(xs: List<Int>) -> Int
ensures result <= xs.len()
{ var i = 0; var c = 0;
  while i < xs.len()
  invariant 0 <= i
  invariant c <= i
  invariant i <= xs.len()
  { if xs[i] == 1 { c = c + 1 }; i = i + 1 }; c }

// ---- U64 (SMT: bit-vectors, wrapping) ----
fn u64_id(x: U64) -> U64
ensures result == x
{ x }

fn u64_xor_twice(x: U64, m: U64) -> U64
ensures result == x
{ (x ^ m) ^ m }

fn u64_add_comm(a: U64, b: U64) -> U64
ensures result == b + a
{ a + b }

// ---- Float (SMT: IEEE-754 doubles; proofs assume non-NaN inputs) ----
fn float_neg_twice(x: Float) -> Float
requires x == x
ensures result == x
{ neg(neg(x)) }

fn float_scale_roundtrip(x: Float) -> Float
requires 1e-100 <= x && x <= 1e100
ensures result == x
{ x * 2.0 / 2.0 }

// ---- Option / sum type ----
fn opt_unwrap(o: Option<Int>, d: Int) -> Int
ensures result == d || result != d
{ match o { Some(v) => v, None => d } }

fn add3(a: Int, b: Int, c: Int) -> Int
requires a >= -3000000000000000000 && a <= 3000000000000000000 &&
          b >= -3000000000000000000 && b <= 3000000000000000000 &&
          c >= -3000000000000000000 && c <= 3000000000000000000
ensures result == a + b + c
{ a + b + c }

// ---- short-circuit guards (review of v0.75): an obligation or a callee's contract inside the
// right operand of `&&`/`||` or a branch of a value-level `if` only has to hold when that operand
// is evaluated. v0.75 required them unconditionally, so these true contracts were "unbounded". ----
fn first_is_one(xs: List<Int>) -> Bool
ensures result == (xs.len() > 0 && xs[0] == 1)
{ xs.len() > 0 && xs[0] == 1 }

fn head_or_zero(xs: List<Int>) -> Int
ensures result == 0 || xs.len() > 0
{ let t = if xs.len() > 0 { xs[0] } else { 0 }; t }

fn in_dom(x: Int) -> Int
requires x >= 0 && x <= 100
ensures result == x
{ x }

fn guarded_in_dom(a: Int) -> Bool
ensures result == (a >= 0 && a <= 100)
{ a >= 0 && a <= 100 && in_dom(a) == a }

// ---- a callee without `ensures` (ToDo R5): proved = total under its requires; its caller only has
// to establish that requires ----
fn safe_div(a: Int, b: Int) -> Int
requires b != 0 && a > -1000 && a < 1000
{ a / b }

// proved = total: the call establishes safe_div's requires (7 != 0, a in range); nothing is
// promised about the result, so no ensures could be proved here
fn div_by_seven(a: Int) -> Int
requires a > -1000 && a < 1000
{ safe_div(a, 7) }

// ToDo R14 (v0.78): self-calls in any expression position of the step case — under `&&`, in
// one branch of a value-level `if`, under `||`. The recursive requires (k >= 1) holds only where
// the call is evaluated; all three were unbounded until v0.77. The bounds keep the recursion depth
// (at most min(n, k)) far below the interpreter's 3000 frames, also for contract mutants.
fn depth_and(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0
{ if n == 0 { 0 } else { if k >= 2 && depth_and(n - 1, k - 1) >= 0 { 1 } else { 0 } } }

fn depth_if(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0 && result <= n
{ if n == 0 { 0 } else { let t = if k >= 2 { depth_if(n - 1, k - 1) } else { 0 }; t + 1 } }

fn depth_or(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0
{ if n == 0 { 0 } else { if k < 2 || depth_or(n - 1, k - 1) >= 0 { 1 } else { 0 } } }

// R.2 F25: a typed empty list `[]` (core (nil T))
fn nil_len(k: Int) -> Int
requires k >= 0 && k <= 10
ensures result == k
{ let xs: List<Int> = []; xs.len() + k }

// ---- v0.108: tuples, records, sum types, Option ----
type Span { lo: Int, hi: Int }
type Shape = Dot | Circle(r: Int) | Rect(w: Int, h: Int)

fn div_rem(a: Int, b: Int) -> (Int, Int)
requires b > 0 && a >= 0
ensures result.0 * b + result.1 == a && result.1 >= 0 && result.1 < b
{ (a / b, a % b) }

// the contract of div_rem is all that this needs
fn minutes(s: Int) -> Int
requires s >= 0 && s <= 1000000
ensures result * 60 <= s && s < result * 60 + 60
{ let (m, _) = div_rem(s, 60); m }

fn ordered(a: Int, b: Int) -> Span
ensures result.lo <= result.hi && (result == Span(a, b) || result == Span(b, a))
{ if a < b { Span(a, b) } else { Span(b, a) } }

fn first_of(xs: List<Int>) -> Option<Int>
ensures match result { Some(x) => xs.len() > 0 && x == xs[0], None => xs.len() == 0 }
{ if xs.len() == 0 { None } else { Some(xs[0]) } }

fn area_of(s: Shape) -> Int
requires match s { Dot => true, Circle(r) => r >= 0 && r <= 1000, Rect(w, h) => w >= 0 && w <= 1000 && h >= 0 && h <= 1000 }
ensures result >= 0
{ match s { Dot => 0, Circle(r) => 3 * r * r, Rect(w, h) => w * h } }

fn last_seen(xs: List<Int>) -> Option<Int>
ensures (result == None) == (xs.len() == 0)
{
    var best: Option<Int> = None
    var i = 0
    while i < xs.len() invariant i >= 0 && i <= xs.len() && (best == None) == (i == 0) { best = Some(xs[i]); i += 1 }
    best
}

// a recursion whose result is a pair, with a parameter that has the name of a field
fn count_down(lo: Int, s: Span) -> (Int, Int)
requires lo >= 0 && lo <= 100
ensures result == (0, s.lo)
{ if lo == 0 { (0, s.lo) } else { count_down(lo - 1, s) } }
