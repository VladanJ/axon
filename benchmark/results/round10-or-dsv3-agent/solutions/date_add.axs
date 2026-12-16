module solutions

fn date_add(date: Str, days: Int) -> Str {
    if date.len() != 10 || date[4] != '-' || date[7] != '-' {
        return ""
    }
    let year_str = date.slice(0, 4)
    let month_str = date.slice(5, 7)
    let day_str = date.slice(8, 10)
    match (year_str.parse_int(), month_str.parse_int(), day_str.parse_int()) {
        (Some(year), Some(month), Some(day)) => {
            if year < 1 || year > 9999 || month < 1 || month > 12 || day < 1 || day > days_in_month(year, month) {
                return ""
            }
            let total_days = date_to_days(year, month, day) + days
            if total_days < 0 || total_days > date_to_days(9999, 12, 31) {
                return ""
            }
            let (new_year, new_month, new_day) = days_to_date(total_days)
            format_date(new_year, new_month, new_day)
        },
        _ => ""
    }
}

fn is_leap_year(year: Int) -> Bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

fn days_in_month(year: Int, month: Int) -> Int {
    match month {
        2 => if is_leap_year(year) { 29 } else { 28 },
        4 => 30,
        6 => 30,
        9 => 30,
        11 => 30,
        _ => 31
    }
}

fn date_to_days(year: Int, month: Int, day: Int) -> Int {
    var total = 0
    for y in 1..year {
        total += if is_leap_year(y) { 366 } else { 365 }
    }
    for m in 1..month {
        total += days_in_month(year, m)
    }
    total + day - 1
}

fn days_to_date(days: Int) -> (Int, Int, Int) {
    var remaining = days
    var year = 1
    while remaining >= if is_leap_year(year) { 366 } else { 365 } {
        remaining -= if is_leap_year(year) { 366 } else { 365 }
        year += 1
    }
    var month = 1
    while remaining >= days_in_month(year, month) {
        remaining -= days_in_month(year, month)
        month += 1
    }
    (year, month, remaining + 1)
}

fn format_date(year: Int, month: Int, day: Int) -> Str {
    let year_str = show(year).pad_start(4, '0')
    let month_str = show(month).pad_start(2, '0')
    let day_str = show(day).pad_start(2, '0')
    year_str + "-" + month_str + "-" + day_str
}

test add_one_day_leap: date_add("2024-02-28", 1) == "2024-02-29"
test add_one_day_non_leap: date_add("2023-02-28", 1) == "2023-03-01"
test subtract_one_day: date_add("2000-01-01", -1) == "1999-12-31"
test invalid_date: date_add("1900-02-29", 0) == ""
