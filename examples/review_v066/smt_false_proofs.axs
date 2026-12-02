// Review of v0.59-v0.66 (ToDo R1): false "proved" results of the SMT backend (axon_smt.py, v0.66).
// Every contract in this file is WRONG: `python3 axon.py test` finds a counterexample for each one,
// except max_char, whose counterexample needs a code point above 0x2FFFF that the property tester
// never generates: `python3 axon.py run FILE max_char '"𰀀"'` (U+30000) fails with E_ENSURES.
// Required after R1: `python3 axon.py prove` reports 0 proved here (refuted with a replayed
// counterexample, or unknown), then move every case into examples/prove_soundness.axs.
//
// Status on v0.66 (z3 4.8.12, with z3.Abs patched in -- see ToDo R3):
//   PROVED (wrong): rec_arg, with_div, let_before_loop, list_zero, cond_loops, nan_list2.
//   Correctly refuted (controls): cond_before_loop, nan_list.
// max_char: unknown on z3 4.8.12 -- re-check on a current z3 (see ToDo R1, item g).
module smt_false_proofs

// H1: arguments of the recursive call other than the decreasing one are never evaluated
fn rec_arg(xs: List<Int>, k: Int) -> Int
ensures result >= 0
{ if xs.len() == 0 { 0 } else { rec_arg(xs.slice(1, xs.len()), k / 0) } }

// H2: obligations in loop `with` bindings (a `let` inside a while body) are never checked
fn with_div(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    var i = 0
    while i < n
    invariant 0 <= i && i <= n
    decreases n - i
    {
        let d = n / (i - i)
        i = if d > 0 { i + 1 } else { i + 1 }
    }
    i
}

// H3: obligations in a `let` before a loop are never checked
fn let_before_loop(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    let k = 100 / n
    var i = 0
    while i < n
    invariant 0 <= i && i <= n
    decreases n - i
    {
        i = if k > 0 { i + 1 } else { i + 1 }
    }
    i
}

// H4: obligations in a path condition of a branch that ends in a loop are dropped
fn cond_before_loop(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    if 100 / n > -1 {
        var i = 0
        while i < n
        invariant 0 <= i && i <= n
        decreases n - i
        { i += 1 }
        i
    } else { n }
}

// H5: list equality is structural in Z3; Python compares elements with == (0.0 == -0.0)
fn list_zero(x: Float) -> Bool
requires x == 0.0
ensures !result
{ [x] == [neg(x)] }

// H6: Z3 strings only hold code points up to 0x2FFFF; Python goes to 0x10FFFF
fn max_char(s: Str) -> Bool
requires s.len() == 1
ensures result
{ s <= "𯿿" }

// H7: list-of-Float equality on a NaN computed from a non-NaN input (inf - inf)
fn nan_list(x: Float) -> Bool
ensures result
{ [x - x] == [x - x] }

// H4b: both branches end in a loop, so nothing re-checks the condition's `100 / n`
fn cond_loops(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    if 100 / n > -1 {
        var i = 0
        while i < n
        invariant 0 <= i && i <= n
        decreases n - i
        { i += 1 }
        i
    } else {
        var j = 0
        while j < n
        invariant 0 <= j && j <= n
        decreases n - j
        { j += 1 }
        j
    }
}

// H7b: non-NaN input, but inf - inf is NaN; Python compares two distinct NaN objects -> False
fn nan_list2(x: Float) -> Bool
requires x == x
ensures result
{ [x - x] == [x - x] }
