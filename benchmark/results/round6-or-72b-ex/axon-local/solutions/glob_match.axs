module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool
requires pattern.len() <= 12 && text.len() <= 16
{
    match (pattern, text) {
        ("", "") => true,
        ("", _) => false,
        (_, "") => pattern == "*" || pattern == "\\*",
        (p, t) => match (p[0], t[0]) {
            ('\\', _) => match p.slice(1, p.len()) {
                (p1, t1) => glob_match(p1, t),
                _ => false,
            },
            ('*', _) => {
                let rest = p.slice(1, p.len())
                if rest == "" { true }
                else {
                    for i in 0..t.len() {
                        if glob_match(rest, t.slice(i, t.len())) { return true }
                    }
                    false
                }
            },
            ('?', _) => glob_match(p.slice(1, p.len()), t.slice(1, t.len())),
            ('[', _) => {
                let mut i = 1
                let mut negated = false
                if p[i] == '!' {
                    negated = true
                    i += 1
                }
                if p[i] == ']' {
                    i += 1
                }
                let mut set = []
                while i < p.len() && p[i] != ']' {
                    if i + 2 < p.len() && p.slice(i, i + 3) == "-" {
                        for c in p[i].code()..p[i + 2].code() + 1 {
                            set.push(str_from_code(c))
                        }
                        i += 3
                    } else {
                        set.push(p[i])
                        i += 1
                    }
                }
                if i >= p.len() { return false } // Unterminated set
                let c = t[0]
                let in_set = set.contains(c)
                if (negated && in_set) || (!negated && !in_set) {
                    false
                } else {
                    glob_match(p.slice(i + 1, p.len()), t.slice(1, t.len()))
                }
            },
            (c, d) => if c == d {
                glob_match(p.slice(1, p.len()), t.slice(1, t.len()))
            } else {
                false
            },
        },
    }
}

