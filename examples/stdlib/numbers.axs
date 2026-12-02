// The number-theory library from stdlib.axs (v0.65 split, ToDo P1-3).
module numbers

import lists


pub fn sum_list(xs: List<Int>) -> Int
requires xs.len() <= 8 && xs.all(|x| x >= -1000000 && x <= 1000000)
{
    if xs.len() == 0 { 0 } else { lists.max2(xs[0], 0) + sum_list(xs.slice(1, xs.len())) }
}


pub fn gcd(a: Int, b: Int) -> Int
requires a >= 0 && b >= 0
ensures result >= 0
{ if b == 0 { a } else { gcd(b, a % b) } }

pub fn lcm(a: Int, b: Int) -> Int
requires a > 0 && b > 0 && a <= 3000000000 && b <= 3000000000
ensures result > 0
{ a * b / gcd(a, b) }

pub fn factorial(n: Int) -> Int
requires n >= 0 && n <= 20
ensures result >= 1
{ if n <= 1 { 1 } else { n * factorial(n - 1) } }

pub fn is_prime(n: Int) -> Bool
{ if n < 2 { false } else { no_div(n, n - 1) } }

pub fn no_div(n: Int, d: Int) -> Bool { if d <= 1 { true } else if n % d == 0 { false } else { no_div(n, d - 1) } }

pub fn primes_up_to(n: Int) -> List<Int>
requires n >= 0
{ if n <= 1 { [] } else if is_prime(n) { cons(n, primes_up_to(n - 1)) } else { primes_up_to(n - 1) } }

pub fn sum_range(lo: Int, hi: Int) -> Int
requires lo <= hi && hi - lo <= 3000 && lo >= -3000000000000000 && hi <= 3000000000000000
{ if lo == hi { lo } else { lo + sum_range(lo + 1, hi) } }

pub fn collatz_steps(n: Int) -> Int
requires n > 0 && n <= 3000000000000000000
{ if n == 1 { 0 } else if n % 2 == 0 { 1 + collatz_steps(n / 2) } else { 1 + collatz_steps(3 * n + 1) } }
