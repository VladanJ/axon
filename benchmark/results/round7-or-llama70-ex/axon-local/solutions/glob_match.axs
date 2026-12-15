module solutions

fn glob_match(pattern: Str, text: Str) -> Bool
    requires pattern.len() <= 12 && text.len() <= 16
    ensures result == (match_pattern(pattern, text, 0, 0))
{
    match_pattern(pattern, text, 0, 0)
}

fn match_pattern(pattern: Str, text: Str, pattern_index: Int, text_index: Int) -> Bool
    requires pattern_index >= 0 && pattern_index <= pattern.len() &&
             text_index >= 0 && text_index <= text.len()
    ensures result == (match_pattern_rest(pattern, text, pattern_index, text_index))
{
    match_pattern_rest(pattern, text, pattern_index, text_index)
}

fn match_pattern_rest(pattern: Str, text: Str, pattern_index: Int, text_index: Int) -> Bool
    requires pattern_index >= 0 && pattern_index <= pattern.len() &&
             text_index >= 0 && text_index <= text.len()
{
    if pattern_index == pattern.len() {
        text_index == text.len()
    } else if pattern[pattern_index] == '?' {
        text_index < text.len() && match_pattern_rest(pattern, text, pattern_index + 1, text_index + 1)
    } else if pattern[pattern_index] == '*' {
        match_pattern_rest(pattern, text, pattern_index + 1, text_index) ||
        (text_index < text.len() && match_pattern_rest(pattern, text, pattern_index, text_index + 1))
    } else if pattern[pattern_index] == '[' {
        let set_start = pattern_index + 1
        let set_end = find_set_end(pattern, set_start)
        if set_end == -1 {
            false
        } else {
            let negated = pattern[set_start] == '!'
            let set = get_set(pattern, set_start + if negated { 1 } else { 0 }, set_end - 1)
            if text_index < text.len() && (if negated { !set.contains(text[text_index]) } else { set.contains(text[text_index]) }) {
                match_pattern_rest(pattern, text, set_end + 1, text_index + 1)
            } else {
                false
            }
        }
    } else if pattern[pattern_index] == '\\' {
        pattern_index + 1 < pattern.len() && text_index < text.len() && pattern[pattern_index + 1] == text[text_index] && match_pattern_rest(pattern, text, pattern_index + 2, text_index + 1)
    } else {
        text_index < text.len() && pattern[pattern_index] == text[text_index] && match_pattern_rest(pattern, text, pattern_index + 1, text_index + 1)
    }
}

fn find_set_end(pattern: Str, start: Int) -> Int
    requires start >= 0 && start < pattern.len()
{
    var i = start
    while i < pattern.len() {
        if pattern[i] == ']' && (i == start || pattern[i - 1] != '\\') {
            return i
        }
        i += 1
    }
    -1
}

fn get_set(pattern: Str, start: Int, end: Int) -> List<Str>
    requires start >= 0 && start <= end && end < pattern.len()
{
    var set = []
    var i = start
    while i <= end {
        if pattern[i] == '-' && i > start && i < end {
            let prev = pattern[i - 1]
            let next = pattern[i + 1]
            for c in prev.code()..next.code() {
                set = set.push(str_from_code(c))
            }
            i += 2
        } else {
            set = set.push(pattern.slice(i, i + 1))
            i += 1
        }
    }
    set
}

test glob_match1: glob_match("*.rs", "main.rs") == true
test glob_match2: glob_match("[!a-c]?", "dx") == true
test glob_match3: glob_match("\\*x", "*x") == true
test glob_match4: glob_match("[]]", "]") == true
