fn to_roman(n: Int) -> Str
    requires n >= 0
{
    let vals = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    let syms = ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
    var out = ""
    var r = n
    for k in 0..13 {
        while r >= vals[k] {
            out = out + syms[k]
            r -= vals[k]
        }
    }
    out
}

fn sym_val(c: Str) -> Int {
    if c == "I" { 1 } else if c == "V" { 5 } else if c == "X" { 10 } else if c == "L" { 50 }
    else if c == "C" { 100 } else if c == "D" { 500 } else if c == "M" { 1000 } else { 0 }
}

fn roman_strict(s: Str) -> List<Int>
    ensures result == [] || (result.len() == 1 && result[0] >= 1 && result[0] <= 3999 && to_roman(result[0]) == s)
{
    let n = s.len()
    if n == 0 || n > 20 { return [] }
    var total = 0
    for i in 0..n {
        let v = sym_val(s[i])
        if v == 0 { return [] }
        if i + 1 < n && sym_val(s[i + 1]) > v { total -= v } else { total += v }
    }
    if total < 1 || total > 3999 { return [] }
    if to_roman(total) == s { [total] } else { [] }
}

test t1: roman_strict("MCMXCIV") == [1994]
test t2: roman_strict("IIII") == []
test t3: roman_strict("IC") == []
test t4: roman_strict("") == []
test t5: roman_strict("XIV") == [14]
test t6: roman_strict("VX") == [] && roman_strict("XM") == [] && roman_strict("IIV") == [] && roman_strict("MMMM") == [] && roman_strict("xiv") == []
test t7: roman_strict("MMMCMXCIX") == [3999] && roman_strict("I") == [1] && roman_strict("IIX") == [] && roman_strict("VV") == []
