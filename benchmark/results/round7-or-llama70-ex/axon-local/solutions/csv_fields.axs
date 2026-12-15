module solutions

fn csv_fields(line: Str) -> List<Str>
    ensures result.all(|s| s != "")
{
    var fields: List<Str> = []
    var i = 0
    while i < line.len()
        decreases line.len() - i
    {
        if line[i] == '"' {
            var j = i + 1
            while j < line.len() && (line[j] != '"' || line[j - 1] == '"')
                decreases line.len() - j
            {
                j += 1
            }
            if j == line.len() {
                return []
            }
            var field = line.slice(i + 1, j)
            field = field.replace("\"\"", "\"")
            fields.push(field)
            i = j + 2
            if i < line.len() && line[i] != ',' {
                return []
            }
            i += 1
        } else {
            var j = i
            while j < line.len() && line[j] != ',' && line[j] != '"'
                decreases line.len() - j
            {
                j += 1
            }
            fields.push(line.slice(i, j))
            i = j + 1
        }
    }
    fields
}

test csv_fields1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test csv_fields2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test csv_fields3: csv_fields("") == [""]
test csv_fields4: csv_fields("a\"b") == []
