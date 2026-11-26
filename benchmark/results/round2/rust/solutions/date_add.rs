fn is_leap(y: i64) -> bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn days_in_month(y: i64, m: i64) -> i64 {
    match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        _ => if is_leap(y) { 29 } else { 28 },
    }
}

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}

fn civil_from_days(z: i64) -> (i64, i64, i64) {
    let z = z + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (if m <= 2 { y + 1 } else { y }, m, d)
}

pub fn date_add(date: &str, days: i64) -> String {
    let b = date.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return String::new();
    }
    for (i, c) in b.iter().enumerate() {
        if i != 4 && i != 7 && !c.is_ascii_digit() {
            return String::new();
        }
    }
    let num = |s: &[u8]| s.iter().fold(0i64, |a, c| a * 10 + (c - b'0') as i64);
    let (y, m, d) = (num(&b[0..4]), num(&b[5..7]), num(&b[8..10]));
    if y < 1 || !(1..=12).contains(&m) || d < 1 || d > days_in_month(y, m) {
        return String::new();
    }
    let z = days_from_civil(y, m, d) + days;
    if z < days_from_civil(1, 1, 1) || z > days_from_civil(9999, 12, 31) {
        return String::new();
    }
    let (y, m, d) = civil_from_days(z);
    format!("{:04}-{:02}-{:02}", y, m, d)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(date_add("2024-02-28", 1), "2024-02-29");
        assert_eq!(date_add("2023-02-28", 1), "2023-03-01");
        assert_eq!(date_add("2000-01-01", -1), "1999-12-31");
        assert_eq!(date_add("1900-02-29", 0), "");
        assert_eq!(date_add("0001-01-01", -1), "");
        assert_eq!(date_add("0001-01-01", 0), "0001-01-01");
        assert_eq!(date_add("9999-12-31", 1), "");
        assert_eq!(date_add("0001-01-01", 3652058), "9999-12-31");
        assert_eq!(date_add("0000-01-01", 0), "");
        assert_eq!(date_add("2000-02-29", 365), "2001-02-28");
        assert_eq!(date_add("+200-01-01", 0), "");
    }
}
