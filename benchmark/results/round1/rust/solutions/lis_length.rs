pub fn lis_length(xs: &[i64]) -> i64 {
    let mut tails: Vec<i64> = Vec::new();
    for &x in xs {
        let i = tails.partition_point(|&t| t < x);
        if i == tails.len() {
            tails.push(x);
        } else {
            tails[i] = x;
        }
    }
    tails.len() as i64
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(lis_length(&[10, 9, 2, 5, 3, 7, 101, 18]), 4);
        assert_eq!(lis_length(&[7, 7, 7]), 1);
        assert_eq!(lis_length(&[]), 0);
        assert_eq!(lis_length(&[1, 2, 3]), 3);
        assert_eq!(lis_length(&[1, 2, 2, 3]), 3);
    }
}
