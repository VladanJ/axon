pub fn int_to_roman(n: i64) -> String {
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
    let mut n = n;
    let mut out = String::new();
    for &(v, s) in TABLE.iter() {
        while n >= v {
            out.push_str(s);
            n -= v;
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn from_roman(s: &str) -> i64 {
        let val = |c| match c {
            'I' => 1,
            'V' => 5,
            'X' => 10,
            'L' => 50,
            'C' => 100,
            'D' => 500,
            'M' => 1000,
            _ => panic!(),
        };
        let v: Vec<i64> = s.chars().map(val).collect();
        let mut t = 0;
        for i in 0..v.len() {
            if i + 1 < v.len() && v[i] < v[i + 1] {
                t -= v[i];
            } else {
                t += v[i];
            }
        }
        t
    }

    #[test]
    fn examples() {
        assert_eq!(int_to_roman(1), "I");
        assert_eq!(int_to_roman(3), "III");
        assert_eq!(int_to_roman(4), "IV");
        assert_eq!(int_to_roman(9), "IX");
        assert_eq!(int_to_roman(14), "XIV");
        assert_eq!(int_to_roman(40), "XL");
        assert_eq!(int_to_roman(58), "LVIII");
        assert_eq!(int_to_roman(90), "XC");
        assert_eq!(int_to_roman(400), "CD");
        assert_eq!(int_to_roman(444), "CDXLIV");
        assert_eq!(int_to_roman(900), "CM");
        assert_eq!(int_to_roman(1994), "MCMXCIV");
        assert_eq!(int_to_roman(3999), "MMMCMXCIX");
        assert_eq!(int_to_roman(2888), "MMDCCCLXXXVIII");
    }

    proptest! {
        #[test]
        fn roundtrip(n in 1i64..=3999) {
            let r = int_to_roman(n);
            prop_assert_eq!(from_roman(&r), n);
            prop_assert!(!r.contains("IIII") && !r.contains("XXXX") && !r.contains("CCCC"));
            prop_assert!(!r.contains("VV") && !r.contains("LL") && !r.contains("DD"));
        }
    }
}
