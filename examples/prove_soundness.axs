// Prover soundness regressions (v0.51+). Every contract below is WRONG: property testing finds a
// counterexample for each, so `prove` must never report "proved" (expected: "unbounded", or "refuted"
// when the bounded/counterexample search can name a concrete input). Each one was either falsely
// "proved" before v0.51, or attacks the same soundness hole in a different shape.
//
// Hard assertion:  python3 axon.py prove examples/prove_soundness.axs   -> must report "0 proved"
// Cross-check:    python3 tools/adversarial.py                          -> must report 0 violations
module prove_soundness

// ---- order theory (ordered_prove): three-valued evaluation ----
// A condition outside the fragment used to evaluate as true under `not`, so the then-branch was
// never checked.
fn pick(a: Str, b: Str) -> Str
ensures result == a
{ if a.len() < 3 { b } else { a } }

// A precondition outside the fragment used to make every case vacuous.
fn pick_req(a: Str, b: Str) -> Str
requires a.len() > 0
ensures result == a
{ b }

// A bare lie: returns a, claims b. The order theory enumerates an assignment with a != b.
fn always_a(a: Str, b: Str) -> Str
ensures result == b
{ a }

// Returns x; the postcondition (result <= hi) is false whenever x > hi.
fn bad_clamp(x: Str, lo: Str, hi: Str) -> Str
ensures result <= hi
{ x }

// ---- induction (inductive_prove): hypothesis at the call's actual arguments ----
// The recursive call passes n + 1, so `result == n` is false; the hypothesis used to be instantiated
// at the caller's n instead of n + 1.
fn acc(xs: List<Int>, n: Int) -> Int
ensures result == n
{ if xs.len() == 0 { n } else { acc(xs.slice(1, xs.len()), n + 1) } }

// Computes the length but claims 0; the induction step must fail against the hypothesis.
fn bad_append(xs: List<Int>) -> Int
ensures result == 0
{ if xs.len() == 0 { 0 } else { 1 + bad_append(xs.slice(1, xs.len())) } }

// ---- length fragment (symbolic_prove): slice bounds, cons/push/list, variadic + ----
// slice(0, 5) has precondition 5 <= len(xs), which is not discharged (fails for short lists).
fn five(xs: List<Int>) -> Int
ensures result == 5
{ xs.slice(0, 5).len() }

// Variadic + : the true length is len + 3, not len + 1 (only two operands were counted).
fn cat3(s: Str) -> Int
ensures result == s.len() + 1
{ (s + "a" + "bc").len() }

fn cons_len(xs: List<Int>) -> Int
ensures result == 0
{ cons(5, xs).len() }

fn push_len(xs: List<Int>) -> Int
ensures result == 0
{ push(xs, 5).len() }

// The list literal has length 3, never xs.len(); the length must not be silently ignored.
fn list_len(xs: List<Int>) -> Int
ensures result == xs.len()
{ [1, 2, 3].len() }

// ---- counterexample search (all-Int signatures) ----
// x = 0 refutes it (result 1 != 0); the search must name it, not crash and not prove.
fn bad_double(x: Int) -> Int
requires x >= 0
ensures result == x * 2
{ x * 2 + 1 }

