module every_value

// Every value that a program computes is checked and computed, also one that nothing reads (v0.105).
fn with_last(xs: List<Int>, n: Int) -> List<Int> { if xs.contains(n) { xs } else { xs.push(n) } }

fn same_side(a: Int, b: Int, c: Int) -> Bool { (a < c) == (b < c) }

fn join_all(names: List<Str>, none: Bool) -> Str
{
    let used: List<Str> = if none { [] } else { names };
    var out = "";
    for name in used { out = out + name; }
    out
}

fn small(n: Int) -> Bool
    requires n < 3
{ true }

// `ok` is never read, but its contract holds or the call is an error.
fn count_small(xs: List<Int>) -> Int
{
    var n = 0;
    for x in xs {
        if x < 3 { let ok = small(x); n += 1; }
    }
    n
}

fn first_positive(xs: List<Int>) -> Int effects fail
{
    for x in xs { if x > 0 { return x; } }
    fail("none")
}

test value: with_last(with_last([], 4), 4) == [4]
test comparison: same_side(1, 2, 3) && !same_side(1, 5, 3)
test declared: join_all(["a", "b"], false) + join_all(["c"], true) == "ab"
test counted: count_small([1, 2, 3]) == 2
test unread fails E_REQUIRES { let x = [1, 2][2]; true }
test unread_in_branch fails E_REQUIRES { var n = 0; if n == 0 { let ok = small(5); n += 1; } n == 1 }
test overwritten fails E_OVERFLOW { var n = 9223372036854775807; n = n + 1; n = 0; n == 0 }
test mistake_first fails E_REQUIRES { var xs = [1]; if xs.len() == 1 { xs[1] = 2; let y = first_positive([]); } xs[0] == 1 }
test failure_first fails fail { var s = 0; for i in first_positive([0])..(1 / s) { s += i; } s == 0 }
