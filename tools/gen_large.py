#!/usr/bin/env python3
"""Generate examples/stdlib.axs: a stdlib written entirely with *generic* functions. The shape
algorithms (reverse, member, ...) are generic over any element type; the comparison algorithms
(max, min, clamp, sorted) are generic too, with an implicit Comparable constraint: the checker
records which type parameters are compared, and a call site that binds one to a non-Int/Str type
is rejected.

usage: python3 tools/gen_large.py > examples/stdlib.axs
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

fn sorted<T>(xs: List<T>) -> Bool {
    if xs.len() <= 1 { true } else if xs[0] > xs[1] { false } else { sorted(xs.slice(1, xs.len())) }
}
'''

MOD = ["// A stdlib written entirely with generic functions. Comparison algorithms carry an\n"
       "// implicit Comparable constraint: a call site binding the compared type parameter to a\n"
       "// non-Int/Str type is rejected.\nmodule stdlib\n", GENERIC]

MOD.append("// ---- tests\n")
MOD.append('test rev: reverse([1, 2, 3]) == [3, 2, 1]\n')
MOD.append('test rev_str: reverse(["a", "b"]) == ["b", "a"]\n')
MOD.append('test rev_nested: reverse([[1], [2]]) == [[2], [1]]\n')
MOD.append('test mem: member([1, 2, 3], 2) && !member([1, 2, 3], 4)\n')
MOD.append('test mem_str: member(["a", "b"], "b")\n')
MOD.append('test append: append([1, 2], [3]) == [1, 2, 3]\n')
MOD.append('test dedup: dedup([1, 2, 1, 3]) == [1, 2, 3]\n')
MOD.append('test take: take([1, 2, 3], 2) == [1, 2]\n')
MOD.append('test drop: drop([1, 2, 3], 2) == [3]\n')
MOD.append('test count: count([1, 2, 1], 1) == 2\n')
MOD.append('test max2: max2(3, 7) == 7\n')
MOD.append('test max2_str: max2("a", "b") == "b"\n')
MOD.append('test clamp: clamp(12, 5, 10) == 10\n')
MOD.append('test max_list: max([3, 9, 5]) == 9\n')
MOD.append('test sorted: sorted([1, 2, 3]) && !sorted([3, 1])\n')

if __name__ == "__main__":
    sys.stdout.write("\n".join(MOD))



