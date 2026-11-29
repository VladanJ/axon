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
