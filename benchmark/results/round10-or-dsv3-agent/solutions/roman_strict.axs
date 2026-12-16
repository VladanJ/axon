module solutions

fn roman_strict(s: Str) -> List<Int> {
    let roman_to_int = |c: Str| {
        match c {
            "I" => 1,
            "V" => 5,
            "X" => 10,
            "L" => 50,
            "C" => 100,
            "D" => 500,
            "M" => 1000,
            _ => 0
        }
    }

    let is_valid = |s: Str| -> Bool {
        let chars = s.chars()
        let len = chars.len()
        if len == 0 { return false }
        var prev_char = ""
        var prev_count = 0
        var prev_value = 0
        for i in 0..len {
            let curr_char = chars[i]
            let curr_value = roman_to_int(curr_char)
            if curr_value == 0 { return false }
            if curr_char == prev_char {
                prev_count += 1
                if (curr_char == "V" || curr_char == "L" || curr_char == "D") && prev_count > 1 { return false }
                if prev_count > 3 { return false }
            } else {
                prev_count = 1
            }
            if i > 0 {
                if curr_value > prev_value {
                    let subtractive_pair = prev_char + curr_char
                    if !["IV", "IX", "XL", "XC", "CD", "CM"].contains(subtractive_pair) { return false }
                    if i > 1 && roman_to_int(chars[i - 2]) <= curr_value { return false }
                }
            }
            prev_char = curr_char
            prev_value = curr_value
        }
        true
    }

    let roman_to_num = |s: Str| -> Int {
        let chars = s.chars()
        let len = chars.len()
        var total = 0
        var i = 0
        while i < len {
            let curr_char = chars[i]
            let curr_value = roman_to_int(curr_char)
            if i + 1 < len {
                let next_char = chars[i + 1]
                let next_value = roman_to_int(next_char)
                if curr_value < next_value {
                    total += next_value - curr_value
                    i += 2
                    continue
                }
            }
            total += curr_value
            i += 1
        }
        total
    }

    if is_valid(s) {
        let num = roman_to_num(s)
        if num >= 1 && num <= 3999 { [num] } else { [] }
    } else {
        []
    }
}

test roman_valid: roman_strict("MCMXCIV") == [1994]
test roman_invalid1: roman_strict("IIII") == []
test roman_invalid2: roman_strict("IC") == []
test roman_invalid3: roman_strict("") == []
