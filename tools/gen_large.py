#!/usr/bin/env python3
"""Historical generator of the single-file stdlib (pre-v0.65). The shape algorithms (reverse,
member, ...) are generic over any element type; the comparison algorithms (max, min, clamp,
sorted) are generic too, with an implicit Comparable constraint: the checker records which type
parameters are compared, and a call site that binds one to a non-Int/Str type is rejected.

As of v0.65 (ToDo P1-3) the stdlib lives split across examples/stdlib/{lists,strings,numbers}.axs
with the tests in examples/stdlib/main.axs; this generator is kept for reference only.
"""
import sys

GENERIC = '''
fn reverse<T>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { reverse(xs.slice(1, xs.len())).push(xs[0]) }
}

fn member<T>(xs: List<T>, x: T) -> Bool {
    if xs.len() == 0 { false } else if xs[0] == x { true } else { member(xs.slice(1, xs.len()), x) }
}

fn count<T>(xs: List<T>, x: T) -> Int
ensures result >= 0
{
    if xs.len() == 0 { 0 } else if xs[0] == x { 1 + count(xs.slice(1, xs.len()), x) } else { count(xs.slice(1, xs.len()), x) }
}

fn take<T>(xs: List<T>, k: Int) -> List<T>
requires k >= 0
{
    if k <= 0 || xs.len() == 0 { [] } else if k >= xs.len() { xs } else { xs.slice(0, k) }
}

fn drop<T>(xs: List<T>, k: Int) -> List<T>
requires k >= 0
{
    if k <= 0 { xs } else if k >= xs.len() { [] } else { xs.slice(k, xs.len()) }
}

fn append<T>(a: List<T>, b: List<T>) -> List<T>
ensures result.len() == a.len() + b.len()
{
    if a.len() == 0 { b } else { cons(a[0], append(a.slice(1, a.len()), b)) }
}

fn remove<T>(xs: List<T>, x: T) -> List<T> {
    if xs.len() == 0 { [] } else if xs[0] == x { remove(xs.slice(1, xs.len()), x) } else { cons(xs[0], remove(xs.slice(1, xs.len()), x)) }
}

fn dedup<T>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { cons(xs[0], dedup(remove(xs.slice(1, xs.len()), xs[0]))) }
}

fn max2<T>(a: T, b: T) -> T
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn min2<T>(a: T, b: T) -> T
ensures result <= a && result <= b
{ if a < b { a } else { b } }

fn clamp<T>(x: T, lo: T, hi: T) -> T
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn max<T>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { max2(xs[0], max(xs.slice(1, xs.len()))) } }

fn min<T>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { min2(xs[0], min(xs.slice(1, xs.len()))) } }

fn is_sorted<T>(xs: List<T>) -> Bool {
    if xs.len() <= 1 { true } else if xs[0] > xs[1] { false } else { is_sorted(xs.slice(1, xs.len())) }
}

fn last<T>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { last(xs.slice(1, xs.len())) } }

fn init<T>(xs: List<T>) -> List<T>
requires xs.len() > 0
{ if xs.len() == 1 { [] } else { cons(xs[0], init(xs.slice(1, xs.len()))) } }

fn flatten<T>(xss: List<List<T>>) -> List<T> {
    if xss.len() == 0 { [] } else { cat(xss[0], flatten(xss.slice(1, xss.len()))) }
}

fn replicate<T>(x: T, n: Int) -> List<T>
requires n >= 0
{ if n <= 0 { [] } else { cons(x, replicate(x, n - 1)) } }

fn intersperse<T>(xs: List<T>, sep: T) -> List<T> {
    if xs.len() == 0 { [] } else if xs.len() == 1 { xs } else { cons(xs[0], cons(sep, intersperse(xs.slice(1, xs.len()), sep))) }
}

fn insert<T>(x: T, xs: List<T>) -> List<T> {
    if xs.len() == 0 { [x] } else if x <= xs[0] { cons(x, xs) } else { cons(xs[0], insert(x, xs.slice(1, xs.len()))) }
}

fn sort<T>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { insert(xs[0], sort(xs.slice(1, xs.len()))) }
}

fn merge<T>(a: List<T>, b: List<T>) -> List<T> {
    if a.len() == 0 { b } else if b.len() == 0 { a } else if a[0] <= b[0] { cons(a[0], merge(a.slice(1, a.len()), b)) } else { cons(b[0], merge(a, b.slice(1, b.len()))) }
}
'''

