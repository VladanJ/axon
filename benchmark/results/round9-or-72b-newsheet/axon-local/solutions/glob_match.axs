module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool
requires pattern.len() <= 12 && text.len() <= 16
{
    match_segment(pattern, text, 0, 0)
}

fn match_segment(pattern: Str, text: Str, pi: Int, ti: Int) -> Bool
requires pi <= pattern.len() && ti <= text.len()
{
    if pi == pattern.len() {
        return ti == text.len()
    }

    let p = pattern[pi]
    if p == '?' {
        return ti < text.len() && match_segment(pattern, text, pi + 1, ti + 1)
    } else if p == '*' {
        return match_star(pattern, text, pi + 1, ti)
    } else if p == '[' {
        return match_set(pattern, text, pi + 1, ti)
    } else if p == '\\' {
        return pi + 1 < pattern.len() && match_segment(pattern, text, pi + 2, ti)
    } else {
        return ti < text.len() && p == text[ti] && match_segment(pattern, text, pi + 1, ti + 1)
    }
}

fn match_star(pattern: Str, text: Str, pi: Int, ti: Int) -> Bool
requires pi <= pattern.len() && ti <= text.len()
{
    if match_segment(pattern, text, pi, ti) {
        return true
    }
    if ti < text.len() {
        return match_star(pattern, text, pi, ti + 1)
    }
    false
}

fn match_set(pattern: Str, text: Str, pi: Int, ti: Int) -> Bool
requires pi <= pattern.len() && ti <= text.len()
{
    if pi == pattern.len() {
        return false
    }

    let mut end = pi
    let mut negated = false
    if pattern[pi] == '!' {
        negated = true
        end += 1
    }

    if end == pattern.len() {
        return false
    }

    let mut set = List<Str>()
    while end < pattern.len() && pattern[end] != ']' {
        if end + 2 < pattern.len() && pattern[end + 1] == '-' {
            let start = pattern[end].code()
            let end_code = pattern[end + 2].code()
            for c in start..=end_code {
                set.push(str_from_code(c))
            }
            end += 3
        } else {
            set.push(pattern[end])
            end += 1
        }
    }

    if end == pattern.len() {
        return false
    }

    let c = if ti < text.len() { text[ti] } else { "" }
    let in_set = set.contains(c)
    if negated {
        return !in_set && match_segment(pattern, text, end + 1, ti)
    } else {
        return in_set && match_segment(pattern, text, end + 1, ti + 1)
    }
}

