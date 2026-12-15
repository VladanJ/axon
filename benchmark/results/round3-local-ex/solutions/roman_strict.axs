module solutions

fn roman_strict(s: Str) -> List<Int>
    requires s.is_upper() && s.len() >= 0 && s.len() <= 15
    ensures result.len() == 0 || (result.len() == 1 && result[0] >= 1 && result[0] <= 3999)
{
    let roman_map = {
        "I": 1,
        "V": 5,
        "X": 10,
        "L": 50,
        "C": 100,
        "D": 500,
        "M": 1000
    }

    var total = 0
    var prev_value = 0

    for i in 0..s.len() {
        let char = s[i]
        let value = roman_map.get(char).unwrap_or(0)

        if value > prev_value {
            total += value - 2 * prev_value
        } else {
            total += value
        }

        prev_value = value
    }

    if total >= 1 && total <= 3999 {
        [total]
    } else {
        []
    }
}
