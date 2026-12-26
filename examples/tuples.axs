// Tuples: several values as one (v0.107).
module tuples

// A function may give back several values; the caller takes them apart.
fn div_rem(a: Int, b: Int) -> (Int, Int)
    requires b != 0 && a >= -1000000 && a <= 1000000 && b >= -1000 && b <= 1000
    ensures result.0 * b + result.1 == a
{
    (a / b, a % b)
}

fn clock(seconds: Int) -> Str
    requires seconds >= 0 && seconds <= 1000000
{
    let (minutes, s) = div_rem(seconds, 60)
    let (h, m) = div_rem(minutes, 60)
    to_str(h) + ":" + two(m) + ":" + two(s)
}

fn two(n: Int) -> Str { if n >= 0 && n < 10 { "0" + to_str(n) } else { to_str(n) } }

// The right side is computed first, so this needs no helper variable.
fn fib(n: Int) -> Int
    requires n >= 0 && n <= 80
{
    var (a, b) = (0, 1)
    for i in 0..n { (a, b) = (b, a + b) }
    a
}

fn min_max(xs: List<Int>) -> Option<(Int, Int)> {
    if xs.len() == 0 { return None }
    var (lo, hi) = (xs[0], xs[0])
    for x in xs { (lo, hi) = (min(lo, x), max(hi, x)) }
    Some((lo, hi))
}

// Tuples in lists: how often each word occurs, in the order of the first occurrence.
fn tally(words: List<Str>) -> List<(Str, Int)> {
    var out: List<(Str, Int)> = []
    for w in words {
        var found = false
        for (i, (word, n)) in out.enumerate() {
            if word == w { out[i] = (word, n + 1); found = true }
        }
        if !found { out.push((w, 1)) }
    }
    out
}

fn swap<A, B>(p: (A, B)) -> (B, A) { (p.1, p.0) }

// In patterns, alone or inside others.
fn step(state: (Str, Int), key: Str) -> (Str, Int) {
    match (state, key) {
        (("idle", n), "start") => ("running", n),
        (("running", n), "tick") => ("running", n + 1),
        (("running", n), "stop") => ("idle", n),
        (other, _) => other,
    }
}

fn highest(xs: List<Int>, other: Int) -> Int {
    let Some((_, hi)) = min_max(xs) else { return other }
    hi
}

test parts: div_rem(17, 5) == (3, 2) && div_rem(-17, 5) == (-3, -2)
test clocks: [clock(0), clock(59), clock(3725)] == ["0:00:00", "0:00:59", "1:02:05"]
test fibs: range(0, 10).map(|n| fib(n)) == [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
test ends: [min_max([3, 1, 2]), min_max([])] == [Some((1, 3)), None]
test words: tally(["a", "b", "a"]) == [("a", 2), ("b", 1)]
test swapped: swap((1, "x")) == ("x", 1)
test pairs: tally(["a", "b", "a"]).map(|(w, n)| w + to_str(n)).join(" ") == "a2 b1"
test steps: ["tick", "start", "tick", "tick", "stop"].fold(("idle", 0), |s, k| step(s, k)) == ("idle", 2)
test high: [highest([4, 9, 6], 0), highest([], 7)] == [9, 7]
