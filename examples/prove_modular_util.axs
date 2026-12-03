// The helper module for the modular-call proofs (ToDo R5, v0.70): prove_modular.axs imports it,
// so `inc_twice`, `twice_double`, ... prove through a *cross-module* callee contract.
module prove_modular_util


pub fn inc(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == x + 1
{ x + 1 }

pub fn double(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == 2 * x
{ x * 2 }

pub fn nonneg(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result >= 0
{ abs(x) }
