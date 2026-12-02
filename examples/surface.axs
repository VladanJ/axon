// Axon surface syntax: the same verified core, written the familiar way.
module surface

type Found = At(index: Int) | Missing
type Point { x: Int, y: Int }

fn is_sorted(xs: List<Int>) -> Bool {
    forall i in 1..xs.len(): xs[i - 1] <= xs[i]
}

fn bsearch(xs: List<Int>, key: Int) -> Found
    requires is_sorted(xs)
    ensures match result { At(i) => xs[i] == key, Missing => !xs.contains(key) }
{
    var lo = 0
    var hi = xs.len()
    while lo < hi {
        let mid = lo + (hi - lo) / 2
        if xs[mid] == key { return At(mid) }
        if xs[mid] < key { lo = mid + 1 } else { hi = mid }
    }
    Missing
}

fn insertion_sort(xs: List<Int>) -> List<Int>
    ensures is_sorted(result) && result.len() == xs.len()
{
    var a = xs
    for i in 1..a.len() {
        let x = a[i]
        var j = i
        while j > 0 && a[j - 1] > x {
            a[j] = a[j - 1]
            j -= 1
        }
        a[j] = x
    }
    a
}

fn rpn(expr: Str) -> Option<Int> {
    var stack: List<Int> = []
    for tok in expr.split(" ") {
        if tok == "" {
        } else if tok == "+" || tok == "*" {
            if stack.len() < 2 { return None }
            let b = stack.last()
            stack.pop()
            let a = stack.last()
            stack.pop()
            stack.push(if tok == "+" { a + b } else { a * b })
        } else {
            match tok.parse_int() {
                Some(n) => stack.push(n),
                None => return None,
            }
        }
    }
    if stack.len() == 1 { Some(stack[0]) } else { None }
}

fn evens_squared(xs: List<Int>) -> List<Int>
requires xs.all(|x| x >= -3000000000 && x <= 3000000000)
{
    xs.filter(|x| x % 2 == 0).map(|x| x * x)
}

fn total(xs: List<Int>) -> Int
requires xs.all(|x| x >= -1000000000000000000 && x <= 1000000000000000000)
{
    xs.fold(0, |acc, x| acc + x)
}

fn manhattan(p: Point, q: Point) -> Int
requires p.x - q.x >= -4611686018427387904 && p.x - q.x <= 4611686018427387903 &&
          p.y - q.y >= -4611686018427387904 && p.y - q.y <= 4611686018427387903
{
    abs(p.x - q.x) + abs(p.y - q.y)
}

fn shout(s: Str) -> Str {
    s.trim().upper() + "!"
}

fn count_words(s: Str) -> Int {
    var n = 0
    for w in s.split(" ") {
        if w != "" { n += 1 }
    }
    n
}

fn first_index_over(xs: List<Int>, limit: Int) -> Int {
    match xs.position(|x| x > limit) {
        Some(i) => i,
        None => -1,
    }
}

test bs_found: bsearch([1, 3, 5, 7], 5) == At(2)
test bs_missing: bsearch([1, 3, 5, 7], 4) == Missing
test sort1: insertion_sort([5, 2, 9, 1, 5]) == [1, 2, 5, 5, 9]
test rpn_ok: rpn("3 4 + 2 *") == Some(14)
test rpn_bad: rpn("1 +") == None
test hof: evens_squared([1, 2, 3, 4]) == [4, 16]
test fold: total([1, 2, 3]) == 6
test rec: manhattan(Point(x: 0, y: 0), Point(x: 3, y: -4)) == 7
test str1: shout("  hi ") == "HI!"
test words: count_words(" a  bb c ") == 3
test pos: first_index_over([1, 5, 9], 4) == 1
