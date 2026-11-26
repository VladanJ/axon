pub fn balanced(s: &str) -> bool {
    let mut stack = Vec::new();
    for c in s.chars() {
        match c {
            '(' | '[' | '{' => stack.push(c),
            ')' | ']' | '}' => {
                let open = match c {
                    ')' => '(',
                    ']' => '[',
                    _ => '{',
                };
                if stack.pop() != Some(open) {
                    return false;
                }
            }
            _ => {}
        }
    }
    stack.is_empty()
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn reference(s: &str) -> bool {
        let mut t: String = s.chars().filter(|c| "()[]{}".contains(*c)).collect();
        loop {
            let n = t.replace("()", "").replace("[]", "").replace("{}", "");
            if n == t {
                return t.is_empty();
            }
            t = n;
        }
    }

    #[test]
    fn examples() {
        assert!(balanced("a(b[c]{d}e)f"));
        assert!(!balanced("(]"));
        assert!(balanced(""));
        assert!(!balanced("(()"));
        assert!(!balanced("())"));
        assert!(!balanced(")("));
        assert!(!balanced("[}"));
        assert!(!balanced("{)"));
        assert!(!balanced("{]"));
        assert!(!balanced("(}"));
        assert!(balanced("{[()]}xyz"));
        assert!(!balanced("([)]"));
        assert!(!balanced("]"));
        assert!(!balanced("}"));
    }

    proptest! {
        #[test]
        fn matches_reference(s in "[()\\[\\]{}a ]{0,16}") {
            prop_assert_eq!(balanced(&s), reference(&s));
        }
    }
}
