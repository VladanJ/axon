pub fn spiral_order(matrix: &[Vec<i64>]) -> Vec<i64> {
    let mut out = Vec::new();
    if matrix.is_empty() || matrix[0].is_empty() {
        return out;
    }
    let (mut top, mut bot) = (0i64, matrix.len() as i64 - 1);
    let (mut left, mut right) = (0i64, matrix[0].len() as i64 - 1);
    let g = |r: i64, c: i64| matrix[r as usize][c as usize];
    while top <= bot && left <= right {
        for c in left..=right {
            out.push(g(top, c));
        }
        for r in top + 1..=bot {
            out.push(g(r, right));
        }
        if top < bot && left < right {
            for c in (left..right).rev() {
                out.push(g(bot, c));
            }
            for r in (top + 1..bot).rev() {
                out.push(g(r, left));
            }
        }
        top += 1;
        bot -= 1;
        left += 1;
        right -= 1;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(spiral_order(&[vec![1, 2, 3], vec![4, 5, 6], vec![7, 8, 9]]), vec![1, 2, 3, 6, 9, 8, 7, 4, 5]);
        assert_eq!(spiral_order(&[vec![1, 2, 3, 4], vec![5, 6, 7, 8]]), vec![1, 2, 3, 4, 8, 7, 6, 5]);
        assert_eq!(spiral_order(&[]), Vec::<i64>::new());
        assert_eq!(spiral_order(&[vec![], vec![]]), Vec::<i64>::new());
        assert_eq!(spiral_order(&[vec![1], vec![2], vec![3]]), vec![1, 2, 3]);
        assert_eq!(spiral_order(&[vec![1, 2, 3]]), vec![1, 2, 3]);
        assert_eq!(
            spiral_order(&[vec![1, 2, 3], vec![4, 5, 6], vec![7, 8, 9], vec![10, 11, 12]]),
            vec![1, 2, 3, 6, 9, 12, 11, 10, 7, 4, 5, 8]
        );
    }
}
