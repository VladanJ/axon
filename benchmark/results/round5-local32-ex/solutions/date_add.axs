module date_add

fn is_leap_year(year: Int) -> Bool {
    (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)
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
    match date.split("-") {
        [year_str, month_str, day_str] => {
            match (year_str.parse_int(), month_str.parse_int(), day_str.parse_int()) {
                (Some(year), Some(month), Some(day)) => {
                    if year >= 1 && year <= 9999 && month >= 1 && month <= 12 && day >= 1 && day <= days_in_month(year, month) {
                        Some((year, month, day))
                    } else {
                        None
                    }
                }
                _ => None
            }
        }
        _ => None
    }
}

fn format_date(year: Int, month: Int, day: Int) -> Str {
    to_str(year) + "-" + (if month < 10 { "0" + to_str(month) } else { to_str(month) }) + "-" + (if day < 10 { "0" + to_str(day) } else { to_str(day) })
}

fn date_add(date: Str, days: Int) -> Str {
    match parse_date(date) {
        Some((year, month, day)) => {
            var y = year
            var m = month
            var d = day + days
            while d <= 0 || d > days_in_month(y, m) {
                if d <= 0 {
                    if m == 1 {
                        y -= 1
                        m = 12
                    } else {
                        m -= 1
                    }
                    d += days_in_month(y, m)
                } else {
                    d -= days_in_month(y, m)
                    if m == 12 {
                        y += 1
                        m = 1
                    } else {
                        m += 1
                    }
                }
            }
            if y >= 1 && y <= 9999 {
                format_date(y, m, d)
            } else {
                ""
            }
        }
        None => ""
    }
}

test add1: date_add("2024-02-28", 1) == "2024-02-29"
test add2: date_add("2023-02-28", 1) == "2023-03-01"
test add3: date_add("2000-01-01", -1) == "1999-12-31"
test add4: date_add("1900-02-29", 0) == ""
