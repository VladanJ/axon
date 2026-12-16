module date_add

type DateTuple { year: Int, month: Int, day: Int }

fn is_leap_year(year: Int) -> Bool
requires year >= 1 && year <= 9999
{
    (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)
}

fn days_in_month(year: Int, month: Int) -> Int
requires year >= 1 && year <= 9999 && month >= 1 && month <= 12
ensures result >= 28 && result <= 31
{
    if month == 1 || month == 3 || month == 5 || month == 7 || month == 8 || month == 10 || month == 12 {
        31
    } else if month == 4 || month == 6 || month == 9 || month == 11 {
        30
    } else {
        if is_leap_year(year) { 29 } else { 28 }
    }
}

fn parse_date(date: Str) -> Option<DateTuple> {
    if date.len() != 10 { return None }
    if date[4] != "-" || date[7] != "-" { return None }
    
    let year_str = date.slice(0, 4)
    let month_str = date.slice(5, 7)
    let day_str = date.slice(8, 10)
    
    let year_opt = year_str.parse_int()
    let month_opt = month_str.parse_int()
    let day_opt = day_str.parse_int()
    
    match year_opt {
        None => None,
        Some(year) => match month_opt {
            None => None,
            Some(month) => match day_opt {
                None => None,
                Some(day) => {
                    if year < 1 || year > 9999 { return None }
                    if month < 1 || month > 12 { return None }
                    if day < 1 || day > days_in_month(year, month) { return None }
                    Some(DateTuple(year: year, month: month, day: day))
                }
            }
        }
    }
}

fn format_date(year: Int, month: Int, day: Int) -> Str
requires year >= 1 && year <= 9999 && month >= 1 && month <= 12 && day >= 1 && day <= 31
{
    let year_str = if year < 10 {
        "000" + show(year)
    } else if year < 100 {
        "00" + show(year)
    } else if year < 1000 {
        "0" + show(year)
    } else {
        show(year)
    }
    
    let month_str = if month < 10 { "0" + show(month) } else { show(month) }
    let day_str = if day < 10 { "0" + show(day) } else { show(day) }
    
    year_str + "-" + month_str + "-" + day_str
}

fn date_add(date: Str, days: Int) -> Str
requires days >= -4000000 && days <= 4000000
{
    match parse_date(date) {
        None => "",
        Some(dt) => {
            var y = dt.year
            var m = dt.month
            var d = dt.day
            var remaining = days
            
            while remaining > 0 
            decreases remaining
            {
                let days_in_current_month = days_in_month(y, m)
                let days_left_in_month = days_in_current_month - d
                
                if remaining <= days_left_in_month {
                    d = d + remaining
                    remaining = 0
                } else {
                    remaining = remaining - days_left_in_month - 1
                    d = 1
                    if m == 12 {
                        m = 1
                        y = y + 1
                        if y > 9999 { return "" }
                    } else {
                        m = m + 1
                    }
                }
            }
            
            while remaining < 0 
            decreases -remaining
            {
                if d > 1 {
                    let can_subtract = min(d - 1, -remaining)
                    d = d - can_subtract
                    remaining = remaining + can_subtract
                } else {
                    if m == 1 {
                        m = 12
                        y = y - 1
                        if y < 1 { return "" }
                    } else {
                        m = m - 1
                    }
                    d = days_in_month(y, m)
                    remaining = remaining + 1
                }
            }
            
            format_date(y, m, d)
        }
    }
}

test ex1: date_add("2024-02-28", 1) == "2024-02-29"
test ex2: date_add("2023-02-28", 1) == "2023-03-01"
test ex3: date_add("2000-01-01", -1) == "1999-12-31"
test ex4: date_add("1900-02-29", 0) == ""
test zero: date_add("2024-01-15", 0) == "2024-01-15"
test invalid_format: date_add("2024-1-15", 0) == ""
test out_of_range_year: date_add("9999-12-31", 1) == ""
test out_of_range_year_neg: date_add("0001-01-01", -1) == ""
