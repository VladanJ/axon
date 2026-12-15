module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool {
    fn match_char(p: Str, t: Str) -> Bool {
        if p == "?" {
            t.len() == 1
        } else if p == "*" {
            true
        } else if p.starts_with("[") && p.ends_with("]") {
            let set = p.slice(1, p.len() - 1)
            let negated = set.starts_with("!")
            let set = if negated { set.slice(1, set.len()) } else { set }
            let mut i = 0
            let mut in_range = false
            while i < set.len() {
                if i + 2 < set.len() && set[i + 1] == '-' {
                    let start = set[i]
                    let end = set[i + 2]
                    if t.len() == 1 && t[0] >= start && t[0] <= end {
                        in_range = true
                        break
                    }
                    i += 3
                } else {
                    if t.len() == 1 && t[0] == set[i] {
                        in_range = true
                        break
                    }
                    i += 1
                }
            }
            if negated { !in_range } else { in_range }
        } else if p.starts_with("\\") {
            p.len() == 2 && p[1] == t[0]
        } else {
            p == t
        }
    }

    fn match_pattern(p: Str, t: Str) -> Bool {
        if p.len() == 0 {
            t.len() == 0
        } else if p[0] == '*' {
            match_pattern(p.slice(1, p.len()), t) || (t.len() > 0 && match_pattern(p, t.slice(1, t.len())))
        } else {
            t.len() > 0 && match_char(p.slice(0, 1), t.slice(0, 1)) && match_pattern(p.slice(1, p.len()), t.slice(1, t.len()))
        }
    }

    match_pattern(pattern, text)
}

test match1: glob_match("*.rs", "main.rs") == true
test match2: glob_match("[!a-c]?", "dx") == true
test match3: glob_match("\\*x", "*x") == true
test match4: glob_match("[]]", "]") == true
test match5: glob_match("[a-z]", "a") == true
test match6: glob_match("[a-z]", "z") == true
test match7: glob_match("[a-z]", "A") == false
test match8: glob_match("[!a-z]", "A") == true
test match9: glob_match("[!a-z]", "a") == false
test match10: glob_match("[a-z-]", "-") == true
test match11: glob_match("[a-z-]", "a") == true
test match12: glob_match("[a-z-]", "z") == true
test match13: glob_match("[a-z-]", "b") == true
test match14: glob_match("[a-z-]", "m") == true
test match15: glob_match("[a-z-]", "z") == true
test match16: glob_match("[a-z-]", "A") == false
test match17: glob_match("[a-z-]", "1") == false
test match18: glob_match("[a-z-]", "!") == false
test match19: glob_match("[a-z-]", "a-") == false
test match20: glob_match("[a-z-]", "-a") == false
test match21: glob_match("[a-z-]", "a-z") == false
test match22: glob_match("[a-z-]", "z-a") == false
test match23: glob_match("[a-z-]", "a-z-") == false
test match24: glob_match("[a-z-]", "-a-z-") == false
test match25: glob_match("[a-z-]", "a-z-a") == false
test match26: glob_match("[a-z-]", "a-z-z") == false
test match27: glob_match("[a-z-]", "a-z-a-z") == false
test match28: glob_match("[a-z-]", "a-z-a-z-") == false
test match29: glob_match("[a-z-]", "a-z-a-z-a") == false
test match30: glob_match("[a-z-]", "a-z-a-z-z") == false
test match31: glob_match("[a-z-]", "a-z-a-z-a-z") == false
test match32: glob_match("[a-z-]", "a-z-a-z-a-z-") == false
test match33: glob_match("[a-z-]", "a-z-a-z-a-z-a") == false
test match34: glob_match("[a-z-]", "a-z-a-z-a-z-z") == false
test match35: glob_match("[a-z-]", "a-z-a-z-a-z-a-z") == false
test match36: glob_match("[a-z-]", "a-z-a-z-a-z-a-z-") == false
test match37: glob_match("[a-z-]", "a-z-a-z-a-z-a-z-a") == false
test match38: glob_match("[a-z-]", "a-z-a-z-a-z-a-z-z") == false
test match39: glob_match("[a-z-]", "a-z-a-z-a-z-a-z-a-z") == false
test match40: glob_match("[a-z-]", "a-z-a-z-a-z-a-z-a
