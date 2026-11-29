// JSON serializer, rewritten in Axon. A recursive (mutually recursive) sum type drives the
// structure; verified against Python's json.dumps (compact separators, ensure_ascii=False).
module json

type Json = JNull | JBool(v: Bool) | JInt(v: Int) | JStr(v: Str) | JList(items: List<Json>) | JObj(pairs: List<Pair>)
type Pair = P(key: Str, val: Json)

fn json_serialize(j: Json) -> Str {
    match j {
        JNull => "null",
        JBool(v) => if v { "true" } else { "false" },
        JInt(v) => show(v),
        JStr(v) => "\"" + esc(v) + "\"",
        JList(items) => "[" + join_vals(items) + "]",
        JObj(pairs) => "{" + join_pairs(pairs) + "}",
    }
}

fn join_vals(items: List<Json>) -> Str {
    if items.len() == 0 { "" }
    else if items.len() == 1 { json_serialize(items[0]) }
    else { json_serialize(items[0]) + "," + join_vals(items.slice(1, items.len())) }
}

fn join_pairs(pairs: List<Pair>) -> Str {
    if pairs.len() == 0 { "" }
    else if pairs.len() == 1 { pair_str(pairs[0]) }
    else { pair_str(pairs[0]) + "," + join_pairs(pairs.slice(1, pairs.len())) }
}

fn pair_str(p: Pair) -> Str {
    match p { P(key, val) => "\"" + esc(key) + "\":" + json_serialize(val) }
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

test null: json_serialize(JNull) == "null"
test bool: json_serialize(JBool(true)) == "true"
test int: json_serialize(JInt(-7)) == "-7"
test str: json_serialize(JStr("hi")) == "\"hi\""
test str_escape: json_serialize(JStr("a\"b\\c")) == "\"a\\\"b\\\\c\""
test str_newline: json_serialize(JStr("a\nb")) == "\"a\\nb\""
test list: json_serialize(JList([JInt(1), JInt(2), JInt(3)])) == "[1,2,3]"
test nested: json_serialize(JList([JList([JInt(1)]), JNull])) == "[[1],null]"
test obj: json_serialize(JObj([P("a", JInt(1)), P("b", JStr("x"))])) == "{\"a\":1,\"b\":\"x\"}"
test full: json_serialize(JObj([P("name", JStr("hi")), P("vals", JList([JInt(1), JBool(false)]))])) == "{\"name\":\"hi\",\"vals\":[1,false]}"

// ---- parse (recursive descent; integers only — no Float) ----
type Read = R(val: Json, next: Int)

fn json_parse(s: Str) -> Option<Json> {
    let i = skip_ws(s, 0)
    match parse_value(s, i) {
        Some(r) => match r { R(val, next) => if skip_ws(s, next) == s.len() { Some(val) } else { None } },
        None => None,
    }
}

fn skip_ws(s: Str, i: Int) -> Int {
    if i >= s.len() { i }
    else if s[i] == ' ' || s[i].code() == 9 || s[i].code() == 10 || s[i].code() == 13 { skip_ws(s, i + 1) }
    else { i }
}

fn parse_value(s: Str, i: Int) -> Option<Read> {
    if i >= s.len() { None }
    else if s[i] == '{' { parse_object(s, i) }
    else if s[i] == '[' { parse_array(s, i) }
    else if s[i] == '"' { parse_string(s, i) }
    else if s[i] == 't' { parse_lit(s, i, "true", JBool(true)) }
    else if s[i] == 'f' { parse_lit(s, i, "false", JBool(false)) }
    else if s[i] == 'n' { parse_lit(s, i, "null", JNull) }
    else { parse_number(s, i) }
}

fn parse_lit(s: Str, i: Int, lit: Str, val: Json) -> Option<Read> {
    if i + lit.len() <= s.len() && s.slice(i, i + lit.len()) == lit { Some(R(val, i + lit.len())) }
    else { None }
}

fn parse_number(s: Str, i: Int) -> Option<Read> {
    if i < s.len() && s[i] == '-' { parse_neg(s, i + 1) }
    else if i < s.len() && s[i] >= '0' && s[i] <= '9' { parse_pos(s, i) }
    else { None }
}

fn parse_neg(s: Str, i: Int) -> Option<Read> {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' {
        match parse_pos(s, i) {
            Some(r) => neg_read(r),
            None => None,
        }
    } else { None }
}

fn neg_read(r: Read) -> Option<Read> {
    match r {
        R(val, next) => match val {
            JInt(v) => Some(R(JInt(-v), next)),
            JNull => None, JBool(_) => None, JStr(_) => None, JList(_) => None, JObj(_) => None,
        },
    }
}

