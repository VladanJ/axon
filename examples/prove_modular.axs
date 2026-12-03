// Modular calls in the SMT backend (ToDo R5, v0.70): every function here calls another function
// and is proved **through the callee's contract** (the callee is proved first, then its
// requires/ensures are used at the call site). `python3 axon.py prove examples/prove_modular.axs`
// must report every caller proved; the helper module prove_modular_util.axs provides the
// cross-module cases.
module prove_modular

import prove_modular_util


fn add(x: Int, y: Int) -> Int
requires x >= -100 && x <= 100 && y >= -100 && y <= 100
ensures result == x + y
{ x + y }

fn sum2(x: Int, y: Int) -> Int
requires x >= -100 && x <= 100 && y >= -100 && y <= 100
ensures result == x + y
{ add(x, y) }

fn sum3(x: Int, y: Int, z: Int) -> Int
requires x >= -50 && x <= 50 && y >= -50 && y <= 50 && z >= -50 && z <= 50
ensures result == x + y + z
{ add(add(x, y), z) }

fn max2(x: Int, y: Int) -> Int
requires x >= -1000 && x <= 1000 && y >= -1000 && y <= 1000
ensures (result == x || result == y) && result >= x && result >= y
{ if x > y { x } else { y } }

fn min2(x: Int, y: Int) -> Int
requires x >= -1000 && x <= 1000 && y >= -1000 && y <= 1000
ensures (result == x || result == y) && result <= x && result <= y
{ if x < y { x } else { y } }

fn clamp(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi && lo >= -1000 && hi <= 1000 && x >= -1000 && x <= 1000
ensures result >= lo && result <= hi
{ min2(max2(x, lo), hi) }

fn double_add(x: Int, y: Int) -> Int
requires x >= -100 && x <= 100 && y >= -100 && y <= 100
ensures result == 2 * (x + y)
{ add(x, y) + add(x, y) }

fn bounded_len(xs: List<Int>) -> Int
requires xs.len() <= 1000
ensures result == xs.len()
{ xs.len() }

fn len_sum(xs: List<Int>, ys: List<Int>) -> Int
requires xs.len() <= 500 && ys.len() <= 500
ensures result == xs.len() + ys.len()
{ bounded_len(xs) + bounded_len(ys) }

fn str_join2(a: Str, b: Str) -> Str
ensures result == a + b
{ a + b }

fn joined(a: Str, b: Str) -> Str
ensures result == a + b
{ str_join2(a, b) }

fn is_not_succ(x: Int) -> Bool
requires x >= -1000 && x <= 1000
ensures result
{ x != prove_modular_util.inc(x) }

fn inc_twice(x: Int) -> Int
requires x >= -1000 && x <= 999
ensures result == x + 2
{ prove_modular_util.inc(prove_modular_util.inc(x)) }

fn twice_double(x: Int) -> Int
requires x >= -500 && x <= 500
ensures result == 4 * x
{ prove_modular_util.double(prove_modular_util.double(x)) }

fn abs_is_nonneg(x: Int) -> Bool
requires x >= -1000 && x <= 1000
ensures result
{ prove_modular_util.nonneg(x) >= 0 }
