// ToDo P1-4 part 3 (v0.80): explicit constraints on type parameters — the must-check suite.
//   fn f<T: Ord>(...)          T is ordered (< <= > >=): Int, Float, U64 or Str; Rust: PartialOrd
//   fn f<T: Eq + Show>(...)    == and show (every type a parameter can stand for has them)
// A type parameter with declared constraints gets exactly those; one without keeps the inferred
// Ord constraint with the warning W_IMPLICIT_CONSTRAINT (a migration aid). A declared Ord is
// enforced at every call site, even when the body does not compare.
module constraints

fn max2<T: Ord>(a: T, b: T) -> T
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn largest<T: Ord>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { max2(xs[0], largest(xs.slice(1, xs.len()))) } }

fn insert<T: Ord>(x: T, xs: List<T>) -> List<T> {
    if xs.len() == 0 { [x] } else if x <= xs[0] { cons(x, xs) } else { cons(xs[0], insert(x, xs.slice(1, xs.len()))) }
}

fn sort<T: Ord>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { insert(xs[0], sort(xs.slice(1, xs.len()))) }
}

// Eq and Show document what the function needs from T
fn describe<T: Eq + Show>(a: T, b: T) -> Str { if a == b { "same " + show(a) } else { "different" } }

// a declared Ord the body does not need: it restricts callers (and is part of the hash)
fn ordered_only<T: Ord>(x: T) -> T { x }

// an ordered caller passes its own T on to an ordered callee
fn clamp<T: Ord>(x: T, lo: T, hi: T) -> T
requires lo <= hi
{ max2(lo, if x < hi { x } else { hi }) }

// a function value whose type mentions the constrained parameter
fn best_by<T: Ord>(xs: List<T>, better: Fn(T, T) -> Bool) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { let r = best_by(xs.slice(1, xs.len()), better); if better(xs[0], r) { xs[0] } else { r } } }

fn sorted_ints(xs: List<Int>) -> List<Int> { sort(xs) }

fn top_float(a: Float, b: Float) -> Float
requires a == a && b == b
{ max2(a, b) }

test max_int: max2(3, 9) == 9
test max_str: largest(["b", "c", "a"]) == "c"
test max_u64: max2(7u64, 2u64) == 7u64
test sort_ints: sorted_ints([3, 1, 2]) == [1, 2, 3]
test sort_strs: sort(["pear", "apple", "fig"]) == ["apple", "fig", "pear"]
test describe_same: describe(1, 1) == "same 1"
test describe_diff: describe("a", "b") == "different"
test ordered_only_int: ordered_only(5) == 5
test clamp_hi: clamp(15, 0, 10) == 10
test clamp_lo: clamp(-5, 0, 10) == 0
test best_by_min: best_by([4, 2, 8], |a, b| a < b) == 2
test top_float_1: top_float(1.5, 0.5) == 1.5
