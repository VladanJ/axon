module solutions

fn csv_fields(line: Str) -> List<Str>
{
    var fields: List<Str> = []
    var i = 0
    let n = line.len()
    
    while i < n {
        let start = i
        let quoted = line[i] == '"'
        
        if quoted {
            i += 1
            var field = ""
            
            while i < n {
                if line[i] == '"' {
                    if i + 1 < n && line[i + 1] == '"' {
                        field = field + "\""
                        i += 2
                    } else {
                        i += 1
                        break
                    }
                } else {
                    field = field + line[i]
                    i += 1
                }
            }
            
            if i >= n || line[i] != ',' {
                return []
            }
            
            fields = fields.push(field)
            i += 1
        } else {
            var field = ""
            
            while i < n && line[i] != ',' {
                if line[i] == '"' {
                    return []
                }
                field = field + line[i]
                i += 1
            }
            
            fields = fields.push(field)
            
            if i < n {
                i += 1
            }
        }
    }
    
    if fields.len() == 0 {
        fields = fields.push("")
    }
    
    fields
}

test basic: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test quoted: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test empty: csv_fields("") == [""]
test invalid: csv_fields("a\"b") == []
test single: csv_fields("a") == ["a"]
test multiple: csv_fields("a,b,c") == ["a", "b", "c"]
test trailing: csv_fields("a,b,") == ["a", "b", ""]
test leading: csv_fields(",a,b") == ["", "a", "b"]
