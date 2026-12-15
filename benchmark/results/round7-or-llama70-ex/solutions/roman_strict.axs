module roman_strict

fn roman_strict(s: Str) -> List<Int>
    ensures result.len() <= 1
{
    var i = 0
    var n = 0
    var valid = true
    while i < s.len() {
        if i + 1 < s.len() && (s[i] == 'I' && s[i + 1] == 'V' || 
                              s[i] == 'I' && s[i + 1] == 'X' || 
                              s[i] == 'X' && s[i + 1] == 'L' || 
                              s[i] == 'X' && s[i + 1] == 'C' || 
                              s[i] == 'C' && s[i + 1] == 'D' || 
                              s[i] == 'C' && s[i + 1] == 'M') {
            if s[i] == 'I' && s[i + 1] == 'V' {
                n += 4
            } else if s[i] == 'I' && s[i + 1] == 'X' {
                n += 9
            } else if s[i] == 'X' && s[i + 1] == 'L' {
                n += 40
            } else if s[i] == 'X' && s[i + 1] == 'C' {
                n += 90
            } else if s[i] == 'C' && s[i + 1] == 'D' {
                n += 400
            } else if s[i] == 'C' && s[i + 1] == 'M' {
                n += 900
            }
            i += 2
        } else if s[i] == 'M' {
            n += 1000
            i += 1
        } else if s[i] == 'D' {
            n += 500
            i += 1
        } else if s[i] == 'C' {
            n += 100
            i += 1
        } else if s[i] == 'L' {
            n += 50
            i += 1
        } else if s[i] == 'X' {
            n += 10
            i += 1
        } else if s[i] == 'V' {
            n += 5
            i += 1
        } else if s[i] == 'I' {
            n += 1
            i += 1
        } else {
            valid = false
            break
        }
    }
    if !valid || n < 1 || n > 3999 {
        []
    } else {
        [n]
    }
}

test roman_strict1: roman_strict("MCMXCIV") == [1994]
test roman_strict2: roman_strict("IIII") == []
test roman_strict3: roman_strict("IC") == []
test roman_strict4: roman_strict("") == []
