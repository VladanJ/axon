module roman_strict

type RomanDigit = I | V | X | L | C | D | M

fn roman_digit_value(d: RomanDigit) -> Int {
    match d {
        I => 1,
        V => 5,
        X => 10,
        L => 50,
        C => 100,
        D => 500,
        M => 1000
    }
}

fn parse_roman(s: Str) -> List<RomanDigit> {
    var result: List<RomanDigit> = []
    for ch in s {
        match ch {
            'I' => result = result.push(I),
            'V' => result = result.push(V),
            'X' => result = result.push(X),
            'L' => result = result.push(L),
            'C' => result = result.push(C),
            'D' => result = result.push(D),
            'M' => result = result.push(M),
            _ => return []
        }
    }
    result
}

fn roman_strict(s: Str) -> List<Int> {
    if s == "" { return [] }

    var digits = parse_roman(s)
    if digits.len() == 0 { return [] }

    var result = 0
    var prev_value = roman_digit_value(digits[0])
    result = result + prev_value

    for i in 1..digits.len() {
        var current_value = roman_digit_value(digits[i])
        if current_value > prev_value {
            result = result - 2 * prev_value + current_value
        } else {
            result = result + current_value
        }
        prev_value = current_value
    }

    if result < 1 || result > 3999 { return [] }

    [result]
}

test valid: roman_strict("MCMXCIV") == [1994]
test invalid_iiii: roman_strict("IIII") == []
test invalid_ic: roman_strict("IC") == []
test empty: roman_strict("") == []
