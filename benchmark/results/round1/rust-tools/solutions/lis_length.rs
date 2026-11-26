pub fn lis_length(xs: &[i64]) -> i64 {
    let mut tails: Vec<i64> = Vec::new();
    for &x in xs {
        let pos = tails.partition_point(|&t| t < x);
        if pos == tails.len() {
            tails.push(x);
        } else {
            tails[pos] = x;
        }
    }
    tails.len() as i64
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn reference(xs: &[i64]) -> i64 {
        let mut dp = vec![1i64; xs.len()];
        for i in 0..xs.len() {
            for j in 0..i {
                if xs[j] < xs[i] {
                    dp[i] = dp[i].max(dp[j] + 1);
                }
            }
        }
        dp.into_iter().max().unwrap_or(0)
    }

    #[test]
    fn examples() {
        assert_eq!(lis_length(&[10, 9, 2, 5, 3, 7, 101, 18]), 4);
        assert_eq!(lis_length(&[7, 7, 7]), 1);
        assert_eq!(lis_length(&[]), 0);
        assert_eq!(lis_length(&[1, 2, 3]), 3);
        assert_eq!(lis_length(&[1, 2, 2, 3]), 3);
        assert_eq!(lis_length(&[3, 2, 1]), 1);
    }

    proptest! {
        #[test]
        fn matches_reference(xs in proptest::collection::vec(-5i64..5, 0..30)) {
            prop_assert_eq!(lis_length(&xs), reference(&xs));
        }
    }
}
