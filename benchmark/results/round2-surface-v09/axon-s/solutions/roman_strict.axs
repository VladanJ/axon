fn sym_val(c: Str) -> Int {
    if c == "I" { 1 } else if c == "V" { 5 } else if c == "X" { 10 } else if c == "L" { 50 }
    else if c == "C" { 100 } else if c == "D" { 500 } else if c == "M" { 1000 } else { 0 }
}

fn to_roman(n: Int) -> Str
    requires n >= 1 && n <= 3999
    domain n in 1..4000
{
    let vals = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    let syms = ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
    var out = ""
    var r = n
    for i in 0..vals.len() {
        while r >= vals[i] {
            out = out + syms[i]
            r -= vals[i]
        }
    }
    out
}

fn roman_strict(s: Str) -> List<Int>
    ensures result.len() == 0 || (result.len() == 1 && to_roman(result[0]) == s)
{
    if s.len() == 0 || s.len() > 15 { return [] }
    var total = 0
    for i in 0..s.len() {
        let v = sym_val(s[i])
        if v == 0 { return [] }
        if i + 1 < s.len() && sym_val(s[i + 1]) > v { total -= v } else { total += v }
    }
    if total < 1 || total > 3999 { return [] }
    if to_roman(total) == s { [total] } else { [] }
}

test e1: roman_strict("MCMXCIV") == [1994]
test e2: roman_strict("IIII") == []
test e3: roman_strict("IC") == []
test e4: roman_strict("") == []
test e5: roman_strict("XIV") == [14] && roman_strict("VX") == [] && roman_strict("XM") == [] && roman_strict("IIV") == []
test e6: roman_strict("MMMM") == [] && roman_strict("xiv") == [] && roman_strict("MMMCMXCIX") == [3999] && roman_strict("I") == [1]
test e7: roman_strict("IXI") == [] && roman_strict("VV") == [] && roman_strict("XCX") == [] && roman_strict("CDC") == []