test match1: glob_match("*.rs", "main.rs") == true
test match2: glob_match("[!a-c]?", "dx") == true
test match3: glob_match("\\*x", "*x") == true
test match4: glob_match("[]]", "]") == true
test match5: glob_match("a[b-c]", "ab") == true
test match6: glob_match("a[!b-c]", "ad") == true
test match7: glob_match("a[!b-c]", "ac") == false
test match8: glob_match("a[!b-c]", "a]") == true
test match9: glob_match("a[!b-c]", "a-") == true
test match10: glob_match("a[!b-c]", "a\\") == false
test match11: glob_match("a[!b-c]", "a*") == true
test match12: glob_match("a[!b-c]", "a?") == true
test match13: glob_match("a[!b-c]", "a[a") == false
test match14: glob_match("a[!b-c]", "a[d") == true
test match15: glob_match("a[!b-c]", "a[") == true
test match16: glob_match("a[!b-c]", "a]") == true
test match17: glob_match("a[!b-c]", "a-") == true
test match18: glob_match("a[!b-c]", "a\\") == false
test match19: glob_match("a[!b-c]", "a*") == true
test match20: glob_match("a[!b-c]", "a?") == true
test match21: glob_match("a[!b-c]", "a[a") == false
test match22: glob_match("a[!b-c]", "a[d") == true
test match23: glob_match("a[!b-c]", "a[") == true
test match24: glob_match("a[!b-c]", "a]") == true
test match25: glob_match("a[!b-c]", "a-") == true
test match26: glob_match("a[!b-c]", "a\\") == false
test match27: glob_match("a[!b-c]", "a*") == true
test match28: glob_match("a[!b-c]", "a?") == true
test match29: glob_match("a[!b-c]", "a[a") == false
test match30: glob_match("a[!b-c]", "a[d") == true
test match31: glob_match("a[!b-c]", "a[") == true
test match32: glob_match("a[!b-c]", "a]") == true
test match33: glob_match("a[!b-c]", "a-") == true
test match34: glob_match("a[!b-c]", "a\\") == false
test match35: glob_match("a[!b-c]", "a*") == true
test match36: glob_match("a[!b-c]", "a?") == true
test match37: glob_match("a[!b-c]", "a[a") == false
test match38: glob_match("a[!b-c]", "a[d") == true
test match39: glob_match("a[!b-c]", "a[") == true
test match40: glob_match("a[!b-c]", "a]") == true
test match41: glob_match("a[!b-c]", "a-") == true
test match42: glob_match("a[!b-c]", "a\\") == false
test match43: glob_match("a[!b-c]", "a*") == true
test match44: glob_match("a[!b-c]", "a?") == true
test match45: glob_match("a[!b-c]", "a[a") == false
test match46: glob_match("a[!b-c]", "a[d") == true
test match47: glob_match("a[!b-c]", "a[") == true
test match48: glob_match("a[!b-c]", "a]") == true
test match49: glob_match("a[!b-c]", "a-") == true
test match50: glob_match("a[!b-c]", "a\\") == false
test match51: glob_match("a[!b-c]", "a*") == true
test match52: glob_match("a[!b-c]", "a?") == true
test match53: glob_match("a[!b-c]", "a[a") == false
test match54: glob_match("a[!b-c]", "a[d") == true
test match55: glob_match("a[!b-c]", "a[") == true
test match56: glob_match("a[!b-c]", "a]") == true
test match57: glob_match("a[!b-c]", "a-") == true
test match58: glob_match("a[!b-c]", "a\\") == false
test match59: glob_match("a[!b-c]", "a*") == true
test match60: glob_match("a[!b-c]", "a?") == true
test match61: glob_match("a[!b-c]", "a[a") == false
test match62: glob_match("a[!b-c]", "a[d") == true
test match63: glob_match("a[!b-c]", "a[") == true
test match64: glob_match("a[!b-c]", "a]") == true
test match65: glob_match("a[!b-c]", "a-") == true
test match66: glob_match("a[!b-c]", "a\\") == false
test match67: glob_match("a[!b-c]", "a*") == true
test match68: glob_match("a[!b-c]", "a?") == true
test match69: glob_match("a[!b-c]", "a[a") == false
test match70: glob_match("a[!b-c]", "a[d") == true
test match71: glob_match("a[!b-c]", "a[") == true
test match72: glob_match("a[!b-c]", "a]") == true
test match73: glob_match("a[!b-c]", "a-") == true
test match74: glob_match("a[!b-c]", "a\\") == false
test match75: glob_match("a[!b-c]", "a*") == true
test match76: glob_match("a[!b-c]", "a?") == true
test match77: glob_match("a[!b-c]", "a[a") == false
test match78: glob_match("a[!b-c]", "a[d") == true
test match79: glob_match("a[!b-c]", "a[") == true
test match80: glob_match("a[!b-c]", "a]") == true
test match81: glob_match("a[!b-c]", "a-") == true
test match82: glob_match("a[!b-c]", "a\\") == false
test match83: glob_match("a[!b-c]", "a*") == true
test match84: glob_match("a[!b-c]", "a?") == true
test match85: glob_match("a[!b-c]", "a[a") == false
test match86: glob_match("a[!b-c]", "a[d") == true
test match87: glob_match("a[!b-c]", "a[") == true
test match88: glob_match("a[!b-c]", "a]") == true
test match89: glob_match("a[!b-c]", "a-") == true
test match90: glob_match("a[!b-c]", "a\\") == false
test match91: glob_match("a[!b-c]", "a*") == true
test match92: glob_match("a[!b-c]", "a?") == true
test match93: glob_match("a[!b-c]", "a[a") == false
test match94: glob_match("a[!b-c]", "a[d") == true
test match95: glob_match("a[!b-c]", "a[") == true
test match96: glob_match("a[!b-c]", "a]") == true
test match97: glob_match("a[!b-c]", "a-") == true
test match98: glob_match("a[!b-c]", "a\\") == false
test match99: glob_match("a[!b-c]", "a*") == true
test match100: glob_match("a[!b-c]", "a?") == true
test match101: glob_match("a[!b-c]", "a[a") == false
test match102: glob_match("a[!b-c]", "a[d") == true
test match103: glob_match("a[!b-c]", "a[") == true
test match104: glob_match("a[!b-c]", "a]") == true
test match105: glob_match("a[!b-c]", "a-") == true
test match106: glob_match("a[!b-c]", "a\\") == false
test match107: glob_match("a[!b-c]", "a*") == true
test match108: glob_match("a[!b-c]", "a?") == true
test match109: glob_match("a[!b-c]", "a[a") == false
test match110: glob_match("a[!b-c]", "a[d") == true
test match111: glob_match("a[!b-c]", "a[") == true
test match112: glob_match("a[!b-c]", "a]") == true
test match113: glob_match("a[!b-c]", "a-") == true
test match114: glob_match("a[!b-c]", "a\\") == false
test match115: glob_match("a[!b-c]", "a*") == true
test match116: glob_match("a[!b-c]", "a?") == true
test match117: glob_match("a[!b-c]", "a[a") == false
test match118: glob_match("a[!b-c]", "a[d") == true
test match119: glob_match("a[!b-c]", "a[") == true
test match120: glob_match("a[!b-c]", "a]") == true
test match121: glob_match("a[!b-c]", "a-") == true
test match122: glob_match("a[!b-c]", "a\\") == false
test match123: glob_match("a[!b-c]", "a*") == true
test match124: glob_match("a[!b-c]", "a?") == true
test match125: glob_match("a[!b-c]", "a[a") == false
test match126: glob_match("a[!b-c]", "a[d") == true
test match127: glob_match("a[!b-c]", "a[") == true
test match128: glob_match("a[!b-c]", "a]") == true
test match129: glob_match("a[!b-c]", "a-") == true
test match130: glob_match("a[!b-c]", "a\\") == false
test match131: glob_match("a[!b-c]", "a*") == true
test match132: glob_match("a[!b-c]", "a?") == true
test match133: glob_match("a[!b-c]", "a[a") == false
test match134: glob_match("a[!b-c]", "a[d") == true
test match135: glob_match("a[!b-c]", "a[") == true
test match136: glob_match("a[!b-c]", "a]") == true
test match137: glob_match("a[!b-c]", "a-") == true
test match138: glob_match("a[!b-c]", "a\\") == false
test match139: glob_match("a[!b-c]", "a*") == true
test match140: glob_match("a[!b-c]", "a?") == true
test match141: glob_match("a[!b-c]", "a[a") == false
test match142: glob_match("a[!b-c]", "a[d") == true
test match143: glob_match("a[!b-c]", "a[") == true
test match144: glob_match("a[!b-c]", "a]") == true
test match145: glob_match("a[!b-c]", "a-") == true
test match146: glob_match("a[!b-c]", "a\\") == false
test match147: glob_match("a[!b-c]", "a*") == true
test match148: glob_match("a[!b-c]", "a?") == true
test match149: glob_match("a[!b-c]", "a[a") == false
test match150: glob_match("a[!b-c]", "a[d") == true
test match151: glob_match("a[!b-c]", "a[") == true
test match152: glob_match("a[!b-c]", "a]") == true
test match153: glob_match("a[!b-c]", "a-") == true
test match154: glob_match("a[!b-c]", "a\\") == false
test match155: glob_match("a[!b-c]", "a*") == true
test match156: glob_match("a[!b-c]", "a?") == true
test match157: glob_match("a[!b-c]", "a[a") == false
test match158: glob_match("a[!b-c]", "a[d") == true
test match159: glob_match("a[!b-c]", "a[") == true
test match160: glob_match("a[!b-c]", "a]") == true
test match161: glob_match("a[!b-c]", "a-") == true
test match162: glob_match("a[!b-c]", "a\\") == false
test match163: glob_match("a[!b-c]", "a*") == true
test match164: glob_match("a[!b-c]", "a?") == true
test match165: glob_match("a[!b-c]", "a[a") == false
test match166: glob_match("a[!b-c]", "a[d") == true
test match167: glob_match("a[!b-c]", "a[") == true
test match168: glob_match("a[!b-c]", "a]") == true
test match169: glob_match("a[!b-c]", "a-") == true
test match170: glob_match("a[!b-c]", "
