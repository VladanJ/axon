module roman_strict

fn sym_value(c: Str) -> Int
ensures result >= 0 && result <= 1000
{
    if c == "I" { 1 }
    else if c == "V" { 5 }
    else if c == "X" { 10 }
    else if c == "L" { 50 }
    else if c == "C" { 100 }
    else if c == "D" { 500 }
    else if c == "M" { 1000 }
    else { 0 }
}

fn to_roman(n: Int) -> Str
requires n >= 1 && n <= 3999
{
    let vals: List<Int> = [1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1]
    let syms: List<Str> = ["M", "CM", "D", "CD", "C", "XC", "L", "XL", "X", "IX", "V", "IV", "I"]
    var out = ""
    var rest = n
    var i = 0
    while i < 13 {
        while rest >= vals[i] decreases rest {
            out = out + syms[i]
            rest = rest - vals[i]
        }
        i = i + 1
    }
    out
}

fn roman_strict(s: Str) -> List<Int>
ensures result.len() <= 1
{
    let n = s.len()
    if n == 0 || n > 20 {
        return []
    }
    var total = 0
    var i = 0
    while i < n {
        let v = sym_value(s[i])
        if v == 0 {
            return []
        }
        if i + 1 < n && sym_value(s[i + 1]) > v {
            total = total - v
        } else {
            total = total + v
        }
        i = i + 1
    }
    if total < 1 || total > 3999 {
        return []
    }
    if to_roman(total) == s { [total] } else { [] }
}

test ex1: roman_strict("MCMXCIV") == [1994]
test ex2: roman_strict("IIII") == []
test ex3: roman_strict("IC") == []
test ex4: roman_strict("") == []
test ex5: roman_strict("XIV") == [14]
test ex6: roman_strict("MMMCMXCIX") == [3999]
test ex7: roman_strict("MMMM") == []
test ex8: roman_strict("xiv") == []
test ex9: roman_strict("VX") == []
test ex10: roman_strict("IIV") == []
test ex11: roman_strict("XM") == []
