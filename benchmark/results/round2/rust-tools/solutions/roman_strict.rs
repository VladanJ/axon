fn to_roman(mut n: i64) -> String {
    const TABLE: [(i64, &str); 13] = [
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ];
    let mut s = String::new();
    for &(v, sym) in TABLE.iter() {
        while n >= v {
            s.push_str(sym);
            n -= v;
        }
    }
    s
}

pub fn roman_strict(s: &str) -> Vec<i64> {
    if s.is_empty() || s.len() > 15 {
        return Vec::new();
    }
    (1..=3999).find(|&n| to_roman(n) == s).into_iter().collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn examples() {
        assert_eq!(roman_strict("MCMXCIV"), vec![1994]);
        assert_eq!(roman_strict("IIII"), Vec::<i64>::new());
        assert_eq!(roman_strict("IC"), Vec::<i64>::new());
        assert_eq!(roman_strict(""), Vec::<i64>::new());
    }

    #[test]
    fn known() {
        let cases = [
            ("I", 1), ("II", 2), ("III", 3), ("IV", 4), ("V", 5), ("VI", 6), ("IX", 9),
            ("X", 10), ("XIV", 14), ("XL", 40), ("XC", 90), ("C", 100), ("CD", 400),
            ("D", 500), ("CM", 900), ("M", 1000), ("MMMCMXCIX", 3999),
            ("MMMDCCCLXXXVIII", 3888), ("MMXXIV", 2024), ("LXXX", 80),
        ];
        for (s, n) in cases {
            assert_eq!(roman_strict(s), vec![n], "{s}");
        }
    }

    #[test]
    fn invalid() {
        for s in [
            "VX", "IC", "XM", "IIV", "MMMM", "xiv", "VV", "LL", "DD", "IL", "XD", "VL",
            "IXI", "IXX", "XCX", "CMC", "IVI", "XIIII", " I", "I ", "MMMMCMXCIX", "IM",
            "IIX", "CCCC", "MMMDCCCLXXXVIIII", "A", "DM", "LC", "VIV",
        ] {
            assert!(roman_strict(s).is_empty(), "{s}");
        }
    }

    #[test]
    fn roundtrip_all() {
        for n in 1..=3999 {
            assert_eq!(roman_strict(&to_roman(n)), vec![n]);
        }
    }
}
