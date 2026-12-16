module solutions

fn roman_strict(s: Str) -> List<Int> {
    let roman_map = [('I', 1), ('V', 5), ('X', 10), ('L', 50), ('C', 100), ('D', 500), ('M', 1000)]
    let subtractive_map = [('I', 'V', 4), ('I', 'X', 9), ('X', 'L', 40), ('X', 'C', 90), ('C', 'D', 400), ('C', 'M', 900)]
    let mut total = 0
    let mut i = 0
    while i < s.len() {
        let current_char = s[i]
        let next_char = if i + 1 < s.len() { s[i + 1] } else { ' ' }
        let subtractive_value = subtractive_map.find(|(a, b, _)| a == current_char && b == next_char)
        if subtractive_value.is_some() {
            total += subtractive_value.unwrap().2
            i += 2
        } else {
            let roman_value = roman_map.find(|(c, _)| c == current_char)
            if roman_value.is_some() {
                total += roman_value.unwrap().1
                i += 1
            } else {
                return []
            }
        }
    }
    if total >= 1 && total <= 3999 {
        [total]
    } else {
        []
    }
}
