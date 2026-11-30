// A backtracking regular-expression matcher (v0.55), the classic Kernighan–Pike approach adapted
// to Axon. Subset: literals, '.' (any char), '*' '+' '?' quantifiers (also after '[...]' classes),
// '[...]' with ranges and ^ negation, '^' and '$' anchors. regex_match is full-match (like
// re.fullmatch); verified against Python's re.
module regex

fn regex_match(p: Str, s: Str) -> Bool {
    if p.len() > 0 && p[0] == '^' { match_here(p.slice(1, p.len()), s) }
    else { match_here(p, s) }
}

fn match_here(p: Str, s: Str) -> Bool {
    if p.len() == 0 { s.len() == 0 }
    else if p.len() == 1 && p[0] == '$' { s.len() == 0 }
    else if p[0] == '[' { match_class_atom(p, s) }
    else if p.len() >= 2 && p[1] == '*' { star(p[0], p.slice(2, p.len()), s) }
    else if p.len() >= 2 && p[1] == '+' { plus(p[0], p.slice(2, p.len()), s) }
    else if p.len() >= 2 && p[1] == '?' { opt(p[0], p.slice(2, p.len()), s) }
    else if s.len() > 0 && char_match(p[0], s[0]) { match_here(p.slice(1, p.len()), s.slice(1, s.len())) }
    else { false }
}

fn char_match(pc: Str, sc: Str) -> Bool { pc == "." || pc == sc }

// c* rest
fn star(c: Str, rest: Str, s: Str) -> Bool {
    if match_here(rest, s) { true }
    else if s.len() > 0 && char_match(c, s[0]) { star(c, rest, s.slice(1, s.len())) }
    else { false }
}

fn plus(c: Str, rest: Str, s: Str) -> Bool {
    s.len() > 0 && char_match(c, s[0]) && star(c, rest, s.slice(1, s.len()))
}

fn opt(c: Str, rest: Str, s: Str) -> Bool {
    match_here(rest, s) || (s.len() > 0 && char_match(c, s[0]) && match_here(rest, s.slice(1, s.len())))
}

// p starts with '['; match the class, then any quantifier after the ']'
fn match_class_atom(p: Str, s: Str) -> Bool {
    let close = class_end(p, 1)
    if close + 1 < p.len() && p[close + 1] == '*' {
        class_star(p, close, p.slice(close + 2, p.len()), s)
    }
    else if close + 1 < p.len() && p[close + 1] == '+' {
        s.len() > 0 && class_matches(p, close, s[0]) && class_star(p, close, p.slice(close + 2, p.len()), s.slice(1, s.len()))
    }
    else if close + 1 < p.len() && p[close + 1] == '?' {
        match_here(p.slice(close + 2, p.len()), s) ||
        (s.len() > 0 && class_matches(p, close, s[0]) && match_here(p.slice(close + 2, p.len()), s.slice(1, s.len())))
    }
    else {
        s.len() > 0 && class_matches(p, close, s[0]) && match_here(p.slice(close + 1, p.len()), s.slice(1, s.len()))
    }
}

fn class_matches(p: Str, close: Int, c: Str) -> Bool {
    let neg = p.len() >= 2 && p[1] == '^'
    let start = if neg { 2 } else { 1 }
    if neg { !class_contains(p, start, close, c) }
    else { class_contains(p, start, close, c) }
}

fn class_star(p: Str, close: Int, rest: Str, s: Str) -> Bool {
    if match_here(rest, s) { true }
    else if s.len() > 0 && class_matches(p, close, s[0]) { class_star(p, close, rest, s.slice(1, s.len())) }
    else { false }
}

fn class_end(p: Str, i: Int) -> Int {
    if i >= p.len() || p[i] == ']' { i }
    else { class_end(p, i + 1) }
}

fn class_contains(p: Str, i: Int, end: Int, c: Str) -> Bool {
    if i >= end { false }
    else if i + 2 < end && p[i + 1] == '-' { (c >= p[i] && c <= p[i + 2]) || class_contains(p, i + 3, end, c) }
    else { c == p[i] || class_contains(p, i + 1, end, c) }
}

test lit: regex_match("abc", "abc") == true
test lit_no: regex_match("abc", "abd") == false
test any: regex_match("a.c", "abc") == true
test star: regex_match("a*", "aaa") == true
test star_empty: regex_match("a*", "") == true
test plus: regex_match("a+", "aaa") == true
test plus_empty: regex_match("a+", "") == false
test opt: regex_match("colou?r", "color") == true
test opt2: regex_match("colou?r", "colour") == true
test class: regex_match("[abc]+", "cab") == true
test class_neg: regex_match("[^abc]+", "xyz") == true
test class_range: regex_match("[a-z]+", "hello") == true
test class_plus_no: regex_match("[a-z]+", "hello!") == false
test anchor: regex_match("^a.b$", "axb") == true
test anchor_no: regex_match("^a.b$", "axbc") == false
test fullmatch: regex_match("ab", "abc") == false
test class_then_lit: regex_match("[xyz]d", "xd") == true
test class_then_lit_no: regex_match("[xyz]d", "x4") == false
