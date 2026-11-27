// The same strict RFC 8259 JSON validator as rewrite_json.ax, but in the surface syntax.
// Compare the two: `{ }` blocks, `else if`, `return`, and char literals make the nesting
// visible and the parentheses impossible to lose. `check` warns when the core form gets this
// deep (W_DEEP_NESTING); this is the form it is nudging toward.
module rewrite_json

fn is_ws(c: Int) -> Bool { c == 32 || c == 9 || c == 10 || c == 13 }

fn ws(s: Str, i: Int) -> List<Int> {
    if i < s.len() && is_ws(s.code(i)) { ws(s, i + 1) } else { [i] }
}

fn hex_digit(c: Int) -> Int {
    if c >= 48 && c <= 57 { c - 48 }
    else if c >= 97 && c <= 102 { c - 97 + 10 }
    else if c >= 65 && c <= 70 { c - 65 + 10 }
    else { -1 }
}

fn hex4(s: Str, i: Int) -> List<Int> {
    if i + 4 > s.len() { return [] }
    let a = hex_digit(s.code(i))
    let b = hex_digit(s.code(i + 1))
    let c = hex_digit(s.code(i + 2))
    let d = hex_digit(s.code(i + 3))
    if a == -1 || b == -1 || c == -1 || d == -1 { [] }
    else { [(((a * 16 + b) * 16 + c) * 16 + d), i + 4] }
}

fn lit_match(s: Str, i: Int, lit: Str, k: Int) -> List<Int> {
    if k == lit.len() { [i] }
    else if i == s.len() || s.code(i) != lit.code(k) { [] }
    else { lit_match(s: s, i: i + 1, lit: lit, k: k + 1) }
}

fn literal(s: Str, i: Int, lit: Str) -> List<Int> { lit_match(s: s, i: i, lit: lit, k: 0) }

fn digits(s: Str, i: Int) -> List<Int> {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' { digits(s, i + 1) } else { [i] }
}

fn digits_plus(s: Str, i: Int) -> List<Int> {
    if i == s.len() || s[i] < '0' || s[i] > '9' { [] } else { digits(s, i + 1) }
}

fn digits_19(s: Str, i: Int) -> List<Int> {
    if i == s.len() || s[i] < '1' || s[i] > '9' { [] } else { digits(s, i + 1) }
}

fn number(s: Str, i: Int) -> List<Int> {
    let j = if i < s.len() && s[i] == '-' { i + 1 } else { i }
    let j2 = if j < s.len() && s[j] == '0' { [j + 1] } else { digits_19(s, j) }
    if j2.len() == 0 { return [] }
    let k = j2[0]
    let k2 = if k < s.len() && s[k] == '.' { digits_plus(s, k + 1) } else { [k] }
    if k2.len() == 0 { return [] }
    let m = k2[0]
    if m < s.len() && (s[m] == 'e' || s[m] == 'E') {
        let p = m + 1
        digits_plus(s, if p < s.len() && (s[p] == '+' || s[p] == '-') { p + 1 } else { p })
    } else { [m] }
}

fn string_body(s: Str, i: Int) -> List<Int> {
    if i == s.len() { [] }
    else if s[i] == '"' { [i + 1] }
    else if s[i] == '\\' { string_escape(s, i) }
    else if s.code(i) < 32 { [] }
    else { string_body(s, i + 1) }
}

fn string_escape(s: Str, i: Int) -> List<Int> {
    if i + 1 >= s.len() { [] }
    else {
        let c = s[i + 1]
        if c == '"' || c == '\\' || c == '/' || c == 'b' || c == 'f' || c == 'n' || c == 'r' || c == 't' { string_body(s, i + 2) }
        else if c == 'u' { unicode_escape(s, i + 2) }
        else { [] }
    }
}

fn unicode_escape(s: Str, i: Int) -> List<Int> {
    let h = hex4(s, i)
    if h.len() == 0 { return [] }
    let cp = h[0]
    let j = h[1]
    if cp >= 55296 && cp <= 56319 {
        if j + 2 <= s.len() && s[j] == '\\' && s[j + 1] == 'u' {
            let h2 = hex4(s, j + 2)
            if h2.len() == 0 { [] }
            else {
                let cp2 = h2[0]
                let j2 = h2[1]
                if cp2 >= 56320 && cp2 <= 57343 { string_body(s, j2) } else { [] }
            }
        } else { [] }
    }
    else if cp >= 56320 && cp <= 57343 { [] }
    else { string_body(s, j) }
}

fn string(s: Str, i: Int) -> List<Int> {
    if i == s.len() || s[i] != '"' { [] } else { string_body(s, i + 1) }
}

fn array_items(s: Str, i: Int) -> List<Int> {
    let v = value(s, ws(s, i)[0])
    if v.len() == 0 { return [] }
    let p = ws(s, v[0])[0]
    if p == s.len() { [] }
    else if s[p] == ',' { array_items(s, p + 1) }
    else if s[p] == ']' { [p + 1] }
    else { [] }
}

fn array(s: Str, i: Int) -> List<Int> {
    let p = ws(s, i + 1)[0]
    if p < s.len() && s[p] == ']' { [p + 1] } else { array_items(s, p) }
}

fn members(s: Str, i: Int) -> List<Int> {
    let k = string(s, ws(s, i)[0])
    if k.len() == 0 { return [] }
    let p = ws(s, k[0])[0]
    if p == s.len() || s[p] != ':' { return [] }
    let v = value(s, ws(s, p + 1)[0])
    if v.len() == 0 { return [] }
    let q = ws(s, v[0])[0]
    if q == s.len() { [] }
    else if s[q] == ',' { members(s, q + 1) }
    else if s[q] == '}' { [q + 1] }
    else { [] }
}

fn object(s: Str, i: Int) -> List<Int> {
    let p = ws(s, i + 1)[0]
    if p < s.len() && s[p] == '}' { [p + 1] } else { members(s, p) }
}

fn value(s: Str, i: Int) -> List<Int> {
    if i == s.len() { return [] }
    let c = s[i]
    if c == '"' { string(s, i) }
    else if c == '{' { object(s, i) }
    else if c == '[' { array(s, i) }
    else if (c >= '0' && c <= '9') || c == '-' { number(s, i) }
    else if c == 't' { literal(s: s, i: i, lit: "true") }
    else if c == 'f' { literal(s: s, i: i, lit: "false") }
    else if c == 'n' { literal(s: s, i: i, lit: "null") }
    else { [] }
}

fn json_valid(s: Str) -> Bool {
    let v = value(s, ws(s, 0)[0])
    v.len() == 1 && v[0] == s.len()
}

test empty: !json_valid("")
test null: json_valid("null")
test int: json_valid("123")
test neg: json_valid("-42")
test exp: json_valid("1e10")
test leading_zero: !json_valid("01")
test bare_plus: !json_valid("+1")
test str: json_valid("\"hello\"")
test arr: json_valid("[1,2,3]")
test obj: json_valid("{\"a\":1}")
test nested: json_valid("{\"a\":[1,{\"b\":null}]}")
test trailing: !json_valid("true false")
test bad_key: !json_valid("{1:2}")
test unclosed: !json_valid("[1,2")
test bad_literal: !json_valid("tru")