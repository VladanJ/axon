fn to_roman(mut n: i64) -> String {
    const T: [(i64, &str); 13] = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ];
    let mut s = String::new();
    for &(v, r) in T.iter() {
        while n >= v { s.push_str(r); n -= v; }
    }
    s
}

pub fn roman_strict(s: &str) -> Vec<i64> {
    if s.is_empty() || s.len() > 15 { return Vec::new(); }
    (1..=3999).find(|&n| to_roman(n) == s).map(|n| vec![n]).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(roman_strict("MCMXCIV"), vec![1994]);
        assert_eq!(roman_strict("MMMDCCCLXXXVIII"), vec![3888]);
        assert_eq!(roman_strict("XIV"), vec![14]);
        for s in ["IIII", "IC", "", "VX", "XM", "IIV", "MMMM", "xiv"] {
            assert_eq!(roman_strict(s), Vec::<i64>::new());
        }
    }
}
