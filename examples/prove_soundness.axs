// Prover soundness regressions (v0.51). Every contract below is WRONG, and `test` finds a
// counterexample for each, so `prove` must never report "proved" (expected: unbounded, or refuted
// with a concrete input). Each one was falsely "proved" before v0.51.
module prove_soundness

// order theory: a condition outside the fragment used to evaluate as true under `not`, so the
// then-branch was never checked
fn pick(a: Str, b: Str) -> Str
ensures result == a
{ if a.len() < 3 { b } else { a } }

// order theory: a precondition outside the fragment used to make every case vacuous
fn pick_req(a: Str, b: Str) -> Str
requires a.len() > 0
ensures result == a
{ b }

// induction: the hypothesis used to ignore the recursive call's other arguments (n + 1)
fn acc(xs: List<Int>, n: Int) -> Int
ensures result == n
{ if xs.len() == 0 { n } else { acc(xs.slice(1, xs.len()), n + 1) } }

// length fragment: slice bounds used to be ignored (fails whenever len(xs) < 5)
fn five(xs: List<Int>) -> Int
ensures result == 5
{ xs.slice(0, 5).len() }

// length fragment: with a Str parameter the counterexample search used to crash (E_INTERNAL);
// and in core, the variadic `(len (+ s "a" "bc"))` used to count only two operands, so this was
// "proved" (the true length is len + 3)
fn cat3(s: Str) -> Int
ensures result == s.len() + 1
{ (s + "a" + "bc").len() }
