fn date_add(date: Str, days: Int) -> Str
requires date.len() == 10 && date[4] == '-' && date[7] == '-' &&
         date[0..4].parse_int().is_some() && date[5..7].parse_int().is_some() && date[8..10].parse_int().is_some()
ensures result.len() == 10 || result == ""
{
    let year = date[0..4].parse_int().unwrap_or(0);
    let month = date[5..7].parse_int().unwrap_or(0);
    let day = date[8..10].parse_int().unwrap_or(0);

    if year < 1 || year > 9999 || month < 1 || month > 12 || day < 1 || day > 31 {
        return "";
    }

    let is_leap_year = (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0);
    let days_in_month = match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap_year { 29 } else { 28 },
        _ => return "",
    };

    if day > days_in_month {
        return "";
    }

    let mut total_days = (year - 1) * 365 + (year - 1) / 4 - (year - 1) / 100 + (year - 1) / 400;
    for m in 1..month {
        total_days += match m {
            1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
            4 | 6 | 9 | 11 => 30,
            2 => if is_leap_year { 29 } else { 28 },
            _ => return "",
        };
    }
    total_days += day;

    total_days += days;

    if total_days < 1 || total_days > 3652058 { // 1 Jan 0001 to 31 Dec 9999
        return "";
    }

    let mut year = 1;
    while total_days > 365 + (year - 1) / 4 - (year - 1) / 100 + (year - 1) / 400 {
        year += 1;
    }
    total_days -= (year - 1) * 365 + (year - 1) / 4 - (year - 1) / 100 + (year - 1) / 400;

    let is_leap_year = (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0);
    let mut month = 1;
    while total_days > match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap_year { 29 } else { 28 },
        _ => return "",
    } {
        month += 1;
    }
    total_days -= match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => if is_leap_year { 29 } else { 28 },
        _ => return "",
    };

    let day = total_days;

    return format("{}-{:02}-{:02}", year, month, day);
}
