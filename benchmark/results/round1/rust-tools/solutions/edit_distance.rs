pub fn edit_distance(a: &str, b: &str) -> i64 {
    let a: Vec<char> = a.chars().collect();
    let b: Vec<char> = b.chars().collect();
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    for (i, ca) in a.iter().enumerate() {
        let mut cur = vec![i + 1; b.len() + 1];
        for (j, cb) in b.iter().enumerate() {
            let sub = prev[j] + usize::from(ca != cb);
            cur[j + 1] = sub.min(prev[j + 1] + 1).min(cur[j] + 1);
        }
        prev = cur;
    }
    prev[b.len()] as i64
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn reference(a: &[char], b: &[char]) -> i64 {
        if a.is_empty() {
            return b.len() as i64;
        }
        if b.is_empty() {
            return a.len() as i64;
        }
        let cost = i64::from(a[0] != b[0]);
        (reference(&a[1..], &b[1..]) + cost)
            .min(reference(&a[1..], b) + 1)
            .min(reference(a, &b[1..]) + 1)
    }

    #[test]
    fn examples() {
        assert_eq!(edit_distance("kitten", "sitting"), 3);
        assert_eq!(edit_distance("", "abc"), 3);
        assert_eq!(edit_distance("abc", ""), 3);
        assert_eq!(edit_distance("héllo", "hello"), 1);
        assert_eq!(edit_distance("same", "same"), 0);
        assert_eq!(edit_distance("", ""), 0);
        assert_eq!(edit_distance("ab", "ba"), 2);
        assert_eq!(edit_distance("abc", "xabc"), 1);
        assert_eq!(edit_distance("xabc", "abc"), 1);
    }

    proptest! {
        #[test]
        fn matches_reference(a in "[abé]{0,6}", b in "[abé]{0,6}") {
            let ac: Vec<char> = a.chars().collect();
            let bc: Vec<char> = b.chars().collect();
            prop_assert_eq!(edit_distance(&a, &b), reference(&ac, &bc));
        }
    }
}
