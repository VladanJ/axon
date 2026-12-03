module csv_fields

fn csv_fields(line: Str) -> List<Str>
ensures result.len() <= line.len() + 1
{
    let n = line.len()
    var out: List<Str> = []
    var i = 0
    while i <= n decreases n + 1 - i {
        var field = ""
        if i < n && line[i] == "\"" {
            var j = i + 1
            var closed = false
            while j < n && !closed decreases n - j {
                let c = line[j]
                if c == "\"" {
                    if j + 1 < n && line[j + 1] == "\"" {
                        field = field + "\""
                        j = j + 2
                    } else {
                        closed = true
                        j = j + 1
                    }
                } else {
                    field = field + c
                    j = j + 1
                }
            }
            if !closed {
                return []
            }
            out = out.push(field)
            if j == n {
                i = n + 1
            } else if line[j] == "," {
                i = j + 1
            } else {
                return []
            }
        } else {
            var j = i
            var stop = false
            while j < n && !stop decreases n - j {
                let c = line[j]
                if c == "," {
                    stop = true
                } else if c == "\"" {
                    return []
                } else {
                    field = field + c
                    j = j + 1
                }
            }
            out = out.push(field)
            if j >= n {
                i = n + 1
            } else {
                i = j + 1
            }
        }
    }
    out
}

test ex1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test ex2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test ex3: csv_fields("") == [""]
test ex4: csv_fields("a\"b") == []
test ex5: csv_fields("a,") == ["a", ""]
test ex6: csv_fields(",") == ["", ""]
test ex7: csv_fields("\"abc") == []
test ex8: csv_fields("\"a\"b,c") == []
test ex9: csv_fields("\"\"") == [""]
test ex10: csv_fields(" a , b ") == [" a ", " b "]
test ex11: csv_fields("\"a\",") == ["a", ""]
test ex12: csv_fields("\"") == []
