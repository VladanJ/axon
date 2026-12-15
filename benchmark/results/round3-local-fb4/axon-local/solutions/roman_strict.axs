fn roman_strict(s: Str) -> List<Int> {
    let roman_map = {
        "I": 1,
        "V": 5,
        "X": 10,
        "L": 50,
        "C": 100,
        "D": 500,
        "M": 1000
    };

    let mut result = 0;
    let mut prev_value = 0;

    for c in s.chars() {
        let value = roman_map.get(c).unwrap_or(0);
        if value > prev_value {
            result += value - 2 * prev_value;
        } else {
            result += value;
        }
        prev_value = value;
    }

    if result >= 1 && result <= 3999 {
        [result]
    } else {
        []
    }
}
