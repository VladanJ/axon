module csv_fields

fn csv_fields(line: Str) -> List<Str>
{
    let mut fields: List<Str> = []
    let mut current_field: Str = ""
    let mut in_quotes: Bool = false
    let mut i: Int = 0

    while i < line.len() invariant i >= 0 && i <= line.len() decreases line.len() - i
    {
        let c: Str = line[i]

        if in_quotes
        {
            if c == "\"" && i + 1 < line.len() && line[i + 1] == "\""
            {
                current_field = current_field + "\""
                i = i + 1
            }
            else if c == "\""
            {
                in_quotes = false
                fields = fields.push(current_field)
                current_field = ""
            }
            else
            {
                current_field = current_field + c
            }
        }
        else
        {
            if c == ","
            {
                fields = fields.push(current_field)
                current_field = ""
            }
            else if c == "\""
            {
                in_quotes = true
            }
            else
            {
                current_field = current_field + c
            }
        }

        i = i + 1
    }

    if in_quotes || current_field == ""
    {
        []
    }
    else
    {
        fields.push(current_field)
    }
}
