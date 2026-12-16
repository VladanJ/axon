module solutions

fn csv_fields(line: Str) -> List<Str> {
    var fields: List<Str> = []
    var i = 0
    while i <= line.len() {
        if i == line.len() {
            fields.push("")
            break
        }
        if line[i] == '"' {
            var j = i + 1
            var field = ""
            while j < line.len() {
                if line[j] == '"' {
                    if j + 1 < line.len() && line[j + 1] == '"' {
                        field += "\""
                        j += 2
                    } else {
                        if j + 1 < line.len() && line[j + 1] != ',' {
                            return []
                        }
                        fields.push(field)
                        i = j + 2
                        break
                    }
                } else {
                    field += line[j]
                    j += 1
                }
            }
            if j >= line.len() {
                return []
            }
        } else {
            var j = i
            while j < line.len() && line[j] != ',' {
                if line[j] == '"' {
                    return []
                }
                j += 1
            }
            fields.push(line.slice(i, j))
            i = j + 1
        }
    }
    fields
}

test csv1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test csv2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test csv3: csv_fields("") == [""]
test csv4: csv_fields("a\"b") == []
