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
    let mm = if m > 2 { m - 3 } else { m + 9 }
    let doy = (153 * mm + 2) / 5 + d - 1
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
    era * 146097 + doe - 719468
}

fn pad(n: Int, w: Int) -> Str {
    var s = to_str(n)
    while s.len() < w { s = "0" + s }
    s
}

fn civil_str(z0: Int) -> Str {
    let z = z0 + 719468
    let era = div(z, 146097)
    let doe = z - era * 146097
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
    let mp = (5 * doy + 2) / 153
    let d = doy - (153 * mp + 2) / 5 + 1
    let m = if mp < 10 { mp + 3 } else { mp - 9 }
    let y = yoe + era * 400 + (if m <= 2 { 1 } else { 0 })
    pad(n: y, w: 4) + "-" + pad(n: m, w: 2) + "-" + pad(n: d, w: 2)
}

fn num(s: Str) -> Int {
    if s.is_digit() { s.parse_int().unwrap_or(-1) } else { -1 }
}

fn date_add(date: Str, days: Int) -> Str {
    if date.len() != 10 || date[4] != "-" || date[7] != "-" { return "" }
    let y = num(date.slice(0, 4))
    let m = num(date.slice(5, 7))
    let d = num(date.slice(8, 10))
    if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 { return "" }
    if d > month_days(y, m) { return "" }
    let z = days_from_civil(y0: y, m: m, d: d) + days
    if z < days_from_civil(y0: 1, m: 1, d: 1) || z > days_from_civil(y0: 9999, m: 12, d: 31) { return "" }
    civil_str(z)
}

test t1: date_add("2024-02-28", 1) == "2024-02-29"
test t2: date_add("2023-02-28", 1) == "2023-03-01"
test t3: date_add("2000-01-01", -1) == "1999-12-31"
test t4: date_add("1900-02-29", 0) == ""
test t5: date_add("0001-01-01", -1) == "" && date_add("9999-12-31", 1) == "" && date_add("9999-12-31", 0) == "9999-12-31"
test t6: date_add("0001-01-01", 0) == "0001-01-01" && date_add("2000-02-29", 365) == "2001-02-28" && date_add("1970-01-01", 19723) == "2024-01-01"
test t7: date_add("2024-1-01", 0) == "" && date_add("2024-13-01", 0) == "" && date_add("0000-01-01", 0) == "" && date_add("2024-04-31", 0) == "" && date_add("+024-01-01", 0) == "" && date_add("2024-01-01 ", 0) == ""
test t8: date_add("0001-01-01", 3652058) == "9999-12-31" && date_add("9999-12-31", -3652058) == "0001-01-01" && date_add("2024-03-01", -4000000) == ""

fn naive_walk(y0: Int, n: Int) -> Bool
    requires n >= 0
{
    var y = y0
    var m = 1
    var d = 1
    let start = pad(n: y0, w: 4) + "-01-01"
    var ok = true
    for k in 0..n {
        let expect = pad(n: y, w: 4) + "-" + pad(n: m, w: 2) + "-" + pad(n: d, w: 2)
        if date_add(start, k) != expect { ok = false }
        if date_add(expect, -k) != start { ok = false }
        if date_add(expect, 0) != expect { ok = false }
        d += 1
        if d > month_days(y, m) { d = 1; m += 1 }
        if m > 12 { m = 1; y += 1 }
    }
    ok
}

test walk1: naive_walk(y0: 1, n: 1500)
test walk2: naive_walk(y0: 1896, n: 3000)
test walk3: naive_walk(y0: 1999, n: 800)
test walk4: naive_walk(y0: 9995, n: 1826)
test leap: date_add("2000-02-29", 0) == "2000-02-29" && date_add("2100-02-29", 0) == "" && date_add("2024-02-30", 0) == "" && date_add("2023-02-29", 0) == "" && date_add("2024-00-10", 0) == "" && date_add("2024-01-00", 0) == "" && date_add("2024-01-32", 0) == ""
