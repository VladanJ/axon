pub fn csv_fields(line: &str) -> Vec<String> {
    let chars: Vec<char> = line.chars().collect();
    let mut fields = Vec::new();
    let mut i = 0;
    loop {
        let mut field = String::new();
        if i < chars.len() && chars[i] == '"' {
            i += 1;
            loop {
                if i >= chars.len() {
                    return Vec::new();
                }
                if chars[i] == '"' {
                    if i + 1 < chars.len() && chars[i + 1] == '"' {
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
            if i < chars.len() && chars[i] != ',' {
                return Vec::new();
            }
        } else {
            while i < chars.len() && chars[i] != ',' {
                if chars[i] == '"' {
                    return Vec::new();
                }
                field.push(chars[i]);
                i += 1;
            }
        }
        fields.push(field);
        if i >= chars.len() {
            return fields;
        }
        i += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn v(xs: &[&str]) -> Vec<String> {
        xs.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn examples() {
        assert_eq!(csv_fields("a,\"b,c\",d"), v(&["a", "b,c", "d"]));
        assert_eq!(csv_fields("\"say \"\"hi\"\"\",x"), v(&["say \"hi\"", "x"]));
        assert_eq!(csv_fields(""), v(&[""]));
        assert_eq!(csv_fields("a\"b"), v(&[]));
    }

    #[test]
    fn edges() {
        assert_eq!(csv_fields(","), v(&["", ""]));
        assert_eq!(csv_fields("a,"), v(&["a", ""]));
        assert_eq!(csv_fields(",a"), v(&["", "a"]));
        assert_eq!(csv_fields("\"\""), v(&[""]));
        assert_eq!(csv_fields("\"\","), v(&["", ""]));
        assert_eq!(csv_fields("\"a\"b"), v(&[]));
        assert_eq!(csv_fields("\"a\" ,b"), v(&[]));
        assert_eq!(csv_fields("\"abc"), v(&[]));
        assert_eq!(csv_fields("\""), v(&[]));
        assert_eq!(csv_fields("\"a\"\""), v(&[]));
        assert_eq!(csv_fields(" a , b "), v(&[" a ", " b "]));
        assert_eq!(csv_fields("x,\"\"\"\""), v(&["x", "\""]));
        assert_eq!(csv_fields("é,\"ü,\""), v(&["é", "ü,"]));
        assert_eq!(csv_fields("ab\""), v(&[]));
    }

    fn encode(fields: &[String]) -> String {
        fields
            .iter()
            .map(|f| format!("\"{}\"", f.replace('"', "\"\"")))
            .collect::<Vec<_>>()
            .join(",")
    }

    proptest! {
        #[test]
        fn roundtrip(fields in proptest::collection::vec("[a-c,\" ]{0,5}", 1..5)) {
            prop_assert_eq!(csv_fields(&encode(&fields)), fields);
        }

        #[test]
        fn unquoted(fields in proptest::collection::vec("[a-c ]{0,5}", 1..5)) {
            prop_assert_eq!(csv_fields(&fields.join(",")), fields);
        }
    }
}
