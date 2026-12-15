module solutions

fn is_leap_year(year: Int) -> Bool {
    (year % 4 == 0) && (year % 100 != 0 || year % 400 == 0)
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
    }
}

fn parse_date(date: Str) -> Option<(Int, Int, Int)> {
    if date.len() != 10 || date[4] != '-' || date[7] != '-' {
        return None
    }

    let year_str = date.slice(0, 4)
    let month_str = date.slice(5, 7)
    let day_str = date.slice(8, 10)

    match (year_str.parse_int(), month_str.parse_int(), day_str.parse_int()) {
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

fn date_add(date: Str, days: Int) -> Str {
    match parse_date(date) {
        Some((year, month, day)) => {
            var y = year
            var m = month
            var d = day

            if days < 0 {
                for _ in 0..(-days) {
                    if d > 1 {
                        d -= 1
                    } else {
                        if m > 1 {
                            m -= 1
                            d = days_in_month(y, m)
                        } else {
                            y -= 1
                            m = 12
                            d = 31
                        }
                    }
                }
            } else {
                for _ in 0..days {
                    if d < days_in_month(y, m) {
                        d += 1
                    } else {
                        if m < 12 {
                            m += 1
                            d = 1
                        } else {
                            y += 1
                            m = 1
                            d = 1
                        }
                    }
                }
            }

            if y < 1 || y > 9999 {
                ""
            } else {
                let year_str = y.to_str()
                let month_str = if m < 10 { "0" + m.to_str() } else { m.to_str() }
                let day_str = if d < 10 { "0" + d.to_str() } else { d.to_str() }
                year_str + "-" + month_str + "-" + day_str
            }
        },
        None => "",
    }
}

test add_one: date_add("2024-02-28", 1) == "2024-02-29"
test add_day: date_add("2023-02-28", 1) == "2023-03-01"
test subtract_one: date_add("2000-01-01", -1) == "1999-12-31"
test invalid_date: date_add("1900-02-29", 0) == ""
test leap_year: date_add("2024-02-28", 1) == "2024-02-29"
test end_of_month: date_add("2023-01-31", 1) == "2023-02-01"
test end_of_year: date_add("2023-12-31", 1) == "2024-01-01"
test start_of_year: date_add("2024-01-01", -1) == "2023-12-31"
test invalid_format: date_add("2023-13-01", 1) == ""
test invalid_day: date_add("2023-02-29", 1) == ""
test large_positive: date_add("2023-01-01", 4000000) == "3158-06-27"
test large_negative: date_add("2023-01-01", -4000000) == "1087-07-05"
