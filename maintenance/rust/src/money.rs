//! Amounts in cents, and the numbers that commands contain.

fn digits(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}

/// "12.50" or "12"; at most 7 digits before the point, exactly 2 after it.
pub fn parse(s: &str) -> Option<i64> {
    let (whole, frac) = match s.split_once('.') {
        Some((w, f)) => (w, Some(f)),
        None => (s, None),
    };
    if !digits(whole) || whole.len() > 7 {
        return None;
    }
    let cents = match frac {
        None => 0,
        Some(f) if digits(f) && f.len() == 2 => f.parse::<i64>().ok()?,
        Some(_) => return None,
    };
    Some(whole.parse::<i64>().ok()? * 100 + cents)
}

pub fn show(cents: i64) -> String {
    debug_assert!(cents >= 0);
    format!("{}.{:02}", cents / 100, cents % 100)
}

/// A whole number in lo..=hi, digits only.
pub fn parse_within(s: &str, lo: i64, hi: i64) -> Option<i64> {
    if !digits(s) || s.len() > 6 {
        return None;
    }
    s.parse().ok().filter(|n| (lo..=hi).contains(n))
}

pub fn parse_quantity(s: &str) -> Option<i64> {
    parse_within(s, 1, 100_000)
}

/// `p` percent of an amount, rounded down.
pub fn percent(amount: i64, p: i64) -> i64 {
    debug_assert!(amount >= 0 && (0..=100).contains(&p));
    amount * p / 100
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses() {
        assert_eq!(parse("12.50"), Some(1250));
        assert_eq!(parse("7"), Some(700));
        for bad in ["", ".", "1.", "1.5", "1.505", "-1", "a", "1.2.3", "12345678"] {
            assert_eq!(parse(bad), None, "{bad}");
        }
    }

    #[test]
    fn shows_and_rounds() {
        assert_eq!(show(1205), "12.05");
        assert_eq!(percent(199, 10), 19);
    }

    #[test]
    fn quantity_bounds() {
        assert_eq!(parse_quantity("0"), None);
        assert_eq!(parse_quantity("100000"), Some(100_000));
        assert_eq!(parse_quantity("100001"), None);
    }
}
