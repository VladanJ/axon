module roman

fn roman_strict(s: Str) -> List<Int> {
    let values = { "I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000 }
    let subtractive = { "IV": 4, "IX": 9, "XL": 40, "XC": 90, "CD": 400, "CM": 900 }

    fn parse_roman(s: Str, i: Int, acc: Int) -> Option<Int>
        requires i >= 0 && i <= s.len() && acc >= 0 && acc <= 3999
        ensures match result { Some(n) => n >= 0 && n <= 3999, None => true }
    {
        if i == s.len() {
            if acc >= 1 && acc <= 3999 { Some(acc) } else { None }
        } else {
            let c = s.slice(i, i + 1)
            let next = if i + 1 < s.len() { s.slice(i, i + 2) } else { "" }
            match subtractive.get(next) {
                Some(n) => parse_roman(s, i + 2, acc + n),
                None => match values.get(c) {
                    Some(n) => parse_roman(s, i + 1, acc + n),
                    None => None,
                },
            }
        }
    }

    fn is_valid(s: Str) -> Bool {
        let counts = s.chars().fold({ "I": 0, "V": 0, "X": 0, "L": 0, "C": 0, "D": 0, "M": 0 }, |acc, c| {
            match acc.get(c) {
                Some(n) => { acc.set(c, n + 1) },
                None => acc,
            }
        })

        counts["I"] <= 3 && counts["V"] <= 1 && counts["X"] <= 3 && counts["L"] <= 1 &&
        counts["C"] <= 3 && counts["D"] <= 1 && counts["M"] <= 3 &&
        !s.contains("VV") && !s.contains("LL") && !s.contains("DD") &&
        !s.contains("IIII") && !s.contains("XXXX") && !s.contains("CCCC") && !s.contains("MMMM")
    }

    if is_valid(s) {
        match parse_roman(s, 0, 0) {
            Some(n) => [n],
            None => [],
        }
    } else {
        []
    }
}

test roman_strict_valid: roman_strict("MCMXCIV") == [1994]
test roman_strict_invalid1: roman_strict("IIII") == []
test roman_strict_invalid2: roman_strict("IC") == []
test roman_strict_empty: roman_strict("") == []
