module solutions

fn roman_strict(s: Str) -> List<Int> {
    let roman_to_int = |c: Str| -> Int {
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

    let is_valid_roman = |s: Str| -> Bool {
        let chars = s.chars()
        let len = chars.len()
        if len == 0 { return false }
        var prev_value = 0
        var repeat_count = 0
        for i in 0..len {
            let current_char = chars[i]
            let current_value = roman_to_int(current_char)
            if current_value == 0 { return false }
            if current_value == prev_value {
                repeat_count += 1
                if repeat_count > 3 { return false }
                if current_value == 5 || current_value == 50 || current_value == 500 { return false }
            } else {
                repeat_count = 1
            }
            if current_value > prev_value {
                if prev_value != 0 && (current_value / prev_value != 5 && current_value / prev_value != 10) {
                    return false
                }
            }
            prev_value = current_value
        }
        true
    }

    let roman_to_num = |s: Str| -> Int {
        let chars = s.chars()
        let len = chars.len()
        var total = 0
        var prev_value = 0
        for i in 0..len {
            let current_char = chars[i]
            let current_value = roman_to_int(current_char)
            if current_value > prev_value {
                total += current_value - 2 * prev_value
            } else {
                total += current_value
            }
            prev_value = current_value
        }
        total
    }

    if is_valid_roman(s) {
        let num = roman_to_num(s)
        if num >= 1 && num <= 3999 {
            return [num]
        }
    }
    []
}
