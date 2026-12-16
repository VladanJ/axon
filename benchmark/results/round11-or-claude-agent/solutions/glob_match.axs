module glob_match

fn glob_match(pattern: Str, text: Str) -> Bool
requires pattern.len() <= 12 && text.len() <= 16
{
    match_helper(pattern, 0, text, 0)
}

fn match_helper(pattern: Str, pi: Int, text: Str, ti: Int) -> Bool
requires pi >= 0 && pi <= pattern.len() && ti >= 0 && ti <= text.len()
requires pattern.len() <= 12 && text.len() <= 16
{
    if pi >= pattern.len() {
        return ti >= text.len()
    }
    
    let c = pattern[pi]
    
    if c == "\\" {
        if pi + 1 >= pattern.len() {
            return false
        }
        let next_char = pattern[pi + 1]
        if ti >= text.len() {
            return false
        }
        if text[ti] == next_char {
            return match_helper(pattern, pi + 2, text, ti + 1)
        } else {
            return false
        }
    } else if c == "?" {
        if ti >= text.len() {
            return false
        }
        return match_helper(pattern, pi + 1, text, ti + 1)
    } else if c == "*" {
        var i = ti
        while i <= text.len()
        invariant i >= ti && i <= text.len() + 1
        decreases text.len() - i + 1
        {
            if match_helper(pattern, pi + 1, text, i) {
                return true
            }
            i += 1
        }
        return false
    } else if c == "[" {
        match parse_bracket(pattern, pi) {
            Some(br) => {
                if ti >= text.len() {
                    return false
                }
                let ch = text[ti]
                if matches_bracket(ch, br) {
                    return match_helper(pattern, br.end_pos, text, ti + 1)
                } else {
                    return false
                }
            },
            None => return false,
        }
    } else {
        if ti >= text.len() {
            return false
        }
        if text[ti] == c {
            return match_helper(pattern, pi + 1, text, ti + 1)
        } else {
            return false
        }
    }
}

type BracketInfo {
    negated: Bool,
    chars: Str,
    end_pos: Int
}

fn parse_bracket(pattern: Str, start: Int) -> Option<BracketInfo>
requires start >= 0 && start < pattern.len()
requires pattern[start] == "["
requires pattern.len() <= 12
{
    var pos = start + 1
    if pos >= pattern.len() {
        return None
    }
    
    var negated = false
    if pattern[pos] == "!" {
        negated = true
        pos += 1
        if pos >= pattern.len() {
            return None
        }
    }
    
    var chars = ""
    if pattern[pos] == "]" {
        chars = chars + "]"
        pos += 1
    }
    
    while pos < pattern.len()
    invariant pos >= start + 1 && pos <= pattern.len()
    decreases pattern.len() - pos
    {
        if pattern[pos] == "]" {
            return Some(BracketInfo(negated: negated, chars: chars, end_pos: pos + 1))
        }
        chars = chars + pattern[pos]
        pos += 1
    }
    
    None
}

fn matches_bracket(ch: Str, br: BracketInfo) -> Bool
requires ch.len() == 1
{
    let found = char_in_set(ch, br.chars, 0)
    if br.negated { !found } else { found }
}

fn char_in_set(ch: Str, chars: Str, idx: Int) -> Bool
requires ch.len() == 1
requires idx >= 0 && idx <= chars.len()
requires chars.len() <= 12
{
    if idx >= chars.len() {
        return false
    }
    
    if idx + 2 < chars.len() && chars[idx + 1] == "-" {
        let start_code = chars[idx].code()
        let end_code = chars[idx + 2].code()
        let ch_code = ch.code()
        if ch_code >= start_code && ch_code <= end_code {
            return true
        }
        return char_in_set(ch, chars, idx + 3)
    } else {
        if ch == chars[idx] {
            return true
        }
        return char_in_set(ch, chars, idx + 1)
    }
}

test simple_match: glob_match("*.rs", "main.rs") == true
test negated_set: glob_match("[!a-c]?", "dx") == true
test escaped_star: glob_match("\\*x", "*x") == true
test bracket_literal: glob_match("[]]", "]") == true
test no_match: glob_match("*.rs", "main.py") == false
test question: glob_match("?at", "cat") == true
test star_empty: glob_match("a*b", "ab") == true
test invalid_bracket: glob_match("[abc", "a") == false
test trailing_backslash: glob_match("a\\", "a") == false
