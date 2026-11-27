fn is_leap(y: Int) -> Bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn month_days(y: Int, m: Int) -> Int {
    if m == 2 { if is_leap(y) { 29 } else { 28 } }
    else if m == 4 || m == 6 || m == 9 || m == 11 { 30 }
    else { 31 }
}

fn days_from_civil(y0: Int, m: Int, d: Int) -> Int {
    let y = if m <= 2 { y0 - 1 } else { y0 }
    let era = div(y, 400)
    let yoe = y - era * 400
    let mp = if m > 2 { m - 3 } else { m + 9 }
    let doy = (153 * mp + 2) / 5 + d - 1
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
    era * 146097 + doe - 719468
}

fn civil_from_days(z0: Int) -> List<Int> {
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

fn pad(n: Int, w: Int) -> Str {
    var s = to_str(n)
    while s.len() < w decreases w - s.len() { s = "0" + s }
    s
}

fn date_add(date: Str, days: Int) -> Str {
    if date.len() != 10 { return "" }
    for i in 0..10 {
        if i == 4 || i == 7 {
            if date[i] != "-" { return "" }
        } else if !date[i].is_digit() { return "" }
    }
    let y = date.slice(0, 4).parse_int().unwrap_or(0)
    let m = date.slice(5, 7).parse_int().unwrap_or(0)
    let d = date.slice(8, 10).parse_int().unwrap_or(0)
    if y < 1 || m < 1 || m > 12 || d < 1 || d > month_days(y, m) { return "" }
    let z = days_from_civil(y0: y, m: m, d: d) + days
    let lo = days_from_civil(y0: 1, m: 1, d: 1)
    let hi = days_from_civil(y0: 9999, m: 12, d: 31)
    if z < lo || z > hi { return "" }
    let r = civil_from_days(z)
    pad(n: r[0], w: 4) + "-" + pad(n: r[1], w: 2) + "-" + pad(n: r[2], w: 2)
}

fn roundtrip(y: Int, m: Int, d: Int) -> Bool
    requires y >= 1 && y <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= 28
    ensures result
    domain y in 1..10000
    domain m in 1..13
    domain d in 1..29
{
    civil_from_days(days_from_civil(y0: y, m: m, d: d)) == [y, m, d]
}

test e1: date_add("2024-02-28", 1) == "2024-02-29"
test e2: date_add("2023-02-28", 1) == "2023-03-01"
test e3: date_add("2000-01-01", -1) == "1999-12-31"
test e4: date_add("1900-02-29", 0) == ""
test e5: date_add("0001-01-01", -1) == "" && date_add("9999-12-31", 1) == "" && date_add("9999-12-31", 0) == "9999-12-31"
test e6: date_add("0001-01-01", 0) == "0001-01-01" && date_add("0000-01-01", 0) == "" && date_add("2000-02-29", 366) == "2001-03-01"
test e7: date_add("2024-1-01", 0) == "" && date_add("2024-13-01", 0) == "" && date_add("2024-04-31", 0) == "" && date_add("2024-00-10", 0) == ""
test e8: date_add("1970-01-01", 19723) == "2024-01-01" && date_add("0001-01-01", 3652058) == "9999-12-31"
test e9: date_add("2024+01-01", 0) == "" && date_add(" 024-01-01", 0) == "" && date_add("2024-01-01", -4000000) == ""
