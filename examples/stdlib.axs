// A stdlib written with generic functions. The 8 shape algorithms are one generic
// function each (they used to be one per element type); only the comparison algorithms
// stay monomorphic, pending a Comparable constraint (see INTROSPECTION.md friction #3).
module stdlib

fn max2_int(a: Int, b: Int) -> Int
ensures result >= a && result >= b
domain a in 0..100
domain b in 0..100
{ if a > b { a } else { b } }

fn min2_int(a: Int, b: Int) -> Int
ensures result <= a && result <= b
domain a in 0..100
domain b in 0..100
{ if a < b { a } else { b } }

fn clamp_int(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi
ensures result >= lo && result <= hi
domain x in 0..20
domain lo in 0..10
domain hi in 10..20
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn max_int(xs: List<Int>) -> Int
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { max2_int(xs[0], max_int(xs.slice(1, xs.len()))) } }

fn min_int(xs: List<Int>) -> Int
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { min2_int(xs[0], min_int(xs.slice(1, xs.len()))) } }

fn sorted_int(xs: List<Int>) -> Bool
{ if xs.len() <= 1 { true } else if xs[0] > xs[1] { false } else { sorted_int(xs.slice(1, xs.len())) } }

fn max2_str(a: Str, b: Str) -> Str
ensures result >= a && result >= b
{ if a > b { a } else { b } }

fn min2_str(a: Str, b: Str) -> Str
ensures result <= a && result <= b
{ if a < b { a } else { b } }

fn clamp_str(x: Str, lo: Str, hi: Str) -> Str
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn max_str(xs: List<Str>) -> Str
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { max2_str(xs[0], max_str(xs.slice(1, xs.len()))) } }

fn min_str(xs: List<Str>) -> Str
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { min2_str(xs[0], min_str(xs.slice(1, xs.len()))) } }

fn sorted_str(xs: List<Str>) -> Bool
{ if xs.len() <= 1 { true } else if xs[0] > xs[1] { false } else { sorted_str(xs.slice(1, xs.len())) } }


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

// ---- tests

test rev: reverse([1, 2, 3]) == [3, 2, 1]

test rev_str: reverse(["a", "b"]) == ["b", "a"]

test rev_nested: reverse([[1], [2]]) == [[2], [1]]

test mem: member([1, 2, 3], 2) && !member([1, 2, 3], 4)

test mem_str: member(["a", "b"], "b")

test append: append([1, 2], [3]) == [1, 2, 3]

test dedup: dedup([1, 2, 1, 3]) == [1, 2, 3]

test take: take([1, 2, 3], 2) == [1, 2]

test drop: drop([1, 2, 3], 2) == [3]

test count: count([1, 2, 1], 1) == 2

test max2: max2_int(3, 7) == 7

test sorted: sorted_int([1, 2, 3]) && !sorted_int([3, 1])
