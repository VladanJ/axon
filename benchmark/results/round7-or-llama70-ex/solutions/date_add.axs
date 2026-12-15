module solutions

fn date_add(date: Str, days: Int) -> Str
    requires days >= -4000000 && days <= 4000000
    ensures result == "" || (result.len() == 10 && result[4] == '-' && result[7] == '-')
{
    let year = date.slice(0, 4).parse_int().unwrap_or(0)
    let month = date.slice(5, 7).parse_int().unwrap_or(0)
    let day = date.slice(8, 10).parse_int().unwrap_or(0)

    if year < 1 || year > 9999 || month < 1 || month > 12 {
        return ""
    }

    let is_leap_year = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
    let days_in_month = if month == 2 {
        if is_leap_year { 29 } else { 28 }
    } else if month == 4 || month == 6 || month == 9 || month == 11 {
        30
    } else {
        31
    }

    if day < 1 || day > days_in_month {
        return ""
    }

    let total_days = year * 365 + year / 4 - year / 100 + year / 400
        + (if month > 2 && is_leap_year { 1 } else { 0 })
        + (if month > 2 { 0 } else if is_leap_year { -1 } else { 0 })
        + day - 1 + days

    let new_year = total_days / 365 + total_days / 1461 + total_days / 36524 - total_days / 146097
    let new_month = (total_days % 365) / 30 + (total_days % 365) / 91 + (if (total_days % 365) < 59 { 0 } else if (total_days % 365) < 90 { 1 } else if (total_days % 365) < 120 { 2 } else if (total_days % 365) < 151 { 3 } else if (total_days % 365) < 181 { 4 } else if (total_days % 365) < 212 { 5 } else if (total_days % 365) < 243 { 6 } else if (total_days % 365) < 273 { 7 } else if (total_days % 365) < 304 { 8 } else if (total_days % 365) < 334 { 9 } else if (total_days % 365) < 365 { 10 } else { 11 })
    let new_day = (total_days % 365) % 30 + (if (total_days % 365) < 59 { 0 } else if (total_days % 365) < 90 { 31 } else if (total_days % 365) < 120 { 59 } else if (total_days % 365) < 151 { 90 } else if (total_days % 365) < 181 { 120 } else if (total_days % 365) < 212 { 151 } else if (total_days % 365) < 243 { 181 } else if (total_days % 365) < 273 { 212 } else if (total_days % 365) < 304 { 243 } else if (total_days % 365) < 334 { 273 } else if (total_days % 365) < 365 { 304 } else { 334 })

    if new_year < 1 || new_year > 9999 {
        return ""
    }

    let new_is_leap_year = new_year % 4 == 0 && (new_year % 100 != 0 || new_year % 400 == 0)
    let new_days_in_month = if new_month == 2 {
        if new_is_leap_year { 29 } else { 28 }
    } else if new_month == 4 || new_month == 6 || new_month == 9 || new_month == 11 {
        30
    } else {
        31
    }

    if new_day > new_days_in_month {
        return ""
    }

    to_str(new_year) + "-" + (if new_month < 10 { "0" } else { "" }) + to_str(new_month) + "-" + (if new_day < 10 { "0" } else { "" }) + to_str(new_day)
}

test date_add1: date_add("2024-02-28", 1) == "2024-02-29"
test date_add2: date_add("2023-02-28", 1) == "2023-03-01"
test date_add3: date_add("2000-01-01", -1) == "1999-12-31"
test date_add4: date_add("1900-02-29", 0) == ""
