module date_add

fn date_add(date: Str, days: Int) -> Str
requires date.len() == 10 && date[4] == '-' && date[7] == '-'
ensures result.len() == 10 || result == ""
{
    let year = date.slice(0, 4).parse_int().unwrap_or(0, 0)
    let month = date.slice(5, 7).parse_int().unwrap_or(0, 0)
    let day = date.slice(8, 10).parse_int().unwrap_or(0, 0)

    if year < 1 || year > 9999 || month < 1 || month > 12 || day < 1 || day > days_in_month(year, month) {
        return ""
    }

    let mut jd = gregorian_to_jd(year, month, day)
    jd = jd + days

    if jd < 1721426 || jd > 2488320 {
        return ""
    }

    let (year, month, day) = jd_to_gregorian(jd)
    return format("{:04}-{:02}-{:02}", year, month, day)
}

fn days_in_month(year: Int, month: Int) -> Int
{
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap_year(year) { 29 } else { 28 },
        _ => 0
    }
}

fn is_leap_year(year: Int) -> Bool
{
    (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
}

fn gregorian_to_jd(year: Int, month: Int, day: Int) -> Int
{
    let a = (14 - month) / 12
    let y = year + 4800 - a
    let m = month + 12 * a - 3
    return day + (153 * m + 2) / 5 + 365 * y + y / 4 - y / 100 + y / 400 - 32045
}

fn jd_to_gregorian(jd: Int) -> (Int, Int, Int)
{
    let a = jd + 32044
    let b = (4 * a + 3) / 146097
    let c = a - (146097 * b) / 4
    let d = (4 * c + 3) / 1461
    let e = c - (1461 * d) / 4
    let m = (5 * e + 2) / 153
    let day = e - (153 * m + 2) / 5 + 1
    let month = m + 3 - 12 * (m / 10)
    let year = 100 * b + d - 4800 + (m / 10)
    return (year, month, day)
}

test add_one_day: date_add("2024-02-28", 1) == "2024-02-29"
test add_one_day_non_leap: date_add("2023-02-28", 1) == "2023-03-01"
test subtract_one_day: date_add("2000-01-01", -1) == "1999-12-31"
test invalid_leap_day: date_add("1900-02-29", 0) == ""
test invalid_date: date_add("2024-02-30", 0) == ""
test out_of_range_future: date_add("9999-12-31", 1) == ""
test out_of_range_past: date_add("0001-01-01", -1) == ""
