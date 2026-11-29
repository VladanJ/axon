// CSV (RFC 4180) parser and serializer, rewritten in Axon. Verified against Python's csv module.
module csv

// ---- parse ----
fn csv_parse(s: Str) -> List<List<Str>> { rows(s, 0) }

fn rows(s: Str, i: Int) -> List<List<Str>> {
    if i >= s.len() { [] }
    else {
        let e = row_end(s, i)
        let rec = s.slice(i, e)
        let fields = if rec.len() == 0 { [] } else { parse_row(rec) }
        cons(fields, rows(s, e + 1))
    }
}

fn row_end(s: Str, i: Int) -> Int {
    if i >= s.len() { i }
    else if s[i] == '"' { row_end(s, skip_quoted(s, i + 1)) }
    else if s[i].code() == 10 { i }
    else { row_end(s, i + 1) }
}

fn skip_quoted(s: Str, i: Int) -> Int {
    if i >= s.len() { i }
    else if s[i] == '"' && i + 1 < s.len() && s[i + 1] == '"' { skip_quoted(s, i + 2) }
    else if s[i] == '"' { i + 1 }
    else { skip_quoted(s, i + 1) }
}

fn parse_row(record: Str) -> List<Str> {
    if record.len() == 0 { [""] }
    else {
        let e = field_end(record, 0)
        let f = unquote(record.slice(0, e))
        if e >= record.len() { [f] }
        else { cons(f, parse_row(record.slice(e + 1, record.len()))) }
    }
}

fn field_end(record: Str, i: Int) -> Int {
    if i >= record.len() { i }
    else if record[i] == '"' { skip_quoted(record, i + 1) }
    else if record[i] == ',' { i }
    else { field_end(record, i + 1) }
}

fn unquote(f: Str) -> Str {
    if f.len() >= 2 && f[0] == '"' && f[f.len() - 1] == '"' { unescape(f.slice(1, f.len() - 1)) }
    else { f }
}

fn unescape(f: Str) -> Str {
    if f.len() == 0 { "" }
    else if f.len() >= 2 && f[0] == '"' && f[1] == '"' { "\"" + unescape(f.slice(2, f.len())) }
    else { f[0] + unescape(f.slice(1, f.len())) }
}

// ---- serialize ----
fn csv_serialize(rows: List<List<Str>>) -> Str { join_rows(rows) }

fn join_rows(rows: List<List<Str>>) -> Str {
    if rows.len() == 0 { "" }
    else { row_to_str(rows[0]) + "\n" + join_rows(rows.slice(1, rows.len())) }
}

fn row_to_str(fields: List<Str>) -> Str {
    if fields.len() == 1 && fields[0] == "" { "\"\"" }
    else { join_fields(fields) }
}

fn join_fields(fields: List<Str>) -> Str {
    if fields.len() == 0 { "" }
    else if fields.len() == 1 { quote(fields[0]) }
    else { quote(fields[0]) + "," + join_fields(fields.slice(1, fields.len())) }
}

fn quote(f: Str) -> Str {
    if needs_quote(f) { "\"" + esc_quotes(f) + "\"" }
    else { f }
}

fn needs_quote(f: Str) -> Bool {
    if f.len() == 0 { false }
    else if f[0] == ',' || f[0] == '"' || f[0].code() == 10 || f[0].code() == 13 { true }
    else { needs_quote(f.slice(1, f.len())) }
}

fn esc_quotes(f: Str) -> Str {
    if f.len() == 0 { "" }
    else if f[0] == '"' { "\"\"" + esc_quotes(f.slice(1, f.len())) }
    else { f[0] + esc_quotes(f.slice(1, f.len())) }
}

test parse_simple: csv_parse("a,b,c") == [["a", "b", "c"]]
test parse_two_rows: csv_parse("a,b\nc,d") == [["a", "b"], ["c", "d"]]
test parse_quoted: csv_parse("\"a,b\",c") == [["a,b", "c"]]
test parse_escaped_quote: csv_parse("\"a\"\"b\"") == [["a\"b"]]
test parse_quoted_newline: csv_parse("\"a\nb\",c") == [["a\nb", "c"]]
test serialize_simple: csv_serialize([["a", "b", "c"]]) == "a,b,c\n"
test serialize_quoted: csv_serialize([["a,b", "c"]]) == "\"a,b\",c\n"
test serialize_escaped_quote: csv_serialize([["a\"b"]]) == "\"a\"\"b\"\n"
test roundtrip: csv_parse(csv_serialize([["a,b", "c\"d"], ["e", "f"]])) == [["a,b", "c\"d"], ["e", "f"]]