fn parse_pos(s: Str, i: Int) -> Option<Read> {
    if s[i] == '0' { Some(R(JInt(0), i + 1)) }
    else { digits(s, i, 0) }
}

fn digits(s: Str, i: Int, acc: Int) -> Option<Read> {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' { digits(s, i + 1, acc * 10 + (s[i].code() - 48)) }
    else { Some(R(JInt(acc), i)) }
}

fn parse_string(s: Str, i: Int) -> Option<Read> { parse_string_body(s, i + 1, "") }

fn parse_string_body(s: Str, i: Int, acc: Str) -> Option<Read> {
    if i >= s.len() { None }
    else if s[i] == '"' { Some(R(JStr(acc), i + 1)) }
    else if s[i] == '\\' { parse_escape(s, i + 1, acc) }
    else { parse_string_body(s, i + 1, acc + s[i]) }
}

fn parse_escape(s: Str, i: Int, acc: Str) -> Option<Read> {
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

fn parse_unicode(s: Str, i: Int, acc: Str) -> Option<Read> {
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

fn parse_array(s: Str, i: Int) -> Option<Read> {
    let j = skip_ws(s, i + 1)
    if j >= s.len() { None }
    else if s[j] == ']' { Some(R(JList([]), j + 1)) }
    else { parse_elements(s, j, []) }
}

fn parse_elements(s: Str, i: Int, acc: List<Json>) -> Option<Read> {
    match parse_value(s, i) {
        Some(r) => match r {
            R(val, next) => {
                let j = skip_ws(s, next)
                if j < s.len() && s[j] == ',' { parse_elements(s, skip_ws(s, j + 1), cat(acc, [val])) }
                else if j < s.len() && s[j] == ']' { Some(R(JList(cat(acc, [val])), j + 1)) }
                else { None }
            }
        },
        None => None,
    }
}

fn parse_object(s: Str, i: Int) -> Option<Read> {
    let j = skip_ws(s, i + 1)
    if j >= s.len() { None }
    else if s[j] == '}' { Some(R(JObj([]), j + 1)) }
    else { parse_members(s, j, []) }
}

fn parse_members(s: Str, i: Int, acc: List<Pair>) -> Option<Read> {
    let j = skip_ws(s, i)
    if j < s.len() && s[j] == '"' {
        match parse_string(s, j) {
            Some(r) => match r {
                R(kval, next) => match kval {
                    JStr(key) => {
                        let k = skip_ws(s, next)
                        if k < s.len() && s[k] == ':' {
                            match parse_value(s, skip_ws(s, k + 1)) {
                                Some(r2) => match r2 {
                                    R(val, next2) => {
                                        let l = skip_ws(s, next2)
                                        let new_acc = cat(acc, [P(key, val)])
                                        if l < s.len() && s[l] == ',' { parse_members(s, skip_ws(s, l + 1), new_acc) }
                                        else if l < s.len() && s[l] == '}' { Some(R(JObj(new_acc), l + 1)) }
                                        else { None }
                                    }
                                },
                                None => None,
                            }
                        } else { None }
                    }
                    JNull => None, JBool(_) => None, JInt(_) => None, JList(_) => None, JObj(_) => None,
                },
            },
            None => None,
        }
    } else { None }
}

test parse_null: json_parse("null") == Some(JNull)
test parse_bool: json_parse("true") == Some(JBool(true))
test parse_int: json_parse("-42") == Some(JInt(-42))
test parse_str: json_parse("\"hi\"") == Some(JStr("hi"))
test parse_escaped: json_parse("\"a\\nb\"") == Some(JStr("a\nb"))
test parse_unicode_esc: json_parse("\"\\u0041\"") == Some(JStr("A"))
test parse_list: json_parse("[1, 2, 3]") == Some(JList([JInt(1), JInt(2), JInt(3)]))
test parse_obj: json_parse("{\"a\": 1}") == Some(JObj([P("a", JInt(1))]))
test parse_nested: json_parse("{\"a\":[true,null]}") == Some(JObj([P("a", JList([JBool(true), JNull]))]))
test parse_ws: json_parse("  [ 1 , 2 ]  ") == Some(JList([JInt(1), JInt(2)]))
test parse_reject: json_parse("[1,") == None
test parse_reject_leading_zero: json_parse("01") == None
test roundtrip: json_parse(json_serialize(JObj([P("a", JList([JInt(1), JStr("x")]))]))) == Some(JObj([P("a", JList([JInt(1), JStr("x")]))]))

