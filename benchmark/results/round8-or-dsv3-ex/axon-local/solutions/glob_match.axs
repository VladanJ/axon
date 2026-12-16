module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool {
    fn match_char(c: Str, p: Str) -> Bool {
        if p.len() == 0 { false }
        else if p[0] == '?' { true }
        else if p[0] == '\\' { p.len() > 1 && p[1] == c }
        else { p[0] == c }
    }

    fn match_set(c: Str, set: Str) -> Bool {
        if set.len() == 0 { false }
        else {
            let negated = set[0] == '!'
            let set = if negated { set.slice(1, set.len()) } else { set }
            let mut matched = false
            let mut i = 0
            while i < set.len() {
                if i + 2 < set.len() && set[i + 1] == '-' {
                    matched = matched || (set[i] <= c && c <= set[i + 2])
                    i += 3
                } else {
                    matched = matched || set[i] == c
                    i += 1
                }
            }
            if negated { !matched } else { matched }
        }
    }

    fn match_pattern(pattern: Str, text: Str) -> Bool {
        if pattern.len() == 0 { text.len() == 0 }
        else if pattern[0] == '*' {
            match_pattern(pattern.slice(1, pattern.len()), text) ||
            (text.len() > 0 && match_pattern(pattern, text.slice(1, text.len())))
        }
        else if pattern[0] == '[' {
            let end = pattern.find("]")
            if end.is_none() { false }
            else {
                let end = end.unwrap()
                let set = pattern.slice(1, end)
                text.len() > 0 &&
                match_set(text[0], set) &&
                match_pattern(pattern.slice(end + 1, pattern.len()), text.slice(1, text.len()))
            }
        }
        else {
            text.len() > 0 &&
            match_char(text[0], pattern) &&
            match_pattern(pattern.slice(1, pattern.len()), text.slice(1, text.len()))
        }
    }

    match_pattern(pattern, text)
}

test star: glob_match("*.rs", "main.rs") == true
test negated_set: glob_match("[!a-c]?", "dx") == true
test escaped: glob_match("\\*x", "*x") == true
test literal_bracket: glob_match("[]]", "]") == true
