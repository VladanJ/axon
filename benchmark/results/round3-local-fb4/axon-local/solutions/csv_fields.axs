fn csv_fields(line: Str) -> List<Str> {
    var fields: List<Str> = []
    var current_field: Str = ""
    var in_quotes: Bool = false
    var i: Int = 0

    while i < line.len() invariant i >= 0 && i <= line.len() decreases line.len() - i {
        let c: Str = line[i]
        if in_quotes {
            if c == "\"" {
                if i + 1 < line.len() && line[i + 1] == "\"" {
                    current_field = current_field + "\""
                    i = i + 1
                } else {
                    in_quotes = false
                }
            } else {
                current_field = current_field + c
            }
        } else {
            if c == "\"" {
                in_quotes = true
            } else if c == "," {
                fields = fields.push(current_field)
                current_field = ""
            } else {
                current_field = current_field + c
            }
        }
        i = i + 1
    }

    if in_quotes {
        return []
    }

    fields = fields.push(current_field)
    fields
}
