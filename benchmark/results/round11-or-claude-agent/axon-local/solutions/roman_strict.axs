module roman_strict

fn char_value(c: Str) -> Int
requires c.len() == 1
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

fn is_valid_char(c: Str) -> Bool
requires c.len() == 1
{
    c == "I" || c == "V" || c == "X" || c == "L" || c == "C" || c == "D" || c == "M"
}

fn to_int(s: Str) -> Int
requires s.len() > 0 && s.len() <= 15
requires forall i in 0..s.len(): is_valid_char(s[i])
{
    var total = 0
    var i = 0
    while i < s.len()
    invariant i >= 0 && i <= s.len()
    invariant total >= 0
    decreases s.len() - i
    {
        let curr = char_value(s[i])
        if i + 1 < s.len() {
            let next = char_value(s[i + 1])
            if curr < next {
                total = total + next - curr
                i = i + 2
            } else {
                total = total + curr
                i = i + 1
            }
        } else {
            total = total + curr
            i = i + 1
        }
    }
    total
}

fn to_roman(n: Int) -> Str
requires n >= 1 && n <= 3999
{
    var result = ""
    var num = n
    
    while num >= 1000 decreases num {
        result = result + "M"
        num = num - 1000
    }
    
    if num >= 900 {
        result = result + "CM"
        num = num - 900
    }
    
    if num >= 500 {
        result = result + "D"
        num = num - 500
    }
    
    if num >= 400 {
        result = result + "CD"
        num = num - 400
    }
    
    while num >= 100 decreases num {
        result = result + "C"
        num = num - 100
    }
    
    if num >= 90 {
        result = result + "XC"
        num = num - 90
    }
    
    if num >= 50 {
        result = result + "L"
        num = num - 50
    }
    
    if num >= 40 {
        result = result + "XL"
        num = num - 40
    }
    
    while num >= 10 decreases num {
        result = result + "X"
        num = num - 10
    }
    
    if num >= 9 {
        result = result + "IX"
        num = num - 9
    }
    
    if num >= 5 {
        result = result + "V"
        num = num - 5
    }
    
    if num >= 4 {
        result = result + "IV"
        num = num - 4
    }
    
    while num >= 1 decreases num {
        result = result + "I"
        num = num - 1
    }
    
    result
}

fn roman_strict(s: Str) -> List<Int> {
    if s.len() == 0 || s.len() > 15 {
        return []
    }
    
    var i = 0
    while i < s.len()
    invariant i >= 0 && i <= s.len()
    decreases s.len() - i
    {
        if !is_valid_char(s[i]) {
            return []
        }
        i = i + 1
    }
    
    let value = to_int(s)
    
    if value < 1 || value > 3999 {
        return []
    }
    
    let canonical = to_roman(value)
    
    if s == canonical {
        [value]
    } else {
        []
    }
}

test test1: roman_strict("MCMXCIV") == [1994]
test test2: roman_strict("IIII") == []
test test3: roman_strict("IC") == []
test test4: roman_strict("") == []
test test5: roman_strict("XIV") == [14]
test test6: roman_strict("VX") == []
test test7: roman_strict("XM") == []
test test8: roman_strict("IIV") == []
test test9: roman_strict("MMMM") == []
test test10: roman_strict("xiv") == []
test test11: roman_strict("I") == [1]
test test12: roman_strict("V") == [5]
test test13: roman_strict("X") == [10]
test test14: roman_strict("L") == [50]
test test15: roman_strict("C") == [100]
test test16: roman_strict("D") == [500]
test test17: roman_strict("M") == [1000]
test test18: roman_strict("IV") == [4]
test test19: roman_strict("IX") == [9]
test test20: roman_strict("XL") == [40]
test test21: roman_strict("XC") == [90]
test test22: roman_strict("CD") == [400]
test test23: roman_strict("CM") == [900]
test test24: roman_strict("MMMCMXCIX") == [3999]
