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
    #[test]
    fn ex() {
        assert_eq!(next_permutation(&[1, 2, 3]), vec![1, 3, 2]);
        assert_eq!(next_permutation(&[3, 2, 1]), vec![1, 2, 3]);
        assert_eq!(next_permutation(&[1, 1, 5]), vec![1, 5, 1]);
        assert_eq!(next_permutation(&[1, 1, 2]), vec![1, 2, 1]);
        assert_eq!(next_permutation(&[2, 2, 1, 1]), vec![1, 1, 2, 2]);
        assert_eq!(next_permutation(&[1, 5, 1]), vec![5, 1, 1]);
        assert_eq!(next_permutation(&[]), Vec::<i64>::new());
        assert_eq!(next_permutation(&[4]), vec![4]);
    }
}
