pub fn parse_int_strict(s: &str) -> Vec<i64> {
    let t = s.trim_matches(' ');
    let (neg, body) = match t.as_bytes().first() {
        Some(b'-') => (true, &t[1..]),
        Some(b'+') => (false, &t[1..]),
        _ => (false, t),
    };
    let bytes = body.as_bytes();
    if bytes.is_empty() || !bytes[0].is_ascii_digit() || !bytes[bytes.len() - 1].is_ascii_digit() {
        return vec![];
    }
    let limit: i128 = if neg { 1i128 << 63 } else { (1i128 << 63) - 1 };
    let mut value: i128 = 0;
    let mut prev_underscore = false;
    for &b in bytes {
        if b == b'_' {
            if prev_underscore {
                return vec![];
            }
            prev_underscore = true;
        } else if b.is_ascii_digit() {
            prev_underscore = false;
            value = value * 10 + i128::from(b - b'0');
            if value > limit {
                return vec![];
            }
        } else {
            return vec![];
        }
    }
    let v = if neg { -value } else { value };
    vec![v as i64]
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert_eq!(parse_int_strict("  -1_234 "), vec![-1234]);
        assert_eq!(parse_int_strict("+7"), vec![7]);
        assert_eq!(parse_int_strict("1__0"), Vec::<i64>::new());
        assert_eq!(parse_int_strict("9223372036854775808"), Vec::<i64>::new());
    }

    #[test]
    fn edge_cases() {
        let none = Vec::<i64>::new();
        assert_eq!(parse_int_strict("9223372036854775807"), vec![i64::MAX]);
        assert_eq!(parse_int_strict("-9223372036854775808"), vec![i64::MIN]);
        assert_eq!(parse_int_strict("-9223372036854775809"), none);
        assert_eq!(parse_int_strict("+9223372036854775808"), none);
        assert_eq!(parse_int_strict("00000000000000000000000000007"), vec![7]);
        assert_eq!(parse_int_strict("1_000"), vec![1000]);
        assert_eq!(parse_int_strict("1_0_0"), vec![100]);
        assert_eq!(parse_int_strict("-0"), vec![0]);
        assert_eq!(parse_int_strict("0"), vec![0]);
        assert_eq!(parse_int_strict("_1"), none);
        assert_eq!(parse_int_strict("1_"), none);
        assert_eq!(parse_int_strict("+_1"), none);
        assert_eq!(parse_int_strict("-_1"), none);
        assert_eq!(parse_int_strict(""), none);
        assert_eq!(parse_int_strict("   "), none);
        assert_eq!(parse_int_strict("+"), none);
        assert_eq!(parse_int_strict("-"), none);
        assert_eq!(parse_int_strict("+-1"), none);
        assert_eq!(parse_int_strict("--1"), none);
        assert_eq!(parse_int_strict("- 1"), none);
        assert_eq!(parse_int_strict("1 2"), none);
        assert_eq!(parse_int_strict("\t1"), none);
        assert_eq!(parse_int_strict("1\n"), none);
        assert_eq!(parse_int_strict("1a"), none);
        assert_eq!(parse_int_strict("a1"), none);
        assert_eq!(parse_int_strict("１"), none);
        assert_eq!(parse_int_strict("1-"), none);
        assert_eq!(parse_int_strict("   42   "), vec![42]);
    }

    proptest! {
        #[test]
        fn roundtrip(n in any::<i64>(), l in 0usize..3, r in 0usize..3) {
            let s = format!("{}{}{}", " ".repeat(l), n, " ".repeat(r));
            prop_assert_eq!(parse_int_strict(&s), vec![n]);
        }

        #[test]
        fn matches_std(s in "[ +\\-0-9_a]{0,8}") {
            let t = s.trim_matches(' ');
            let ok_shape = {
                let b = t.trim_start_matches(['+', '-']);
                let signs = t.len() - b.len();
                signs <= 1 && !b.is_empty() && !b.starts_with('_') && !b.ends_with('_')
                    && !b.contains("__") && b.bytes().all(|c| c.is_ascii_digit() || c == b'_')
            };
            let expected: Vec<i64> = if ok_shape {
                t.replace('_', "").parse::<i64>().ok().into_iter().collect()
            } else { vec![] };
            prop_assert_eq!(parse_int_strict(&s), expected);
        }
    }
}
