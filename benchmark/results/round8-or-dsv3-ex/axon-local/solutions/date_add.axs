module date_add

fn is_leap_year(year: Int) -> Bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

fn days_in_month(year: Int, month: Int) -> Int {
    match month {
        2 => if is_leap_year(year) { 29 } else { 28 },
        4 | 6 | 9 | 11 => 30,
        _ => 31
    }
}

fn is_valid_date(date: Str) -> Bool {
    if date.len() != 10 || date[4] != '-' || date[7] != '-' { return false }
    let year = date.slice(0, 4).parse_int().unwrap_or(0)
    let month = date.slice(5, 7).parse_int().unwrap_or(0)
    let day = date.slice(8, 10).parse_int().unwrap_or(0)
    year >= 1 && year <= 9999 && month >= 1 && month <= 12 && day >= 1 && day <= days_in_month(year, month)
}

fn date_add(date: Str, days: Int) -> Str {
    if !is_valid_date(date) { return "" }
    let year = date.slice(0, 4).parse_int().unwrap_or(0)
    let month = date.slice(5, 7).parse_int().unwrap_or(0)
    let day = date.slice(8, 10).parse_int().unwrap_or(0)
    var total_days = days
    var y = year
    var m = month
    var d = day
    while total_days != 0 {
        if total_days > 0 {
            d += 1
            if d > days_in_month(y, m) {
                d = 1
                m += 1
                if m > 12 {
                    m = 1
                    y += 1
                    if y > 9999 { return "" }
                }
            }
            total_days -= 1
        } else {
            d -= 1
            if d < 1 {
                m -= 1
                if m < 1 {
                    m = 12
                    y -= 1
                    if y < 1 { return "" }
                }
                d = days_in_month(y, m)
            }
            total_days += 1
        }
    }
    let year_str = if y < 10 { "000" + to_str(y) } else if y < 100 { "00" + to_str(y) } else if y < 1000 { "0" + to_str(y) } else { to_str(y) }
    let month_str = if m < 10 { "0" + to_str(m) } else { to_str(m) }
    let day_str = if d < 10 { "0" + to_str(d) } else { to_str(d) }
    year_str + "-" + month_str + "-" + day_str
}

test leap_year: date_add("2024-02-28", 1) == "2024-02-29"
test non_leap_year: date_add("2023-02-28", 1) == "2023-03-01"
test negative_days: date_add("2000-01-01", -1) == "1999-12-31"
test invalid_date: date_add("1900-02-29", 0) == ""
