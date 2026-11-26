pub fn merge_intervals(intervals: &[Vec<i64>]) -> Vec<Vec<i64>> {
    let mut v: Vec<(i64, i64)> = intervals.iter().map(|p| (p[0], p[1])).collect();
    v.sort();
    let mut out: Vec<Vec<i64>> = Vec::new();
    for (a, b) in v {
        if let Some(last) = out.last_mut() {
            if a <= last[1] {
                if b > last[1] {
                    last[1] = b;
                }
                continue;
            }
        }
        out.push(vec![a, b]);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(merge_intervals(&[vec![1, 3], vec![8, 10], vec![2, 6]]), vec![vec![1, 6], vec![8, 10]]);
        assert_eq!(merge_intervals(&[vec![1, 2], vec![3, 4]]), vec![vec![1, 2], vec![3, 4]]);
        assert_eq!(merge_intervals(&[vec![5, 5], vec![1, 5]]), vec![vec![1, 5]]);
        assert_eq!(merge_intervals(&[]), Vec::<Vec<i64>>::new());
        assert_eq!(merge_intervals(&[vec![1, 10], vec![2, 3]]), vec![vec![1, 10]]);
    }
}
