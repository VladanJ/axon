module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool {
    let mut p = 0
    let mut t = 0

    while p < pattern.len() && t < text.len() {
        let pc = pattern[p]
        let tc = text[t]

        if pc == '*' {
            // Match any sequence of characters
            while p < pattern.len() && pattern[p] == '*' {
                p += 1
            }
            if p == pattern.len() {
                return true
            }
            while t < text.len() {
                if glob_match(pattern.slice(p, pattern.len()), text.slice(t, text.len())) {
                    return true
                }
                t += 1
            }
            return false
        } else if pc == '?' || pc == tc {
            // Match single character or '?'
            p += 1
            t += 1
        } else if pc == '[' {
            // Match character set
            let mut negated = false
            if p < pattern.len() && pattern[p] == '!' {
                negated = true
                p += 1
            }
            let mut matched = false
            while p < pattern.len() && pattern[p] != ']' {
                let setc = pattern[p]
                if setc == '-' && p + 1 < pattern.len() && pattern[p + 1] != ']' {
                    let start = pattern[p - 1]
                    let end = pattern[p + 1]
                    if (start <= tc && tc <= end) || (end <= tc && tc <= start) {
                        matched = true
                    }
                    p += 2
                } else if setc == tc {
                    matched = true
                } else {
                    p += 1
                }
            }
            if p == pattern.len() || pattern[p] != ']' {
                return false
            }
            p += 1
            if matched == negated {
                return false
            }
            t += 1
        } else if pc == '\\' {
            // Match escaped character
            if p + 1 < pattern.len() {
                p += 1
                if pattern[p] != tc {
                    return false
                }
            } else {
                return false
            }
            p += 1
            t += 1
        } else {
            // Match exact character
            if pc != tc {
                return false
            }
            p += 1
            t += 1
        }
    }

    p == pattern.len() && t == text.len()
}

test match1: glob_match("*.rs", "main.rs") == true
test match2: glob_match("[!a-c]?", "dx") == true
test match3: glob_match("\\*x", "*x") == true
test match4: glob_match("[]]", "]") == true
test match5: glob_match("a?c", "abc") == true
test match6: glob_match("a?c", "ab") == false
test match7: glob_match("a*b", "axxb") == true
test match8: glob_match("a*b", "a") == true
test match9: glob_match("a*b", "b") == false
test match10: glob_match("a\\*b", "a*b") == true
test match11: glob_match("a\\*b", "axb") == false
test match12: glob_match("a[bc]d", "abd") == true
test match13: glob_match("a[bc]d", "acd") == true
test match14: glob_match("a[!bc]d", "abd") == false
test match15: glob_match("a[!bc]d", "aad") == true
test match16: glob_match("a[-b]c", "a-c") == true
test match17: glob_match("a[-b]c", "a-b") == true
test match18: glob_match("a[-b]c", "ac") == true
test match19: glob_match("a[-b]c", "abc") == false
test match20: glob_match("a[!-b]c", "a-c") == false
test match21: glob_match("a[!-b]c", "a-b") == false
test match22: glob_match("a[!-b]c", "ac") == true
test match23: glob_match("a[!-b]c", "abc") == true
