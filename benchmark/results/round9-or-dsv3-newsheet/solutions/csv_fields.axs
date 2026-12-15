module solutions

fn csv_fields(line: Str) -> List<Str> {
    var fields: List<Str> = []
    var i = 0
    var n = line.len()
    while i < n {
        if line[i] == '"' {
            var j = i + 1
            var field = ""
            while j < n {
                if line[j] == '"' {
                    if j + 1 < n && line[j + 1] == '"' {
                        field = field + "\""
                        j += 2
                    } else {
                        if j + 1 < n && line[j + 1] != ',' {
                            return []
                        }
                        fields = fields.push(field)
                        i = j + 2
                        break
                    }
                } else {
                    field = field + line[j]
                    j += 1
                }
            }
            if j >= n {
                return []
            }
        } else {
            var j = i
            while j < n && line[j] != ',' {
                if line[j] == '"' {
                    return []
                }
                j += 1
            }
            fields = fields.push(line.slice(i, j))
            i = j + 1
        }
    }
    if i == n && fields.len() == 0 {
        fields = fields.push("")
    }
    fields
}

test csv1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test csv2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test csv3: csv_fields("") == [""]
test csv4: csv_fields("a\"b") == []