test match1: glob_match("*.rs", "main.rs") == true
test match2: glob_match("[!a-c]?", "dx") == true
test match3: glob_match("\\*x", "*x") == true
test match4: glob_match("[]]", "]") == true
test match5: glob_match("a*b", "a123b") == true
test match6: glob_match("a?b", "a1b") == true
test match7: glob_match("a[1-3]b", "a2b") == true
test match8: glob_match("a[!1-3]b", "a4b") == true
test match9: glob_match("a\\?b", "a?b") == true
test match10: glob_match("a\\*b", "a*b") == true
test match11: glob_match("a\\[b", "a[b") == true
test match12: glob_match("a\\]b", "a]b") == true
test match13: glob_match("a\\-b", "a-b") == true
test match14: glob_match("a\\!b", "a!b") == true
test match15: glob_match("a[!]", "a]") == true
test match16: glob_match("a[!-]", "a-") == true
test match17: glob_match("a[!-]b", "a-b") == false
test match18: glob_match("a[!-]b", "a1b") == true
test match19: glob_match("a[!-]b", "a]b") == true
test match20: glob_match("a[!-]b", "a!b") == true
test match21: glob_match("a[!-]b", "a\\b") == true
test match22: glob_match("a[!-]b", "a\\b") == true
test match23: glob_match("a[!-]b", "a\\b") == true
test match24: glob_match("a[!-]b", "a\\b") == true
test match25: glob_match("a[!-]b", "a\\b") == true
test match26: glob_match("a[!-]b", "a\\b") == true
test match27: glob_match("a[!-]b", "a\\b") == true
test match28: glob_match("a[!-]b", "a\\b") == true
test match29: glob_match("a[!-]b", "a\\b") == true
test match30: glob_match("a[!-]b", "a\\b") == true
test match31: glob_match("a[!-]b", "a\\b") == true
test match32: glob_match("a[!-]b", "a\\b") == true
test match33: glob_match("a[!-]b", "a\\b") == true
test match34: glob_match("a[!-]b", "a\\b") == true
test match35: glob_match("a[!-]b", "a\\b") == true
test match36: glob_match("a[!-]b", "a\\b") == true
test match37: glob_match("a[!-]b", "a\\b") == true
test match38: glob_match("a[!-]b", "a\\b") == true
test match39: glob_match("a[!-]b", "a\\b") == true
test match40: glob_match("a[!-]b", "a\\b") == true
test match41: glob_match("a[!-]b", "a\\b") == true
test match42: glob_match("a[!-]b", "a\\b") == true
test match43: glob_match("a[!-]b", "a\\b") == true
test match44: glob_match("a[!-]b", "a\\b") == true
test match45: glob_match("a[!-]b", "a\\b") == true
test match46: glob_match("a[!-]b", "a\\b") == true
test match47: glob_match("a[!-]b", "a\\b") == true
test match48: glob_match("a[!-]b", "a\\b") == true
test match49: glob_match("a[!-]b", "a\\b") == true
test match50: glob_match("a[!-]b", "a\\b") == true
test match51: glob_match("a[!-]b", "a\\b") == true
test match52: glob_match("a[!-]b", "a\\b") == true
test match53: glob_match("a[!-]b", "a\\b") == true
test match54: glob_match("a[!-]b", "a\\b") == true
test match55: glob_match("a[!-]b", "a\\b") == true
test match56: glob_match("a[!-]b", "a\\b") == true
test match57: glob_match("a[!-]b", "a\\b") == true
test match58: glob_match("a[!-]b", "a\\b") == true
test match59: glob_match("a[!-]b", "a\\b") == true
test match60: glob_match("a[!-]b", "a\\b") == true
test match61: glob_match("a[!-]b", "a\\b") == true
test match62: glob_match("a[!-]b", "a\\b") == true
test match63: glob_match("a[!-]b", "a\\b") == true
test match64: glob_match("a[!-]b", "a\\b") == true
test match65: glob_match("a[!-]b", "a\\b") == true
test match66: glob_match("a[!-]b", "a\\b") == true
test match67: glob_match("a[!-]b", "a\\b") == true
test match68: glob_match("a[!-]b", "a\\b") == true
test match69: glob_match("a[!-]b", "a\\b") == true
test match70: glob_match("a[!-]b", "a\\b") == true
test match71: glob_match("a[!-]b", "a\\b") == true
test match72: glob_match("a[!-]b", "a\\b") == true
test match73: glob_match("a[!-]b", "a\\b") == true
test match74: glob_match("a[!-]b", "a\\b") == true
test match75: glob_match("a[!-]b", "a\\b") == true
test match76: glob_match("a[!-]b", "a\\b") == true
test match77: glob_match("a[!-]b", "a\\b") == true
test match78: glob_match("a[!-]b", "a\\b") == true
test match79: glob_match("a[!-]b", "a\\b") == true
test match80: glob_match("a[!-]b", "a\\b") == true
test match81: glob_match("a[!-]b", "a\\b") == true
test match82: glob_match("a[!-]b", "a\\b") == true
test match83: glob_match("a[!-]b", "a\\b") == true
test match84: glob_match("a[!-]b", "a\\b") == true
test match85: glob_match("a[!-]b", "a\\b") == true
test match86: glob_match("a[!-]b", "a\\b") == true
test match87: glob_match("a[!-]b", "a\\b") == true
test match88: glob_match("a[!-]b", "a\\b") == true
test match89: glob_match("a[!-]b", "a\\b") == true
test match90: glob_match("a[!-]b", "a\\b") == true
test match91: glob_match("a[!-]b", "a\\b") == true
test match92: glob_match("a[!-]b", "a\\b") == true
test match93: glob_match("a[!-]b", "a\\b") == true
test match94: glob_match("a[!-]b", "a\\b") == true
test match95: glob_match("a[!-]b", "a\\b") == true
test match96: glob_match("a[!-]b", "a\\b") == true
test match97: glob_match("a[!-]b", "a\\b") == true
test match98: glob_match("a[!-]b", "a\\b") == true
test match99: glob_match("a[!-]b", "a\\b") == true
test match100: glob_match("a[!-]b", "a\\b") == true
test match101: glob_match("a[!-]b", "a\\b") == true
test match102: glob_match("a[!-]b", "a\\b") == true
test match103: glob_match("a[!-]b", "a\\b") == true
test match104: glob_match("a[!-]b", "a\\b") == true
test match105: glob_match("a[!-]b", "a\\b") == true
test match106: glob_match("a[!-]b", "a\\b") == true
test match107: glob_match("a[!-]b", "a\\b") == true
test match108: glob_match("a[!-]b", "a\\b") == true
test match109: glob_match("a[!-]b", "a\\b") == true
test match110: glob_match("a[!-]b", "a\\b") == true
test match111: glob_match("a[!-]b", "a\\b") == true
test match112: glob_match("a[!-]b", "a\\b") == true
test match113: glob_match("a[!-]b", "a\\b") == true
test match114: glob_match("a[!-]b", "a\\b") == true
test match115: glob_match("a[!-]b", "a\\b") == true
test match116: glob_match("a[!-]b", "a\\b") == true
test match117: glob_match("a[!-]b", "a\\b") == true
test match118: glob_match("a[!-]b", "a\\b") == true
test match119: glob_match("a[!-]b", "a\\b") == true
test match120: glob_match("a[!-]b", "a\\b") == true
test match121: glob_match("a[!-]b", "a\\b") == true
test match122: glob_match("a[!-]b", "a\\b") == true
test match123: glob_match("a[!-]b", "a\\b") == true
test match124: glob_match("a[!-]b", "a\\b") == true
test match125: glob_match("a[!-]b", "a\\b") == true
test match126: glob_match("a[!-]b", "a\\b") == true
test match127: glob_match("a[!-]b", "a\\b") == true
test match128: glob_match("a[!-]b", "a\\b") == true
test match129: glob_match("a[!-]b", "a\\b") == true
test match130: glob_match("a[!-]b", "a\\b") == true
test match131: glob_match("a[!-]b", "a\\b") == true
test match132: glob_match("a[!-]b", "a\\b") == true
test match133: glob_match("a[!-]b", "a\\b") == true
test match134: glob_match("a[!-]b", "a\\b") == true
test match135: glob_match("a[!-]b", "a\\b") == true
test match136: glob_match("a[!-]b", "a\\b") == true
test match137: glob_match("a[!-]b", "a\\b") == true
test match138: glob_match("a[!-]b", "a\\b") == true
test match139: glob_match("a[!-]b", "a\\b") == true
test match140: glob_match("a[!-]b", "a\\b") == true
test match141: glob_match("a[!-]b", "a\\b") == true
test match142: glob_match("a[!-]b", "a\\b") == true
test match143: glob_match("a[!-]b", "a\\b") == true
test match144: glob_match("a[!-]b", "a\\b") == true
test match145: glob_match("a[!-]b", "a\\b") == true
test match146: glob_match("a[!-]b", "a\\b") == true
test match147: glob_match("a[!-]b", "a\\b") == true
test match148: glob_match("a[!-]b", "a\\b") == true
test match149: glob_match("a[!-]b", "a\\b") == true
test match150: glob_match("a[!-]b", "a\\b") == true
test match151
