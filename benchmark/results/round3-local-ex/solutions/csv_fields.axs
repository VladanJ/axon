module csv_fields

fn csv_fields(line: Str) -> List<Str>
{
    var fields: List<Str> = []
    var i = 0
    var in_quote = false
    var current_field: Str = ""

    while i < line.len() {
        let c = line[i]
        if c == '"' {
            if in_quote {
                if i + 1 < line.len() && line[i + 1] == '"' {
                    current_field = current_field + "\""
                    i += 1
                } else {
                    in_quote = false
                }
            } else {
                in_quote = true
            }
        } else if c == ',' && !in_quote {
            fields = fields.push(current_field)
            current_field = ""
        } else {
            current_field = current_field + c
        }
        i += 1
    }

    if in_quote {
        return []
    }

    fields = fields.push(current_field)
    fields
}

test simple: csv_fields("a,b,c") == ["a", "b", "c"]
test quoted: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test empty: csv_fields("") == [""]
test invalid_unquoted: csv_fields("a\"b") == []
test invalid_quoted: csv_fields("\"say \"\"hi\"\"\"") == ["say \"hi\""]
