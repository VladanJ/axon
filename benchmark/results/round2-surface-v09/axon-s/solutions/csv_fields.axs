fn csv_fields(line: Str) -> List<Str>
    ensures result.len() <= line.len() + 1
{
    var out: List<Str> = []
    let n = line.len()
    var i = 0
    var cur = ""
    // state 0: start of field, 1: unquoted, 2: in quotes, 3: after closing quote
    var state = 0
    while i < n {
        let c = line[i]
        if state == 0 || state == 1 {
            if c == "," {
                out.push(cur)
                cur = ""
                state = 0
            } else if c == "\"" {
                if state == 1 { return [] }
                state = 2
            } else {
                cur = cur + c
                state = 1
            }
        } else if state == 2 {
            if c == "\"" {
                if i + 1 < n && line[i + 1] == "\"" {
                    cur = cur + "\""
                    i += 1
                } else {
                    state = 3
                }
            } else {
                cur = cur + c
            }
        } else {
            if c == "," {
                out.push(cur)
                cur = ""
                state = 0
            } else {
                return []
            }
        }
        i += 1
    }
    if state == 2 { return [] }
    out.push(cur)
    out
}

test e1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test e2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test e3: csv_fields("") == [""]
test e4: csv_fields("a\"b") == []
test e5: csv_fields(",") == ["", ""] && csv_fields("\"\"") == [""] && csv_fields("\"a\"b") == [] && csv_fields("\"abc") == []
test e6: csv_fields(" a , b") == [" a ", " b"] && csv_fields("a,\"\"") == ["a", ""] && csv_fields("\"a\" ,b") == []
test e7: csv_fields("\"\"\"\"") == ["\""] && csv_fields("\"") == [] && csv_fields("a,") == ["a", ""]
test e8: csv_fields("abc") == ["abc"] && csv_fields(",,") == ["", "", ""] && csv_fields("\"a,b\"") == ["a,b"] && csv_fields("x,\"y") == []
