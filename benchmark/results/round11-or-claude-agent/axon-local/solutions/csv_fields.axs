module csv_fields

fn csv_fields(line: Str) -> List<Str>
{
    var fields: List<Str> = []
    var i = 0
    let n = line.len()
    
    while i <= n {
        if i == n {
            if fields.len() == 0 {
                fields.push("")
            }
            return fields
        }
        
        if line[i] == "\"" {
            i += 1
            var field = ""
            var closed = false
            while i < n {
                if line[i] == "\"" {
                    if i + 1 < n && line[i + 1] == "\"" {
                        field = field + "\""
                        i += 2
                    } else {
                        closed = true
                        i += 1
                        break
                    }
                } else {
                    field = field + line[i]
                    i += 1
                }
            }
            
            if !closed {
                return []
            }
            
            fields.push(field)
            
            if i < n {
                if line[i] == "," {
                    i += 1
                } else {
                    return []
                }
            }
        } else {
            var field = ""
            while i < n && line[i] != "," {
                if line[i] == "\"" {
                    return []
                }
                field = field + line[i]
                i += 1
            }
            fields.push(field)
            if i < n {
                i += 1
            }
        }
    }
    
    fields
}

test ex1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test ex2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test ex3: csv_fields("") == [""]
test ex4: csv_fields("a\"b") == []
test simple: csv_fields("a,b,c") == ["a", "b", "c"]
test quoted: csv_fields("\"a\",\"b\"") == ["a", "b"]
test unterminated: csv_fields("\"a") == []
test after_quote: csv_fields("\"a\"b") == []
