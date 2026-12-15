module date_add

fn is_leap_year(year: Int) -> Bool {
    (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
}

fn days_in_month(year: Int, month: Int) -> Int {
    match month {
        1 => 31,
        2 => if is_leap_year(year) { 29 } else { 28 },
        3 => 31,
        4 => 30,
        5 => 31,
        6 => 30,
        7 => 31,
        8 => 31,
        9 => 30,
        10 => 31,
        11 => 30,
        12 => 31,
        _ => 0
    }
}

fn parse_date(date: Str) -> Option<(Int, Int, Int)> {
    if date.len() != 10 || date[4] != '-' || date[7] != '-' {
        return None
    }
    let year = date.slice(0, 4).parse_int()
    let month = date.slice(5, 7).parse_int()
    let day = date.slice(8, 10).parse_int()
    match (year, month, day) {
        (Some(y), Some(m), Some(d)) => {
            if y >= 1 && y <= 9999 && m >= 1 && m <= 12 && d >= 1 && d <= days_in_month(y, m) {
                Some((y, m, d))
            } else {
                None
            }
        },
        _ => None
    }
}

fn format_date(year: Int, month: Int, day: Int) -> Str {
    let year_str = show(year).pad_start(4, '0')
    let month_str = show(month).pad_start(2, '0')
    let day_str = show(day).pad_start(2, '0')
    year_str + "-" + month_str + "-" + day_str
}

fn date_add(date: Str, days: Int) -> Str {
    match parse_date(date) {
        Some((year, month, day)) => {
            var y = year
            var m = month
            var d = day + days
            while d > days_in_month(y, m) || d < 1 {
                if d > days_in_month(y, m) {
                    d -= days_in_month(y, m)
                    m += 1
                    if m > 12 {
                        m = 1
                        y += 1
                    }
                } else {
                    m -= 1
                    if m < 1 {
                        m = 12
                        y -= 1
                    }
                    d += days_in_month(y, m)
                }
                if y < 1 || y > 9999 {
                    return ""
                }
            }
            format_date(y, m, d)
        },
        None => ""
    }
}

test leap_year: date_add("2024-02-28", 1) == "2024-02-29"
test non_leap_year: date_add("2023-02-28", 1) == "2023-03-01"
test negative_days: date_add("2000-01-01", -1) == "1999-12-31"
test invalid_date: date_add("1900-02-29", 0) == ""
