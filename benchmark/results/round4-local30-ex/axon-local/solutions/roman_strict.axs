module roman

type RomanDigit = I | V | X | L | C | D | M
type RomanPair = IV | IX | XL | XC | CD | CM

fn char_to_digit(c: Char) -> Option<RomanDigit>
{
    match c {
        'I' => Some(I),
        'V' => Some(V),
        'X' => Some(X),
        'L' => Some(L),
        'C' => Some(C),
        'D' => Some(D),
        'M' => Some(M),
        _ => None
    }
}

fn digit_to_value(d: RomanDigit) -> Int
{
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

fn pair_to_value(p: RomanPair) -> Int
{
    match p {
        IV => 4,
        IX => 9,
        XL => 40,
        XC => 90,
        CD => 400,
        CM => 900
    }
}

fn is_valid_pair(p: Str) -> Bool
{
    match p {
        "IV" | "IX" | "XL" | "XC" | "CD" | "CM" => true,
        _ => false
    }
}

fn parse_roman(s: Str) -> Option<Int>
{
    if s == "" { return None }
    
    var i = 0
    var total = 0
    
    while i < s.len() {
        // Check for a pair first
        if i + 1 < s.len() {
            let pair = s.slice(i, i + 2)
            if is_valid_pair(pair) {
                total += pair_to_value(pair)
                i += 2
                continue
            }
        }
        
        // Check for single digit
        let c = s[i]
        match char_to_digit(c) {
            Some(digit) => {
                total += digit_to_value(digit)
                i += 1
            },
            None => return None
        }
    }
    
    Some(total)
}

fn roman_strict(s: Str) -> List<Int>
{
    match parse_roman(s) {
        Some(n) => if n >= 1 && n <= 3999 { [n] } else { [] },
        None => []
    }
}

test basic: roman_strict("MCMXCIV") == [1994]
test invalid_repeated: roman_strict("IIII") == []
test invalid_combo: roman_strict("IC") == []
test empty: roman_strict("") == []
test valid_single: roman_strict("V") == [5]
test invalid_single: roman_strict("VV") == []
test valid_pair: roman_strict("IV") == [4]
test invalid_pair: roman_strict("IL") == []
test max: roman_strict("MMMCMXCIX") == [3999]
test min: roman_strict("I") == [1]
