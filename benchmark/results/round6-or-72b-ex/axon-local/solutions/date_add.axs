module date_add

fn is_leap_year(year: Int) -> Bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

fn days_in_month(year: Int, month: Int) -> Int {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap_year(year) { 29 } else { 28 },
        _ => 0,
    }
}

fn parse_date(date: Str) -> Option<(Int, Int, Int)> {
    let parts = date.split("-")
    if parts.len() != 3 { return None }
    let year = parts[0].parse_int()
    let month = parts[1].parse_int()
    let day = parts[2].parse_int()
    match (year, month, day) {
        (Some(y), Some(m), Some(d)) => {
            if y >= 1 && y <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= days_in_month(y, m) {
                Some((y, m, d))
            } else {
                None
            }
        },
        _ => None,
    }
}

fn format_date(year: Int, month: Int, day: Int) -> Str {
    format!("{:04}-{:02}-{:02}", year, month, day)
}

fn add_days(year: Int, month: Int, day: Int, days: Int) -> Option<(Int, Int, Int)> {
    var y = year
    var m = month
    var d = day
    while days != 0 {
        let days_in_curr_month = days_in_month(y, m)
        if days > 0 {
            let days_to_add = min(days, days_in_curr_month - d + 1)
            d += days_to_add
            days -= days_to_add
            if d > days_in_curr_month {
                d = 1
                m += 1
                if m > 12 {
                    m = 1
                    y += 1
                }
            }
        } else {
            let days_to_subtract = min(-days, d)
            d -= days_to_subtract
            days += days_to_subtract
            if d == 0 {
                m -= 1
                if m == 0 {
                    m = 12
                    y -= 1
                }
                d = days_in_month(y, m)
            }
        }
    }
    if y >= 1 && y <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= days_in_month(y, m) {
        Some((y, m, d))
    } else {
        None
    }
}

fn date_add(date: Str, days: Int) -> Str
requires abs(days) <= 4000000
{
    match parse_date(date) {
        Some((year, month, day)) => {
            match add_days(year, month, day, days) {
                Some((y, m, d)) => format_date(y, m, d),
                None => "",
            }
        },
        None => "",
    }
}

test date_add_2024_02_28: date_add("2024-02-28", 1) == "2024-02-29"
test date_add_2023_02_28: date_add("2023-02-28", 1) == "2023-03-01"
test date_add_2000_01_01: date_add("2000-01-01", -1) == "1999-12-31"
test date_add_1900_02_29: date_add("1900-02-29", 0) == ""
test date_add_invalid: date_add("2023-02-30", 0) == ""
test date_add_large_positive: date_add("2023-01-01", 4000000) == "9999-12-31"
test date_add_large_negative: date_add("2023-01-01", -4000000) == "0001-01-01"
