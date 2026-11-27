module fail

type DivError = ByZero

fn checked_div(a: Int, b: Int) -> Int
    effects fail DivError
    requires b >= 0
    ensures result == div(a, b)
{
    if b == 0 { fail(ByZero) } else { div(a, b) }
}

fn half(n: Int) -> Int
    effects fail DivError
{
    checked_div(a: n, b: 2)
}

test div_ok: checked_div(6, 2) == 3
test div_neg: checked_div(-7, 2) == -4
test half_ok: half(10) == 5
test half_neg: half(-9) == -5
