// ToDo P2-5 (v0.86): list updates inside loops run in place when the old list can never be seen
// again; these functions check that every aliasing pattern still sees immutable values.
// Negative controls (CHANGELOG v0.86): without the reference-count check, alias_keep and nested
// fail; without the liveness check, old_name (and inplace_core.ax) fail.

fn push_loop(n: Int) -> Int
requires n >= 0 && n <= 5000
{ var xs = [0]; var i = 0; while i < n { xs = xs.push(i); i = i + 1 }; xs.len() }

// an alias taken in the loop must keep the old value
fn alias_keep(n: Int) -> Int
requires n >= 1 && n <= 50
{
    var xs = [0]
    var snap: List<Int> = []
    var i = 0
    while i < n { snap = xs; xs = xs.push(i); i = i + 1 }
    snap.len() * 1000 + xs.len()
}

// the old list is read after the update in a later next value
fn later_read(n: Int) -> Int
requires n >= 1 && n <= 50
{
    var xs = [0]
    var lens = 0
    var i = 0
    while i < n { xs = xs.push(i); lens = lens + xs.len(); i = i + 1 }
    lens
}

// two loop variables start as the same list
fn shared_init(n: Int) -> Int
requires n >= 1 && n <= 50
{
    let base = [1, 2]
    var a = base
    var b = base
    for i in 0..n { a.push(i); b[0] = i }
    a.len() * 100 + b.len() * 10 + base.len()
}

// a list of lists: the pushed element contains the list itself
fn nested(n: Int) -> Int
requires n >= 1 && n <= 20
{
    var xs = [0]
    var acc: List<List<Int>> = []
    for i in 0..n { acc.push(xs); xs.push(i) }
    acc[0].len() * 100 + acc[n - 1].len()
}

fn sets(n: Int) -> List<Int>
requires n >= 1 && n <= 1000
{
    var xs = [0].map(|x| x)
    for k in 1..n { xs.push(0) }
    for i in 0..n { xs[i] = i * 2 }
    xs
}

fn concat_all(ys: List<Int>) -> List<Int> {
    var out: List<Int> = []
    for y in ys { out = out + [y, y] }
    out
}

fn cond_push(ys: List<Int>) -> Int
domain ys in -100..100
{
    var out: List<Int> = []
    var n = 0
    for y in ys {
        if y > 0 { let z = y * 2; out.push(z); n = n + 1 } else if y < -5 && out.len() > 0 { out[0] = y }
    }
    n * 1000 + out.len()
}

fn heap(ys: List<Int>) -> List<Int> {
    var h: List<Int> = []
    for y in ys {
        h.push(y)
        var i = h.len() - 1
        while i > 0 && h[(i - 1) / 2] > h[i] {
            let p = (i - 1) / 2
            let t = h[p]
            h[p] = h[i]
            h[i] = t
            i = p
        }
    }
    h
}

test t1: push_loop(5) == 6
test t2: alias_keep(3) == 3004
test t3: later_read(3) == 2 + 3 + 4
test t4: shared_init(3) == 520 + 2
test t5: nested(3) == 100 + 3
test t6: sets(4) == [0, 2, 4, 6]
test t7: concat_all([1, 2]) == [1, 1, 2, 2]
test t8: cond_push([3, -9, 4]) == 2002
test t8b: cond_push([-9, 3]) == 1001
test t9: heap([5, 3, 8, 1]) == [1, 3, 8, 5]

// the old value is kept under another name and read after the update in the same iteration
fn old_name(k: Int) -> Int
requires k >= 1 && k <= 50
{
    var xs = [0]
    var total = 0
    for i in 0..k { let old = xs; xs.push(i); total = total + old.len() }
    total
}

// a later next value reads the variable's old value
fn order(k: Int) -> Int
requires k >= 1 && k <= 50
{
    var xs = [0]
    var zlen = 0
    for i in 0..k { zlen = xs.len(); xs.push(i) }
    zlen
}

test t10: old_name(3) == 1 + 2 + 3
test t11: order(3) == 3

// a call result is updated in place only when nothing else refers to it
fn same(xs: List<Int>) -> List<Int> { xs }

fn keep_arg(ys: List<Int>) -> Int {
    let zs = same(ys).push(1)
    ys.len() * 10 + zs.len()
}

type Bag { items: List<Int> }

fn keep_field(b: Bag) -> Int {
    let zs = b.items.push(7)
    b.items.len() * 10 + zs.len()
}

fn build_up(n: Int) -> List<Int>
requires n >= 0 && n <= 2000
{ if n == 0 { [] } else { build_up(n - 1).push(n) } }

test t12: keep_arg([1, 2]) == 23
test t13: keep_field(Bag(items: [1])) == 12
test t14: build_up(4) == [1, 2, 3, 4]
