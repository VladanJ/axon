// ToDo P2-5 (v0.81): self calls in tail position run in constant stack, in the interpreter (a
// trampoline in Interp.call) and in compiled Rust (a loop over `mut` parameters). Until v0.80 the
// interpreter stopped at 3000 frames (E_DEPTH) and a debug Rust build overflowed its stack.
// Contracts still hold per call: requires is checked on every iteration, and each frame's
// ensures is checked on the way out, innermost first.
module tail_calls

fn count_down(n: Int, acc: Int) -> Int
requires n >= 0 && n <= 200000 && acc >= 0 && acc <= 200000
ensures result >= acc
{ if n == 0 { acc } else { count_down(n - 1, acc + 1) } }

fn sum_to(n: Int, acc: Int) -> Int
requires n >= 0 && n <= 200000 && acc >= 0 && acc <= 100000000000
{ if n == 0 { acc } else { sum_to(n - 1, acc + n) } }

// named arguments in the tail call
fn named_tail(n: Int, acc: Int) -> Int
requires n >= 0 && n <= 200000 && acc >= 0 && acc <= 200000
{ if n > 0 { named_tail(acc: acc + 1, n: n - 1) } else { acc } }

// the tail call sits behind a let and in one arm of a match
fn digits_rev(xs: List<Int>, acc: Int) -> Int
requires acc >= 0 && acc <= 1000000000000 && xs.len() <= 10
{
    match xs.position(|x| x < 0 || x > 9) {
        Some(i) => -1,
        None => {
            let rest = if xs.len() == 0 { xs } else { xs.slice(1, xs.len()) }
            if xs.len() == 0 { acc } else { digits_rev(rest, acc * 10 + xs[0]) }
        }
    }
}

// a non-tail call (1 + f(...)) still recurses and is still limited by the call depth
fn length_rec(xs: List<Int>) -> Int
requires xs.len() <= 1000
{ if xs.len() == 0 { 0 } else { 1 + length_rec(xs.slice(1, xs.len())) } }

test deep_count: count_down(100000, 0) == 100000
test deep_sum: sum_to(100000, 0) == 5000050000
test deep_named: named_tail(100000, 7) == 100007
test digits: digits_rev([1, 2, 3], 0) == 123
test digits_bad: digits_rev([1, 12], 0) == -1
test length: length_rec([1, 2, 3]) == 3
test requires_each_iteration fails E_REQUIRES: count_down(5, 199998)
