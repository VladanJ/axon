pub fn rle_encode(s: &str) -> String {
    let mut out = String::new();
    let mut it = s.chars().peekable();
    while let Some(c) = it.next() {
        let mut n = 1;
        while it.peek() == Some(&c) {
            it.next();
            n += 1;
        }
        out.push(c);
        out.push_str(&n.to_string());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(rle_encode("aaabcc"), "a3b1c2");
        assert_eq!(rle_encode("11"), "12");
        assert_eq!(rle_encode(""), "");
        assert_eq!(rle_encode("éé"), "é2");
        assert_eq!(rle_encode(&"a".repeat(12)), "a12");
    }
}
