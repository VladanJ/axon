fn is_leap(y: i64) -> bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn days_in_month(y: i64, m: i64) -> i64 {
    match m {
        2 => {
            if is_leap(y) {
                29
            } else {
                28
            }
        }
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe
}

fn civil_from_days(z: i64) -> (i64, i64, i64) {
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

fn parse(date: &str) -> Option<(i64, i64, i64)> {
    let b = date.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return None;
    }
    let num = |s: &[u8]| -> Option<i64> {
        s.iter().try_fold(0i64, |acc, &c| {
            c.is_ascii_digit().then(|| acc * 10 + i64::from(c - b'0'))
        })
    };
    let y = num(&b[0..4])?;
    let m = num(&b[5..7])?;
    let d = num(&b[8..10])?;
    if !(1..=9999).contains(&y) || !(1..=12).contains(&m) || d < 1 || d > days_in_month(y, m) {
        return None;
    }
    Some((y, m, d))
}

pub fn date_add(date: &str, days: i64) -> String {
    let Some((y, m, d)) = parse(date) else {
        return String::new();
    };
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
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert_eq!(date_add("2024-02-28", 1), "2024-02-29");
        assert_eq!(date_add("2023-02-28", 1), "2023-03-01");
        assert_eq!(date_add("2000-01-01", -1), "1999-12-31");
        assert_eq!(date_add("1900-02-29", 0), "");
    }

    #[test]
    fn edges() {
        assert_eq!(date_add("2000-02-29", 0), "2000-02-29");
        assert_eq!(date_add("2000-02-29", 366), "2001-03-01");
        assert_eq!(date_add("0001-01-01", 0), "0001-01-01");
        assert_eq!(date_add("0001-01-01", -1), "");
        assert_eq!(date_add("9999-12-31", 0), "9999-12-31");
        assert_eq!(date_add("9999-12-31", 1), "");
        assert_eq!(date_add("9999-12-30", 1), "9999-12-31");
        assert_eq!(date_add("0001-01-02", -1), "0001-01-01");
        assert_eq!(date_add("0001-01-01", 3652058), "9999-12-31");
        assert_eq!(date_add("9999-12-31", -3652058), "0001-01-01");
        assert_eq!(date_add("0001-01-01", 3652059), "");
        assert_eq!(date_add("0001-01-01", 4000000), "");
        assert_eq!(date_add("0001-01-01", -4000000), "");
        assert_eq!(date_add("0000-01-01", 1), "");
        assert_eq!(date_add("2023-13-01", 0), "");
        assert_eq!(date_add("2023-00-01", 0), "");
        assert_eq!(date_add("2023-01-00", 0), "");
        assert_eq!(date_add("2023-01-32", 0), "");
        assert_eq!(date_add("2023-04-31", 0), "");
        assert_eq!(date_add("2023-04-30", 0), "2023-04-30");
        assert_eq!(date_add("2023-06-30", 1), "2023-07-01");
        assert_eq!(date_add("2023-09-30", 1), "2023-10-01");
        assert_eq!(date_add("2023-11-30", 1), "2023-12-01");
        assert_eq!(date_add("2023-12-31", 1), "2024-01-01");
        assert_eq!(date_add("2023-1-01", 0), "");
        assert_eq!(date_add("2023-01-01 ", 0), "");
        assert_eq!(date_add("2023/01/01", 0), "");
        assert_eq!(date_add("+023-01-01", 0), "");
        assert_eq!(date_add("2023-+1-01", 0), "");
        assert_eq!(date_add("", 0), "");
        assert_eq!(date_add("2023-01-0a", 0), "");
        assert_eq!(date_add("1600-02-29", 0), "1600-02-29");
        assert_eq!(date_add("2100-02-29", 0), "");
        assert_eq!(date_add("2024-03-01", -1), "2024-02-29");
    }

    fn naive_next(y: i64, m: i64, d: i64) -> (i64, i64, i64) {
        if d < days_in_month(y, m) {
            (y, m, d + 1)
        } else if m < 12 {
            (y, m + 1, 1)
        } else {
            (y + 1, 1, 1)
        }
    }

    #[test]
    fn walk_all_days() {
        let (mut y, mut m, mut d) = (1, 1, 1);
        let mut z = days_from_civil(1, 1, 1);
        while y <= 9999 {
            assert_eq!(civil_from_days(z), (y, m, d));
            assert_eq!(days_from_civil(y, m, d), z);
            (y, m, d) = naive_next(y, m, d);
            z += 1;
        }
    }

    proptest! {
        #[test]
        fn inverse(z in 0i64..3652059, k in -4000000i64..4000000) {
            let s = date_add("0001-01-01", z);
            prop_assert_eq!(s.len(), 10);
            let t = date_add(&s, k);
            if (0..3652059).contains(&(z + k)) {
                prop_assert_eq!(date_add(&t, -k), s);
            } else {
                prop_assert_eq!(t, "");
            }
        }
    }
}