STRING = '''
fn starts_with(s: Str, pre: Str) -> Bool { s.len() >= pre.len() && s.slice(0, pre.len()) == pre }
fn ends_with(s: Str, suf: Str) -> Bool { s.len() >= suf.len() && s.slice(s.len() - suf.len(), s.len()) == suf }

fn contains(s: Str, sub: Str) -> Bool {
    if sub.len() > s.len() { false }
    else if s.slice(0, sub.len()) == sub { true }
    else if s.len() == 0 { false }
    else { contains(s.slice(1, s.len()), sub) }
}

fn count_sub(s: Str, sub: Str) -> Int
requires sub.len() > 0
ensures result >= 0
{
    if sub.len() > s.len() { 0 }
    else if s.slice(0, sub.len()) == sub { 1 + count_sub(s.slice(sub.len(), s.len()), sub) }
    else if s.len() == 0 { 0 }
    else { count_sub(s.slice(1, s.len()), sub) }
}

fn replace(s: Str, old: Str, new: Str) -> Str {
    if old.len() == 0 || s.len() < old.len() { s }
    else if s.slice(0, old.len()) == old { new + replace(s.slice(old.len(), s.len()), old, new) }
    else { s[0] + replace(s.slice(1, s.len()), old, new) }
}

fn split_on(s: Str, sep: Str) -> List<Str> { split_acc(s, sep, [], "") }

fn split_acc(s: Str, sep: Str, acc: List<Str>, cur: Str) -> List<Str> {
    if sep.len() == 0 { [s] }
    else if s.len() == 0 { push(acc, cur) }
    else if s.len() >= sep.len() && s.slice(0, sep.len()) == sep { split_acc(s.slice(sep.len(), s.len()), sep, push(acc, cur), "") }
    else { split_acc(s.slice(1, s.len()), sep, acc, cur + s[0]) }
}

fn join(xs: List<Str>, sep: Str) -> Str {
    if xs.len() == 0 { "" } else if xs.len() == 1 { xs[0] } else { xs[0] + sep + join(xs.slice(1, xs.len()), sep) }
}

fn reverse_str(s: Str) -> Str { if s.len() == 0 { "" } else { reverse_str(s.slice(1, s.len())) + s[0] } }
fn is_palindrome(s: Str) -> Bool { s == reverse_str(s) }
'''

NUMERIC = '''
fn gcd(a: Int, b: Int) -> Int
requires a >= 0 && b >= 0
ensures result >= 0
{ if b == 0 { a } else { gcd(b, a % b) } }

fn lcm(a: Int, b: Int) -> Int
requires a > 0 && b > 0
ensures result > 0
{ a * b / gcd(a, b) }

fn factorial(n: Int) -> Int
requires n >= 0
ensures result >= 1
{ if n <= 1 { 1 } else { n * factorial(n - 1) } }

fn is_prime(n: Int) -> Bool
{ if n < 2 { false } else { no_div(n, n - 1) } }
fn no_div(n: Int, d: Int) -> Bool { if d <= 1 { true } else if n % d == 0 { false } else { no_div(n, d - 1) } }

fn primes_up_to(n: Int) -> List<Int>
requires n >= 0
{ if n <= 1 { [] } else if is_prime(n) { cons(n, primes_up_to(n - 1)) } else { primes_up_to(n - 1) } }

fn sum_range(lo: Int, hi: Int) -> Int
requires lo <= hi
{ if lo == hi { lo } else { lo + sum_range(lo + 1, hi) } }

fn collatz_steps(n: Int) -> Int
requires n > 0
{ if n == 1 { 0 } else if n % 2 == 0 { 1 + collatz_steps(n / 2) } else { 1 + collatz_steps(3 * n + 1) } }
'''

MOD = ["// A stdlib written with generic functions, plus string and numeric libraries. This is the\n"
       "// larger rewrite that v0.31's findings said was blocked by no-generics/no-cons — now unblocked.\nmodule stdlib\n",
       GENERIC, STRING, NUMERIC]

MOD.append("// ---- tests\n")
MOD.append('test rev: reverse([1, 2, 3]) == [3, 2, 1]\n')
MOD.append('test rev_str: reverse(["a", "b"]) == ["b", "a"]\n')
MOD.append('test rev_nested: reverse([[1], [2]]) == [[2], [1]]\n')
MOD.append('test append: append([1, 2], [3]) == [1, 2, 3]\n')
MOD.append('test dedup: dedup([1, 2, 1, 3]) == [1, 2, 3]\n')
MOD.append('test take_drop: take([1, 2, 3], 2) == [1, 2] && drop([1, 2, 3], 2) == [3]\n')
MOD.append('test last_init: last([1, 2, 3]) == 3 && init([1, 2, 3]) == [1, 2]\n')
MOD.append('test flatten: flatten([[1, 2], [3], []]) == [1, 2, 3]\n')
MOD.append('test replicate: replicate(7, 3) == [7, 7, 7]\n')
MOD.append('test intersperse: intersperse([1, 2, 3], 0) == [1, 0, 2, 0, 3]\n')
MOD.append('test sort: sort([3, 1, 2]) == [1, 2, 3]\n')
MOD.append('test merge: merge([1, 3], [2, 4]) == [1, 2, 3, 4]\n')
MOD.append('test max2: max2(3, 7) == 7 && max2("a", "b") == "b"\n')
MOD.append('test sorted: is_sorted([1, 2, 3]) && !is_sorted([3, 1])\n')
MOD.append('test contains: contains("hello", "ell") && !contains("hello", "xyz")\n')
MOD.append('test count_sub: count_sub("banana", "an") == 2\n')
MOD.append('test replace: replace("a-b-c", "-", "+") == "a+b+c"\n')
MOD.append('test split_join: split_on("a,b,c", ",") == ["a", "b", "c"]\n')
MOD.append('test palindrome: is_palindrome("radar") && !is_palindrome("hello")\n')
MOD.append('test gcd: gcd(12, 18) == 6\n')
MOD.append('test lcm: lcm(4, 6) == 12\n')
MOD.append('test factorial: factorial(5) == 120\n')
MOD.append('test primes: primes_up_to(10) == [7, 5, 3, 2]\n')
MOD.append('test collatz: collatz_steps(6) == 8\n')

if __name__ == "__main__":
    sys.stdout.write("\n".join(MOD))



