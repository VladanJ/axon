pub fn wrap_text(text: &str, width: i64) -> Vec<String> {
    let width = usize::try_from(width.max(1)).unwrap_or(usize::MAX);
    let mut out = Vec::new();
    let mut line: Vec<char> = Vec::new();
    for word in text.split(' ').filter(|w| !w.is_empty()) {
        let w: Vec<char> = word.chars().collect();
        if line.is_empty() && w.len() <= width {
            line = w;
        } else if !line.is_empty() && line.len() + 1 + w.len() <= width {
            line.push(' ');
            line.extend(w);
        } else if w.len() <= width {
            out.push(line.iter().collect());
            line = w;
        } else {
            if !line.is_empty() {
                out.push(line.iter().collect());
            }
            let mut chunks = w.chunks(width).peekable();
            line = Vec::new();
            while let Some(c) = chunks.next() {
                if chunks.peek().is_some() {
                    out.push(c.iter().collect());
                } else {
                    line = c.to_vec();
                }
            }
        }
    }
    if !line.is_empty() {
        out.push(line.iter().collect());
    }
    out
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
        assert_eq!(wrap_text("the quick brown fox", 10), v(&["the quick", "brown fox"]));
        assert_eq!(wrap_text("abcdefgh ij", 3), v(&["abc", "def", "gh", "ij"]));
        assert_eq!(wrap_text("  ", 5), v(&[]));
        assert_eq!(wrap_text("a b", 1), v(&["a", "b"]));
    }

    #[test]
    fn edges() {
        assert_eq!(wrap_text("", 3), v(&[]));
        assert_eq!(wrap_text("abc", 3), v(&["abc"]));
        assert_eq!(wrap_text("abcdef", 3), v(&["abc", "def"]));
        assert_eq!(wrap_text("ab abcdef g", 3), v(&["ab", "abc", "def", "g"]));
        assert_eq!(wrap_text("abcde f", 3), v(&["abc", "de", "f"]));
        assert_eq!(wrap_text("abcd ef", 4), v(&["abcd", "ef"]));
        assert_eq!(wrap_text("abcde f", 4), v(&["abcd", "e f"]));
        assert_eq!(wrap_text("  a   b  ", 3), v(&["a b"]));
        assert_eq!(wrap_text("a\tb c", 3), v(&["a\tb", "c"]));
        assert_eq!(wrap_text("héllo wörld", 5), v(&["héllo", "wörld"]));
        assert_eq!(wrap_text("aa bb", 5), v(&["aa bb"]));
        assert_eq!(wrap_text("aa bb", 4), v(&["aa", "bb"]));
        assert_eq!(wrap_text("a bcdefg", 3), v(&["a", "bcd", "efg"]));
        assert_eq!(wrap_text("abc", 1000), v(&["abc"]));
        assert_eq!(wrap_text("x\u{a0}y z", 3), v(&["x\u{a0}y", "z"]));
    }

    proptest! {
        #[test]
        fn props(text in "[ab é]{0,30}", width in 1i64..8) {
            let out = wrap_text(&text, width);
            for l in &out {
                prop_assert!(!l.is_empty());
                prop_assert!(l.chars().count() <= width as usize);
                prop_assert!(!l.starts_with(' ') && !l.ends_with(' ') && !l.contains("  "));
            }
            let a: String = out.concat().chars().filter(|&c| c != ' ').collect();
            let b: String = text.chars().filter(|&c| c != ' ').collect();
            prop_assert_eq!(a, b);
        }
    }
}
