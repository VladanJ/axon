module roman

fn roman_strict(s: Str) -> List<Int> {
    let symbols = [
        ("M", 1000), ("CM", 900), ("D", 500), ("CD", 400),
        ("C", 100), ("XC", 90), ("L", 50), ("XL", 40),
        ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1)
    ]
    var i = 0
    var n = 0
    while i < s.len() {
        var matched = false
        for (sym, val) in symbols {
            if s.slice(i, i + sym.len()) == sym {
                n += val
                i += sym.len()
                matched = true
                break
            }
        }
        if !matched { return [] }
    }
    if n < 1 || n > 3999 { return [] }
    [n]
}

test roman_valid: roman_strict("MCMXCIV") == [1994]
test roman_invalid1: roman_strict("IIII") == []
test roman_invalid2: roman_strict("IC") == []
test roman_invalid3: roman_strict("") == []
