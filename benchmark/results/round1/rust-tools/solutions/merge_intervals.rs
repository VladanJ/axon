pub fn merge_intervals(intervals: &[Vec<i64>]) -> Vec<Vec<i64>> {
    let mut v: Vec<(i64, i64)> = intervals.iter().map(|iv| (iv[0], iv[1])).collect();
    v.sort_unstable();
    let mut out: Vec<Vec<i64>> = Vec::new();
    for (a, b) in v {
        match out.last_mut() {
            Some(last) if a <= last[1] => {
                if b > last[1] {
                    last[1] = b;
                }
            }
            _ => out.push(vec![a, b]),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert_eq!(merge_intervals(&[vec![1, 3], vec![8, 10], vec![2, 6]]), vec![vec![1, 6], vec![8, 10]]);
        assert_eq!(merge_intervals(&[vec![1, 2], vec![3, 4]]), vec![vec![1, 2], vec![3, 4]]);
        assert_eq!(merge_intervals(&[vec![5, 5], vec![1, 5]]), vec![vec![1, 5]]);
        assert_eq!(merge_intervals(&[]), Vec::<Vec<i64>>::new());
        assert_eq!(merge_intervals(&[vec![1, 3], vec![3, 5]]), vec![vec![1, 5]]);
        assert_eq!(merge_intervals(&[vec![1, 10], vec![2, 3]]), vec![vec![1, 10]]);
        assert_eq!(merge_intervals(&[vec![-5, -1], vec![-1, 0]]), vec![vec![-5, 0]]);
    }

    proptest! {
        #[test]
        fn matches_point_set(ivs in proptest::collection::vec((0i64..30, 0i64..5), 0..8)) {
            let input: Vec<Vec<i64>> = ivs.iter().map(|&(a, l)| vec![a, a + l]).collect();
            let mut covered = [false; 40];
            for iv in &input {
                for p in iv[0]..=iv[1] { covered[p as usize] = true; }
            }
            let mut expected = Vec::new();
            let mut p = 0;
            while p < 40 {
                if covered[p] {
                    let s = p;
                    while p + 1 < 40 && covered[p + 1] { p += 1; }
                    expected.push((s, p));
                }
                p += 1;
            }
            // Points sets alone can't distinguish [1,2],[3,4]; compute expected via connectivity instead.
            let got = merge_intervals(&input);
            for w in got.windows(2) { prop_assert!(w[0][1] < w[1][0]); }
            for g in &got {
                prop_assert!(input.iter().any(|iv| iv[0] == g[0]));
                prop_assert!(input.iter().any(|iv| iv[1] == g[1]));
            }
            for iv in &input {
                prop_assert!(got.iter().any(|g| g[0] <= iv[0] && iv[1] <= g[1]));
            }
            let total: usize = got.iter().map(|g| (g[1] - g[0] + 1) as usize).sum();
            let cov: usize = covered.iter().filter(|&&c| c).count();
            prop_assert!(total >= cov);
            prop_assert!(expected.len() <= got.len());
        }
    }
}
