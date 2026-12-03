module date_add

fn is_leap(y: Int) -> Bool
{
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn days_in_month(y: Int, m: Int) -> Int
requires m >= 1 && m <= 12
ensures result >= 28 && result <= 31
{
    if m == 2 {
        if is_leap(y) { 29 } else { 28 }
    } else if m == 4 || m == 6 || m == 9 || m == 11 {
        30
    } else {
        31
    }
}

// Value of the digits s[a..b], or -1 if any is not an ASCII digit.
fn digits_value(s: Str, a: Int, b: Int) -> Int
requires a >= 0 && a <= b && b <= s.len() && b - a <= 9
ensures result >= -1
{
    var v = 0
    for i in a..b {
        let c = s[i]
        if !is_digit(c) {
            return -1
        }
        v = v * 10 + (c.code() - "0".code())
    }
    v
}

fn days_from_civil(y0: Int, m: Int, d: Int) -> Int
requires y0 >= 0 && y0 <= 10000 && m >= 1 && m <= 12 && d >= 1 && d <= 31
{
    let y = if m <= 2 { y0 - 1 } else { y0 }
    let era = div(y, 400)
    let yoe = y - era * 400
    let mm = if m > 2 { m - 3 } else { m + 9 }
    let doy = (153 * mm + 2) / 5 + d - 1
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
    era * 146097 + doe - 719468
}

// Returns [y, m, d].
fn civil_from_days(z0: Int) -> List<Int>
requires z0 >= -10000000 && z0 <= 10000000
ensures result.len() == 3
{
    let z = z0 + 719468
    let era = div(z, 146097)
    let doe = z - era * 146097
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
    let y = yoe + era * 400
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
    let mp = (5 * doy + 2) / 153
    let d = doy - (153 * mp + 2) / 5 + 1
    let m = if mp < 10 { mp + 3 } else { mp - 9 }
    [if m <= 2 { y + 1 } else { y }, m, d]
}

fn pad(n: Int, width: Int) -> Str
requires n >= 0 && width >= 0 && width <= 10
{
    var s = to_str(n)
    while s.len() < width decreases width - s.len() {
        s = "0" + s
    }
    s
}

fn date_add(date: Str, days: Int) -> Str
ensures result == "" || result.len() == 10
{
    if days < -10000000 || days > 10000000 {
        return ""
    }
    if date.len() != 10 || date[4] != "-" || date[7] != "-" {
        return ""
    }
    let y = digits_value(date, 0, 4)
    let m = digits_value(date, 5, 7)
    let d = digits_value(date, 8, 10)
    if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 {
        return ""
    }
    if d > days_in_month(y, m) {
        return ""
    }
    let z = days_from_civil(y, m, d) + days
    if z < days_from_civil(1, 1, 1) || z > days_from_civil(9999, 12, 31) {
        return ""
    }
    let r = civil_from_days(z)
    pad(r[0], 4) + "-" + pad(r[1], 2) + "-" + pad(r[2], 2)
}

test ex1: date_add("2024-02-28", 1) == "2024-02-29"
test ex2: date_add("2023-02-28", 1) == "2023-03-01"
test ex3: date_add("2000-01-01", -1) == "1999-12-31"
test ex4: date_add("1900-02-29", 0) == ""
test ex5: date_add("0001-01-01", -1) == ""
test ex6: date_add("9999-12-31", 0) == "9999-12-31"
test ex7: date_add("9999-12-31", 1) == ""
test ex8: date_add("0001-01-01", 0) == "0001-01-01"
test ex9: date_add("2000-02-29", 365) == "2001-02-28"
test ex10: date_add("1970-01-01", 19723) == "2024-01-01"
test ex11: date_add("2024-1-01", 0) == ""
test ex12: date_add("2024-13-01", 0) == ""
test ex13: date_add("0000-01-01", 0) == ""
test ex14: date_add("0001-01-01", 3652058) == "9999-12-31"
test ex15: date_add("2024+01-01", 0) == ""
test big: date_add("2024-01-01", 9000000000000000000) == ""
test ex16: date_add("2024-04-31", 0) == ""
