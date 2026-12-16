module solutions

fn glob_match(pattern: Str, text: Str) -> Bool {
    var p = 0
    var t = 0
    while p < pattern.len() && t < text.len() {
        if pattern[p] == '\\' {
            if p + 1 >= pattern.len() { return false }
            if pattern[p + 1] != text[t] { return false }
            p += 2
            t += 1
        } else if pattern[p] == '[' {
            let start = p
            p += 1
            if p >= pattern.len() { return false }
            let negated = pattern[p] == '!'
            if negated { p += 1 }
            if p >= pattern.len() { return false }
            let first_char = pattern[p]
            if first_char == ']' { p += 1 }
            var matched = false
            while p < pattern.len() && pattern[p] != ']' {
                if p + 2 < pattern.len() && pattern[p + 1] == '-' {
                    if text[t] >= pattern[p] && text[t] <= pattern[p + 2] {
                        matched = true
                    }
                    p += 3
                } else {
                    if text[t] == pattern[p] { matched = true }
                    p += 1
                }
            }
            if p >= pattern.len() { return false }
            if negated { matched = !matched }
            if !matched { return false }
            p += 1
            t += 1
        } else if pattern[p] == '*' {
            while p < pattern.len() && pattern[p] == '*' { p += 1 }
            if p >= pattern.len() { return true }
            while t < text.len() {
                if glob_match(pattern.slice(p, pattern.len()), text.slice(t, text.len())) {
                    return true
                }
                t += 1
            }
            return false
        } else if pattern[p] == '?' {
            p += 1
            t += 1
        } else {
            if pattern[p] != text[t] { return false }
            p += 1
            t += 1
        }
    }
    while p < pattern.len() && pattern[p] == '*' { p += 1 }
    p >= pattern.len() && t >= text.len()
}

test glob1: glob_match("*.rs", "main.rs") == true
test glob2: glob_match("[!a-c]?", "dx") == true
test glob3: glob_match("\\*x", "*x") == true
test glob4: glob_match("[]]", "]") == true
