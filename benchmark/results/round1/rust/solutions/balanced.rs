pub fn balanced(s: &str) -> bool {
    let mut st = Vec::new();
    for c in s.chars() {
        match c {
            '(' | '[' | '{' => st.push(c),
            ')' | ']' | '}' => {
                let want = match c {
                    ')' => '(',
                    ']' => '[',
                    _ => '{',
                };
                if st.pop() != Some(want) {
                    return false;
                }
            }
            _ => {}
        }
    }
    st.is_empty()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert!(balanced("a(b[c]{d}e)f"));
        assert!(!balanced("(]"));
        assert!(balanced(""));
        assert!(!balanced("(()"));
        assert!(!balanced(")("));
        assert!(!balanced("([)]"));
    }
}
