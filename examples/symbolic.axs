// A symbolic-proof demo: these functions have *no* (domain ...), so bounded-exhaustive `prove`
// would report "unbounded". The linear-arithmetic symbolic prover proves them for *all* integers.
module symbolic

fn clamp(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn abs(n: Int) -> Int
requires n > -9223372036854775808
ensures result >= 0
{ if n < 0 { -n } else { n } }

fn sign(n: Int) -> Int
ensures result >= -1 && result <= 1
{ if n < 0 { -1 } else if n > 0 { 1 } else { 0 } }

fn max2(a: Int, b: Int) -> Int
ensures result >= a && result >= b
{ if a > b { a } else { b } }

// Length abstraction (v0.36): a List<Int> parameter is represented by its *length*, so length
// properties of list functions are proved symbolically for all inputs.
fn double_len(xs: List<Int>) -> Int
ensures result == 2 * xs.len()
{ cat(xs, xs).len() }

fn append_len(a: List<Int>, b: List<Int>) -> Int
ensures result == a.len() + b.len()
{ cat(a, b).len() }

fn cons_len(xs: List<Int>) -> Int
ensures result == xs.len() + 1
{ cons(7, xs).len() }

// Structural induction (v0.37): recursive length properties are proved by base case + induction
// hypothesis on the tail call.
fn append_len_rec(a: List<Int>, b: List<Int>) -> Int
ensures result == a.len() + b.len()
{ if a.len() == 0 { b.len() } else { 1 + append_len_rec(a.slice(1, a.len()), b) } }

// String length abstraction (v0.38): a Str parameter is represented by its length.
fn concat_len(s: Str, t: Str) -> Int
ensures result == s.len() + t.len()
{ (s + t).len() }

// Order theory (v0.40): comparison contracts over Str are proved by enumerating every total
// preorder of the terms (the theory of equality + linear order).
fn max2_str(a: Str, b: Str) -> Str
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn clamp_str(x: Str, lo: Str, hi: Str) -> Str
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }
