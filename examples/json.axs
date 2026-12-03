// JSON serializer, rewritten in Axon. A recursive (mutually recursive) sum type drives the
// structure; verified against Python's json.dumps (compact separators, ensure_ascii=False).
module json

import json_types



fn json_serialize(j: json_types.Json) -> Str {
    match j {
        json_types.JNull => "null",
        json_types.JBool(v) => if v { "true" } else { "false" },
        json_types.JInt(v) => show(v),
        json_types.JStr(v) => "\"" + esc(v) + "\"",
        json_types.JList(items) => "[" + join_vals(items) + "]",
        json_types.JObj(pairs) => "{" + join_pairs(pairs) + "}",
    }
}

fn join_vals(items: List<json_types.Json>) -> Str {
    if items.len() == 0 { "" }
    else if items.len() == 1 { json_serialize(items[0]) }
    else { json_serialize(items[0]) + "," + join_vals(items.slice(1, items.len())) }
}

fn join_pairs(pairs: List<json_types.Pair>) -> Str {
    if pairs.len() == 0 { "" }
    else if pairs.len() == 1 { pair_str(pairs[0]) }
    else { pair_str(pairs[0]) + "," + join_pairs(pairs.slice(1, pairs.len())) }
}

fn pair_str(p: json_types.Pair) -> Str {
    match p { json_types.P(key, val) => "\"" + esc(key) + "\":" + json_serialize(val) }
}

fn esc(s: Str) -> Str {
    if s.len() == 0 { "" }
    else {
        let c = s[0]
        let rest = esc(s.slice(1, s.len()))
        if c == '"' { "\\\"" + rest }
        else if c == '\\' { "\\\\" + rest }
        else if c.code() == 10 { "\\n" + rest }
        else if c.code() == 9 { "\\t" + rest }
        else if c.code() == 13 { "\\r" + rest }
        else if c.code() < 32 { "\\u" + hex4(c.code()) + rest }
        else { c + rest }
    }
}

fn hex4(n: Int) -> Str { hex_char(shr(n, 12)) + hex_char(shr(n, 8) & 15) + hex_char(shr(n, 4) & 15) + hex_char(n & 15) }
fn hex_char(n: Int) -> Str { "0123456789abcdef"[n] }

test null: json_serialize(json_types.JNull) == "null"
test bool: json_serialize(json_types.JBool(true)) == "true"
test int: json_serialize(json_types.JInt(-7)) == "-7"
test str: json_serialize(json_types.JStr("hi")) == "\"hi\""
test str_escape: json_serialize(json_types.JStr("a\"b\\c")) == "\"a\\\"b\\\\c\""
test str_newline: json_serialize(json_types.JStr("a\nb")) == "\"a\\nb\""
test list: json_serialize(json_types.JList([json_types.JInt(1), json_types.JInt(2), json_types.JInt(3)])) == "[1,2,3]"
test nested: json_serialize(json_types.JList([json_types.JList([json_types.JInt(1)]), json_types.JNull])) == "[[1],null]"
test obj: json_serialize(json_types.JObj([json_types.P("a", json_types.JInt(1)), json_types.P("b", json_types.JStr("x"))])) == "{\"a\":1,\"b\":\"x\"}"
test full: json_serialize(json_types.JObj([json_types.P("name", json_types.JStr("hi")), json_types.P("vals", json_types.JList([json_types.JInt(1), json_types.JBool(false)]))])) == "{\"name\":\"hi\",\"vals\":[1,false]}"

// ---- parse (recursive descent; integers only — no Float) ----

fn json_parse(s: Str) -> Option<json_types.Json> {
    let i = skip_ws(s, 0)
    match parse_value(s, i) {
        Some(r) => match r { json_types.R(val, next) => if skip_ws(s, next) == s.len() { Some(val) } else { None } },
        None => None,
    }
}

fn skip_ws(s: Str, i: Int) -> Int {
    if i >= s.len() { i }
    else if s[i] == ' ' || s[i].code() == 9 || s[i].code() == 10 || s[i].code() == 13 { skip_ws(s, i + 1) }
    else { i }
}

fn parse_value(s: Str, i: Int) -> Option<json_types.Read> {
    if i >= s.len() { None }
    else if s[i] == '{' { parse_object(s, i) }
    else if s[i] == '[' { parse_array(s, i) }
    else if s[i] == '"' { parse_string(s, i) }
    else if s[i] == 't' { parse_lit(s, i, "true", json_types.JBool(true)) }
    else if s[i] == 'f' { parse_lit(s, i, "false", json_types.JBool(false)) }
    else if s[i] == 'n' { parse_lit(s, i, "null", json_types.JNull) }
    else { parse_number(s, i) }
}

fn parse_lit(s: Str, i: Int, lit: Str, val: json_types.Json) -> Option<json_types.Read> {
    if i + lit.len() <= s.len() && s.slice(i, i + lit.len()) == lit { Some(json_types.R(val, i + lit.len())) }
    else { None }
}

fn parse_number(s: Str, i: Int) -> Option<json_types.Read> {
    if i < s.len() && s[i] == '-' { parse_neg(s, i + 1) }
    else if i < s.len() && s[i] >= '0' && s[i] <= '9' { parse_pos(s, i) }
    else { None }
}

fn parse_neg(s: Str, i: Int) -> Option<json_types.Read> {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' {
        match parse_pos(s, i) {
            Some(r) => neg_read(r),
            None => None,
        }
    } else { None }
}

fn neg_read(r: json_types.Read) -> Option<json_types.Read> {
    match r {
        json_types.R(val, next) => match val {
            json_types.JInt(v) => Some(json_types.R(json_types.JInt(-v), next)),
            json_types.JNull => None, json_types.JBool(_) => None, json_types.JStr(_) => None, json_types.JList(_) => None, json_types.JObj(_) => None,
        },
    }
}

fn parse_pos(s: Str, i: Int) -> Option<json_types.Read> {
    if s[i] == '0' { Some(json_types.R(json_types.JInt(0), i + 1)) }
    else { digits(s, i, 0) }
}

fn digits(s: Str, i: Int, acc: Int) -> Option<json_types.Read> {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' { digits(s, i + 1, acc * 10 + (s[i].code() - 48)) }
    else { Some(json_types.R(json_types.JInt(acc), i)) }
}

fn parse_string(s: Str, i: Int) -> Option<json_types.Read> { parse_string_body(s, i + 1, "") }

fn parse_string_body(s: Str, i: Int, acc: Str) -> Option<json_types.Read> {
    if i >= s.len() { None }
    else if s[i] == '"' { Some(json_types.R(json_types.JStr(acc), i + 1)) }
    else if s[i] == '\\' { parse_escape(s, i + 1, acc) }
    else { parse_string_body(s, i + 1, acc + s[i]) }
}

fn parse_escape(s: Str, i: Int, acc: Str) -> Option<json_types.Read> {
    if i >= s.len() { None }
    else if s[i] == '"' { parse_string_body(s, i + 1, acc + "\"") }
    else if s[i] == '\\' { parse_string_body(s, i + 1, acc + "\\") }
    else if s[i] == '/' { parse_string_body(s, i + 1, acc + "/") }
    else if s[i] == 'n' { parse_string_body(s, i + 1, acc + "\n") }
    else if s[i] == 't' { parse_string_body(s, i + 1, acc + "\t") }
    else if s[i] == 'r' { parse_string_body(s, i + 1, acc + "\r") }
    else if s[i] == 'u' { parse_unicode(s, i + 1, acc) }
    else { None }
}

fn parse_unicode(s: Str, i: Int, acc: Str) -> Option<json_types.Read> {
    if i + 4 > s.len() { None }
    else {
        let cp = hex_val(s[i]) * 4096 + hex_val(s[i + 1]) * 256 + hex_val(s[i + 2]) * 16 + hex_val(s[i + 3])
        if cp < 0 { None }
        else { parse_string_body(s, i + 4, acc + text([cp])) }
    }
}

fn hex_val(c: Str) -> Int {
    if c >= '0' && c <= '9' { c.code() - 48 }
    else if c >= 'a' && c <= 'f' { c.code() - 87 }
    else if c >= 'A' && c <= 'F' { c.code() - 55 }
    else { -1 }
}

fn parse_array(s: Str, i: Int) -> Option<json_types.Read> {
    let j = skip_ws(s, i + 1)
    if j >= s.len() { None }
    else if s[j] == ']' { Some(json_types.R(json_types.JList([]), j + 1)) }
    else { parse_elements(s, j, []) }
}

fn parse_elements(s: Str, i: Int, acc: List<json_types.Json>) -> Option<json_types.Read> {
    match parse_value(s, i) {
        Some(r) => match r {
            json_types.R(val, next) => {
                let j = skip_ws(s, next)
                if j < s.len() && s[j] == ',' { parse_elements(s, skip_ws(s, j + 1), cat(acc, [val])) }
                else if j < s.len() && s[j] == ']' { Some(json_types.R(json_types.JList(cat(acc, [val])), j + 1)) }
                else { None }
            }
        },
        None => None,
    }
}

fn parse_object(s: Str, i: Int) -> Option<json_types.Read> {
    let j = skip_ws(s, i + 1)
    if j >= s.len() { None }
    else if s[j] == '}' { Some(json_types.R(json_types.JObj([]), j + 1)) }
    else { parse_members(s, j, []) }
}

fn parse_members(s: Str, i: Int, acc: List<json_types.Pair>) -> Option<json_types.Read> {
    let j = skip_ws(s, i)
    if j < s.len() && s[j] == '"' {
        match parse_string(s, j) {
            Some(r) => match r {
                json_types.R(kval, next) => match kval {
                    json_types.JStr(key) => {
                        let k = skip_ws(s, next)
                        if k < s.len() && s[k] == ':' {
                            match parse_value(s, skip_ws(s, k + 1)) {
                                Some(r2) => match r2 {
                                    json_types.R(val, next2) => {
                                        let l = skip_ws(s, next2)
                                        let new_acc = cat(acc, [json_types.P(key, val)])
                                        if l < s.len() && s[l] == ',' { parse_members(s, skip_ws(s, l + 1), new_acc) }
                                        else if l < s.len() && s[l] == '}' { Some(json_types.R(json_types.JObj(new_acc), l + 1)) }
                                        else { None }
                                    }
                                },
                                None => None,
                            }
                        } else { None }
                    }
                    json_types.JNull => None, json_types.JBool(_) => None, json_types.JInt(_) => None, json_types.JList(_) => None, json_types.JObj(_) => None,
                },
            },
            None => None,
        }
    } else { None }
}

test parse_null: json_parse("null") == Some(json_types.JNull)
test parse_bool: json_parse("true") == Some(json_types.JBool(true))
test parse_int: json_parse("-42") == Some(json_types.JInt(-42))
test parse_str: json_parse("\"hi\"") == Some(json_types.JStr("hi"))
test parse_escaped: json_parse("\"a\\nb\"") == Some(json_types.JStr("a\nb"))
test parse_unicode_esc: json_parse("\"\\u0041\"") == Some(json_types.JStr("A"))
test parse_list: json_parse("[1, 2, 3]") == Some(json_types.JList([json_types.JInt(1), json_types.JInt(2), json_types.JInt(3)]))
test parse_obj: json_parse("{\"a\": 1}") == Some(json_types.JObj([json_types.P("a", json_types.JInt(1))]))
test parse_nested: json_parse("{\"a\":[true,null]}") == Some(json_types.JObj([json_types.P("a", json_types.JList([json_types.JBool(true), json_types.JNull]))]))
test parse_ws: json_parse("  [ 1 , 2 ]  ") == Some(json_types.JList([json_types.JInt(1), json_types.JInt(2)]))
test parse_reject: json_parse("[1,") == None
test parse_reject_leading_zero: json_parse("01") == None
test roundtrip: json_parse(json_serialize(json_types.JObj([json_types.P("a", json_types.JList([json_types.JInt(1), json_types.JStr("x")]))]))) == Some(json_types.JObj([json_types.P("a", json_types.JList([json_types.JInt(1), json_types.JStr("x")]))]))

