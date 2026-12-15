module solutions

fn glob_match(pattern: Str, text: Str) -> Bool {
    let pattern_len = pattern.len()
    let text_len = text.len()
    var p_idx = 0
    var t_idx = 0
    var star_idx = -1
    var match_idx = 0
    
    while t_idx < text_len {
        if p_idx < pattern_len && (pattern[p_idx] == text[t_idx] || pattern[p_idx] == '?') {
            p_idx += 1
            t_idx += 1
        } else if p_idx < pattern_len && pattern[p_idx] == '*' {
            star_idx = p_idx
            match_idx = t_idx
            p_idx += 1
        } else if star_idx != -1 {
            p_idx = star_idx + 1
            t_idx = match_idx + 1
            match_idx += 1
        } else {
            return false
        }
    }
    
    while p_idx < pattern_len && pattern[p_idx] == '*' {
        p_idx += 1
    }
    
    p_idx == pattern_len
}

test basic: glob_match("*.rs", "main.rs") == true
test negated: glob_match("[!a-c]?", "dx") == true
test escaped: glob_match("\\*x", "*x") == true
test bracket: glob_match("[]]", "]") == true
test no_match: glob_match("a*b", "axx") == false
test empty_pattern: glob_match("", "") == true
test empty_text: glob_match("*", "") == true
