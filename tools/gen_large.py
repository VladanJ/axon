#!/usr/bin/env python3
"""Generate examples/stdlib.axs: a stdlib now written with *generic* functions (type parameters).
The shape algorithms (reverse, member, count, take, drop, append, remove, dedup) are each ONE
generic function; only the comparison algorithms (max, min, clamp, is-sorted) remain monomorphic,
because they need a `Comparable` constraint, which generics alone does not provide.

usage: python3 tools/gen_large.py > examples/stdlib.axs
"""
import sys

def dom(p, lo, hi):
    return f"\ndomain {p} in {lo}..{hi}"

# ---- comparison templates (monomorphic: need `>`, only Int/Str compare) ----
def max2(suf, T):
    d = dom("a", 0, 100) + dom("b", 0, 100) if T == "Int" else ""
    return (f"fn max2_{suf}(a: {T}, b: {T}) -> {T}\n"
            f"ensures result >= a && result >= b{d}\n"
            f"{{ if a > b {{ a }} else {{ b }} }}\n")

def min2(suf, T):
    d = dom("a", 0, 100) + dom("b", 0, 100) if T == "Int" else ""
    return (f"fn min2_{suf}(a: {T}, b: {T}) -> {T}\n"
            f"ensures result <= a && result <= b{d}\n"
            f"{{ if a < b {{ a }} else {{ b }} }}\n")

def clamp(suf, T):
    d = dom("x", 0, 20) + dom("lo", 0, 10) + dom("hi", 10, 20) if T == "Int" else ""
    return (f"fn clamp_{suf}(x: {T}, lo: {T}, hi: {T}) -> {T}\n"
            f"requires lo <= hi\nensures result >= lo && result <= hi{d}\n"
            f"{{ if x < lo {{ lo }} else if x > hi {{ hi }} else {{ x }} }}\n")

def list_max(suf, T):
    return (f"fn max_{suf}(xs: List<{T}>) -> {T}\n"
            f"requires xs.len() > 0\n"
            f"{{ if xs.len() == 1 {{ xs[0] }} else {{ max2_{suf}(xs[0], max_{suf}(xs.slice(1, xs.len()))) }} }}\n")

def list_min(suf, T):
    return (f"fn min_{suf}(xs: List<{T}>) -> {T}\n"
            f"requires xs.len() > 0\n"
            f"{{ if xs.len() == 1 {{ xs[0] }} else {{ min2_{suf}(xs[0], min_{suf}(xs.slice(1, xs.len()))) }} }}\n")

def is_sorted(suf, T):
    return (f"fn sorted_{suf}(xs: List<{T}>) -> Bool\n"
            f"{{ if xs.len() <= 1 {{ true }} else if xs[0] > xs[1] {{ false }} else {{ sorted_{suf}(xs.slice(1, xs.len())) }} }}\n")

# ---- generic shape templates: one function each, over any element type ----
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
'''

COMP = [("int", "Int"), ("str", "Str")]
COMP_T = [max2, min2, clamp, list_max, list_min, is_sorted]

MOD = ["// A stdlib written with generic functions. The 8 shape algorithms are one generic\n"
       "// function each (they used to be one per element type); only the comparison algorithms\n"
       "// stay monomorphic, pending a Comparable constraint (see INTROSPECTION.md friction #3).\n"
       "module stdlib\n"]

for suf, T in COMP:
    for fn in COMP_T:
        MOD.append(fn(suf, T))
MOD.append(GENERIC)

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
MOD.append('test max2: max2_int(3, 7) == 7\n')
MOD.append('test sorted: sorted_int([1, 2, 3]) && !sorted_int([3, 1])\n')

if __name__ == "__main__":
    sys.stdout.write("\n".join(MOD))


