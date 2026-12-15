module solutions

fn glob_match(pattern: Str, text: Str) -> Bool {
    fn match_char_set(set: Str, c: Str) -> Bool {
        if set.len() == 0 { return false }
        let negated = set[0] == "!"
        let chars = if negated { set.slice(1, set.len()) } else { set }
        let matched = if chars.len() > 1 && chars[0] == "]" {
            chars.contains(c)
        } else {
            var i = 0
            while i < chars.len() {
                if i + 2 < chars.len() && chars[i + 1] == "-" {
                    if chars[i].code() <= c.code() && c.code() <= chars[i + 2].code() {
                        return true
                    }
                    i += 3
                } else {
                    if chars[i] == c {
                        return true
                    }
                    i += 1
                }
            }
            false
        }
        if negated { !matched } else { matched }
    }

    fn match_pattern(p: Str, t: Str) -> Bool {
        if p.len() == 0 { return t.len() == 0 }
        if t.len() == 0 { return p == "*" }
        match p[0] {
            "?" => match_pattern(p.slice(1, p.len()), t.slice(1, t.len())),
            "*" => match_pattern(p.slice(1, p.len()), t) || match_pattern(p, t.slice(1, t.len())),
            "[" => {
                let end = p.find("]")
                if end == None { return false }
                let set = p.slice(1, end.unwrap())
                if match_char_set(set, t[0]) {
                    match_pattern(p.slice(end.unwrap() + 1, p.len()), t.slice(1, t.len()))
                } else {
                    false
                }
            },
            "\\" => {
                if p.len() == 1 { return false }
                if p[1] == t[0] {
                    match_pattern(p.slice(2, p.len()), t.slice(1, t.len()))
                } else {
                    false
                }
            },
            _ => if p[0] == t[0] { match_pattern(p.slice(1, p.len()), t.slice(1, t.len())) } else { false }
        }
    }

    match_pattern(pattern, text)
}

test glob1: glob_match("*.rs", "main.rs") == true
test glob2: glob_match("[!a-c]?", "dx") == true
test glob3: glob_match("\\*x", "*x") == true
test glob4: glob_match("[]]", "]") == true
