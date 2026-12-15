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

fn parse_date(date: Str) -> Option<Record<year: Int, month: Int, day: Int>> {
    match date.split("-") {
        [y, m, d] => match (y.parse_int(), m.parse_int(), d.parse_int()) {
            (Some(year), Some(month), Some(day)) => {
                if year >= 1 && year <= 9999 && month >= 1 && month <= 12 && day >= 1 && day <= days_in_month(year, month) {
                    Some(Record(year: year, month: month, day: day))
                } else {
                    None
                }
            },
            _ => None,
        },
        _ => None,
    }
}

fn format_date(date: Record<year: Int, month: Int, day: Int>) -> Str {
    show(date.year) + "-" + show(date.month).pad_start(2, "0") + "-" + show(date.day).pad_start(2, "0")
}

fn add_days(date: Record<year: Int, month: Int, day: Int>, days: Int) -> Option<Record<year: Int, month: Int, day: Int>> {
    var year = date.year
    var month = date.month
    var day = date.day
    var total_days = days

    while total_days != 0 {
        let days_in_curr_month = days_in_month(year, month)
        if total_days > 0 {
            let days_to_add = min(total_days, days_in_curr_month - day)
            day += days_to_add
            total_days -= days_to_add
            if day > days_in_curr_month {
                day = 1
                month += 1
                if month > 12 {
                    month = 1
                    year += 1
                }
            }
        } else {
            let days_to_subtract = min(-total_days, day - 1)
            day -= days_to_subtract
            total_days += days_to_subtract
            if day == 0 {
                month -= 1
                if month == 0 {
                    month = 12
                    year -= 1
                }
                day = days_in_month(year, month)
            }
        }
    }

    if year < 1 || year > 9999 {
        None
    } else {
        Some(Record(year: year, month: month, day: day))
    }
}

fn date_add(date: Str, days: Int) -> Str
requires days >= -4000000 && days <= 4000000
{
    match parse_date(date) {
        Some(d) => match add_days(d, days) {
            Some(new_date) => format_date(new_date),
            None => "",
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
test date_add_large_negative: date_add("9999-12-31", -4000000) == "2023-01-01"
