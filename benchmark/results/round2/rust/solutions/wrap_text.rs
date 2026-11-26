pub fn wrap_text(text: &str, width: i64) -> Vec<String> {
    let w = width.max(1) as usize;
    let mut out = Vec::new();
    let mut line: Vec<char> = Vec::new();
    for word in text.split(' ').filter(|s| !s.is_empty()) {
        let wc: Vec<char> = word.chars().collect();
        if (line.is_empty() && wc.len() <= w) || (!line.is_empty() && line.len() + 1 + wc.len() <= w) {
            if !line.is_empty() { line.push(' '); }
            line.extend(&wc);
        } else if wc.len() <= w {
            out.push(line.iter().collect());
            line = wc;
        } else {
            if !line.is_empty() { out.push(line.iter().collect()); }
            let chunks: Vec<&[char]> = wc.chunks(w).collect();
            for c in &chunks[..chunks.len() - 1] { out.push(c.iter().collect()); }
            line = chunks[chunks.len() - 1].to_vec();
        }
    }
    if !line.is_empty() { out.push(line.iter().collect()); }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(wrap_text("the quick brown fox", 10), vec!["the quick", "brown fox"]);
        assert_eq!(wrap_text("abcdefgh ij", 3), vec!["abc", "def", "gh", "ij"]);
        assert_eq!(wrap_text("  ", 5), Vec::<String>::new());
        assert_eq!(wrap_text("a b", 1), vec!["a", "b"]);
        assert_eq!(wrap_text("ab abcdef", 3), vec!["ab", "abc", "def"]);
        assert_eq!(wrap_text("éé\tx y", 4), vec!["éé\tx", "y"]);
    }
}
