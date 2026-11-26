pub fn rle_encode(s: &str) -> String {
    let mut out = String::new();
    let mut chars = s.chars().peekable();
    while let Some(c) = chars.next() {
        let mut count = 1usize;
        while chars.peek() == Some(&c) {
            chars.next();
            count += 1;
        }
        out.push(c);
        out.push_str(&count.to_string());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert_eq!(rle_encode("aaabcc"), "a3b1c2");
        assert_eq!(rle_encode("11"), "12");
        assert_eq!(rle_encode(""), "");
        assert_eq!(rle_encode("éé"), "é2");
        assert_eq!(rle_encode("abab"), "a1b1a1b1");
        assert_eq!(rle_encode(&"z".repeat(12)), "z12");
    }

    proptest! {
        #[test]
        fn single_run(c in proptest::char::any(), n in 1usize..50) {
            let s: String = std::iter::repeat_n(c, n).collect();
            prop_assert_eq!(rle_encode(&s), format!("{c}{n}"));
        }

        #[test]
        fn concat_runs(runs in proptest::collection::vec(("[abc]", 1usize..15), 0..6)) {
            let mut s = String::new();
            let mut expected = String::new();
            let mut prev: Option<String> = None;
            let mut merged: Vec<(String, usize)> = Vec::new();
            for (c, n) in &runs {
                s.push_str(&c.repeat(*n));
                if prev.as_ref() == Some(c) {
                    merged.last_mut().unwrap().1 += n;
                } else {
                    merged.push((c.clone(), *n));
                }
                prev = Some(c.clone());
            }
            for (c, n) in merged { expected.push_str(&format!("{c}{n}")); }
            prop_assert_eq!(rle_encode(&s), expected);
        }
    }
}
