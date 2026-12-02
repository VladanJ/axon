// v0.9: break, continue, return from nested loops, sibling-scope names, core-reserved words as names.
fn first_dup(xs: List<Int>) -> Int {
    for i in 0..xs.len() {
        for j in 0..i {
            if xs[i] == xs[j] { return xs[i] }
        }
    }
    -1
}
fn sum_until_neg(xs: List<Int>) -> Int
requires xs.all(|x| x >= -1000000000000000000 && x <= 1000000000000000000)
{
    var total = 0
    for x in xs {
        if x < 0 { break }
        if x % 2 == 1 { continue }
        total += x
    }
    total
}
fn names(xs: List<Int>) -> Int
requires xs.all(|x| x <= 9223372036854775791)
{
    let rem = 3
    var take = 0
    var max = 0
    for len in xs {
        take += len % rem
        max = if len > max { len } else { max }
    }
    take + max
}
fn siblings(o: Option<Int>, p: Option<Int>) -> Int
requires (match o { Some(i) => i >= -2305843009213693900 && i <= 2305843009213693900, None => true }) &&
          (match p { Some(i) => i >= -2305843009213693900 && i <= 2305843009213693900, None => true })
{
    var acc = 0
    match o {
        Some(i) => acc += i,
        None => acc += 100,
    }
    match p {
        Some(i) => { if i < 0 { return -1 } acc += i }
        None => {}
    }
    var i = acc * 2
    for j in 0..2 { i += j }
    for j in 0..3 { i += j }
    i
}
fn find_pair(xs: List<Int>, target: Int) -> List<Int>
requires xs.all(|x| x >= -4611686018427387904 && x <= 4611686018427387903)
{
    var i = 0
    while i < xs.len() {
        var j = i + 1
        while j < xs.len() {
            if xs[i] + xs[j] == target { return [i, j] }
            j += 1
        }
        i += 1
    }
    []
}
test d1: first_dup([3, 1, 4, 1, 5]) == 1
test d2: first_dup([1, 2]) == -1
test s1: sum_until_neg([2, 3, 4, -1, 10]) == 6
test n1: names([4, 5]) == 3 + 5
test sb1: siblings(Some(2), Some(3)) == 10 + 1 + 3
test sb2: siblings(None, Some(-5)) == -1
test fp: find_pair([1, 4, 6, 9], 10) == [0, 3] && find_pair([2, 4, 6], 10) == [1, 2]
test fp2: find_pair([1, 2], 10) == []
