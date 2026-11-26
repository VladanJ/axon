pub fn csv_fields(line: &str) -> Vec<String> {
    let chars: Vec<char> = line.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    let n = chars.len();
    loop {
        let mut field = String::new();
        if i < n && chars[i] == '"' {
            i += 1;
            loop {
                if i >= n {
                    return Vec::new();
                }
                if chars[i] == '"' {
                    if i + 1 < n && chars[i + 1] == '"' {
                        field.push('"');
                        i += 2;
                    } else {
                        i += 1;
                        break;
                    }
                } else {
                    field.push(chars[i]);
                    i += 1;
                }
            }
            if i < n && chars[i] != ',' {
                return Vec::new();
            }
        } else {
            while i < n && chars[i] != ',' {
                if chars[i] == '"' {
                    return Vec::new();
                }
                field.push(chars[i]);
                i += 1;
            }
        }
        out.push(field);
        if i >= n {
            return out;
        }
        i += 1; // comma
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn v(x: &[&str]) -> Vec<String> { x.iter().map(|s| s.to_string()).collect() }
    #[test]
    fn ex() {
        assert_eq!(csv_fields("a,\"b,c\",d"), v(&["a", "b,c", "d"]));
        assert_eq!(csv_fields("\"say \"\"hi\"\"\",x"), v(&["say \"hi\"", "x"]));
        assert_eq!(csv_fields(""), v(&[""]));
        assert_eq!(csv_fields("a\"b"), v(&[]));
        assert_eq!(csv_fields(","), v(&["", ""]));
        assert_eq!(csv_fields("a,"), v(&["a", ""]));
        assert_eq!(csv_fields("\"\""), v(&[""]));
        assert_eq!(csv_fields("\"a\"b"), v(&[]));
        assert_eq!(csv_fields("\"a"), v(&[]));
        assert_eq!(csv_fields("\""), v(&[]));
        assert_eq!(csv_fields("\"a\","), v(&["a", ""]));
    }
}
