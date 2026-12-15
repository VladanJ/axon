module csv_fields

fn csv_fields(line: Str) -> List<Str> {
    var fields: List<Str> = []
    var i = 0
    let len = line.len()
    while i < len {
        if line[i] == '"' {
            var field = ""
            i += 1
            while i < len {
                if line[i] == '"' {
                    if i + 1 < len && line[i + 1] == '"' {
                        field = field + "\""
                        i += 2
                    } else {
                        i += 1
                        break
                    }
                } else {
                    field = field + line[i].to_str()
                    i += 1
                }
            }
            fields = fields.push(field)
        } else {
            var field = ""
            while i < len && line[i] != ',' {
                field = field + line[i].to_str()
                i += 1
            }
            fields = fields.push(field)
        }
        if i < len && line[i] == ',' {
            i += 1
        }
    }
    if fields.len() == 0 {
        fields = fields.push("")
    }
    if i < len || (fields.len() > 1 && line[len - 1] == ',') {
        return []
    }
    fields
}

test simple: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test quoted: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test empty: csv_fields("") == [""]
test invalid: csv_fields("a\"b") == []
test trailing_comma: csv_fields("a,") == ["a", ""]
test double_quoted: csv_fields("\"a\",\"b\",\"c\"") == ["a", "b", "c"]
test empty_quoted: csv_fields("\"\",\"\",\"\"") == ["", "", ""]
test mixed: csv_fields("a,\"b\",c,\"d,e\",f") == ["a", "b", "c", "d,e", "f"]
test invalid_quoted: csv_fields("\"a,b") == []
test invalid_trailing: csv_fields("a,\"b\",") == []
