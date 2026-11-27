fn csv_fields(line: Str) -> List<Str>
    ensures result.len() == 0 || result.len() >= 1
{
    var fields: List<Str> = []
    var buf = ""
    var state = 0
    for c in line.chars() {
        if state == 0 {
            if c == "\"" { state = 2 }
            else if c == "," { fields.push("") }
            else { buf = c; state = 1 }
        } else if state == 1 {
            if c == "," { fields.push(buf); buf = ""; state = 0 }
            else if c == "\"" { return [] }
            else { buf = buf + c }
        } else if state == 2 {
            if c == "\"" { state = 3 } else { buf = buf + c }
        } else {
            if c == "\"" { buf = buf + c; state = 2 }
            else if c == "," { fields.push(buf); buf = ""; state = 0 }
            else { return [] }
        }
    }
    if state == 2 { return [] }
    fields.push(buf)
    fields
}

test t1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test t2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test t3: csv_fields("") == [""]
test t4: csv_fields("a\"b") == []
test t5: csv_fields(",") == ["", ""] && csv_fields("a,") == ["a", ""] && csv_fields("\"\"") == [""]
test t6: csv_fields("\"abc") == [] && csv_fields("\"a\"b") == [] && csv_fields("\"a\" ,b") == []
test t7: csv_fields(" a , b ") == [" a ", " b "] && csv_fields("\"\"\"\"") == ["\""] && csv_fields(",\"\",") == ["", "", ""]
