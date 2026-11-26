pub fn next_permutation(xs: &[i64]) -> Vec<i64> {
    let mut v = xs.to_vec();
    let n = v.len();
    if n < 2 {
        return v;
    }
    let mut i = n - 1;
    while i > 0 && v[i - 1] >= v[i] {
        i -= 1;
    }
    if i == 0 {
        v.reverse();
        return v;
    }
    let mut j = n - 1;
    while v[j] <= v[i - 1] {
        j -= 1;
    }
    v.swap(i - 1, j);
    v[i..].reverse();
    v
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn all_perms(xs: &[i64]) -> Vec<Vec<i64>> {
        if xs.is_empty() {
            return vec![vec![]];
        }
        let mut out = Vec::new();
        for i in 0..xs.len() {
            let mut rest = xs.to_vec();
            let x = rest.remove(i);
            for mut p in all_perms(&rest) {
                p.insert(0, x);
                out.push(p);
            }
        }
        out.sort();
        out.dedup();
        out
    }

    #[test]
    fn examples() {
        assert_eq!(next_permutation(&[1, 2, 3]), vec![1, 3, 2]);
        assert_eq!(next_permutation(&[3, 2, 1]), vec![1, 2, 3]);
        assert_eq!(next_permutation(&[1, 1, 5]), vec![1, 5, 1]);
        assert_eq!(next_permutation(&[1, 1, 2]), vec![1, 2, 1]);
        assert_eq!(next_permutation(&[]), Vec::<i64>::new());
        assert_eq!(next_permutation(&[4]), vec![4]);
        assert_eq!(next_permutation(&[2, 2]), vec![2, 2]);
        assert_eq!(next_permutation(&[1, 3, 2]), vec![2, 1, 3]);
    }

    proptest! {
        #[test]
        fn matches_reference(xs in proptest::collection::vec(0i64..4, 0..6)) {
            let perms = all_perms(&xs);
            let idx = perms.iter().position(|p| *p == xs).unwrap();
            let expected = perms[(idx + 1) % perms.len()].clone();
            prop_assert_eq!(next_permutation(&xs), expected);
        }
    }
}
