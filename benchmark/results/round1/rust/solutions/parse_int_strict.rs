pub fn parse_int_strict(s: &str) -> Vec<i64> {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() && b[i] == b' ' {
        i += 1;
    }
    let mut neg = false;
    if i < b.len() && (b[i] == b'+' || b[i] == b'-') {
        neg = b[i] == b'-';
        i += 1;
    }
    let mut end = b.len();
    while end > i && b[end - 1] == b' ' {
        end -= 1;
    }
    let body = &b[i..end];
    if body.is_empty() || !body[0].is_ascii_digit() || !body[body.len() - 1].is_ascii_digit() {
        return vec![];
    }
    let mut val: i128 = 0;
    let mut prev_us = false;
    for &c in body {
        if c == b'_' {
            if prev_us {
                return vec![];
            }
            prev_us = true;
        } else if c.is_ascii_digit() {
            prev_us = false;
            val = val * 10 + (c - b'0') as i128;
            if val > 1i128 << 64 {
                return vec![];
            }
        } else {
            return vec![];
        }
    }
    if neg {
        val = -val;
    }
    if val < i64::MIN as i128 || val > i64::MAX as i128 {
        return vec![];
    }
    vec![val as i64]
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(parse_int_strict("  -1_234 "), vec![-1234]);
        assert_eq!(parse_int_strict("+7"), vec![7]);
        assert_eq!(parse_int_strict("1__0"), Vec::<i64>::new());
        assert_eq!(parse_int_strict("9223372036854775808"), Vec::<i64>::new());
        assert_eq!(parse_int_strict("-9223372036854775808"), vec![i64::MIN]);
        assert_eq!(parse_int_strict("9223372036854775807"), vec![i64::MAX]);
        assert_eq!(parse_int_strict("0000000000000000000000000000000007"), vec![7]);
        for bad in ["", " ", "+", "-", "_1", "1_", "+_1", "1 2", "\t1", "1\n", "+-1", "- 1", "１"] {
            assert_eq!(parse_int_strict(bad), Vec::<i64>::new(), "{bad:?}");
        }
    }
}
