pub fn spiral_order(matrix: &[Vec<i64>]) -> Vec<i64> {
    let rows = matrix.len();
    let cols = matrix.first().map_or(0, Vec::len);
    let mut out = Vec::with_capacity(rows * cols);
    if rows == 0 || cols == 0 {
        return out;
    }
    let (mut top, mut bottom, mut left, mut right) = (0usize, rows - 1, 0usize, cols - 1);
    loop {
        out.extend_from_slice(&matrix[top][left..=right]);
        if top == bottom {
            break;
        }
        top += 1;
        out.extend(matrix[top..=bottom].iter().map(|row| row[right]));
        if left == right {
            break;
        }
        right -= 1;
        out.extend(matrix[bottom][left..=right].iter().rev());
        if top == bottom {
            break;
        }
        bottom -= 1;
        out.extend(matrix[top..=bottom].iter().rev().map(|row| row[left]));
        if left == right {
            break;
        }
        left += 1;
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn reference(m: &[Vec<i64>]) -> Vec<i64> {
        let rows = m.len() as i64;
        let cols = if rows == 0 { 0 } else { m[0].len() as i64 };
        let mut seen = vec![vec![false; cols as usize]; rows as usize];
        let mut out = Vec::new();
        let dirs = [(0, 1), (1, 0), (0, -1), (-1, 0)];
        let (mut r, mut c, mut d) = (0i64, 0i64, 0usize);
        for _ in 0..rows * cols {
            out.push(m[r as usize][c as usize]);
            seen[r as usize][c as usize] = true;
            let (nr, nc) = (r + dirs[d].0, c + dirs[d].1);
            if nr < 0 || nr >= rows || nc < 0 || nc >= cols || seen[nr as usize][nc as usize] {
                d = (d + 1) % 4;
            }
            r += dirs[d].0;
            c += dirs[d].1;
        }
        out
    }

    #[test]
    fn examples() {
        assert_eq!(spiral_order(&[vec![1, 2, 3], vec![4, 5, 6], vec![7, 8, 9]]), vec![1, 2, 3, 6, 9, 8, 7, 4, 5]);
        assert_eq!(spiral_order(&[vec![1, 2, 3, 4], vec![5, 6, 7, 8]]), vec![1, 2, 3, 4, 8, 7, 6, 5]);
        assert_eq!(spiral_order(&[]), Vec::<i64>::new());
        assert_eq!(spiral_order(&[vec![], vec![]]), Vec::<i64>::new());
        assert_eq!(spiral_order(&[vec![1], vec![2], vec![3]]), vec![1, 2, 3]);
        assert_eq!(spiral_order(&[vec![1, 2, 3]]), vec![1, 2, 3]);
    }

    proptest! {
        #[test]
        fn matches_reference(rows in 0usize..7, cols in 0usize..7) {
            let m: Vec<Vec<i64>> = (0..rows).map(|r| (0..cols).map(|c| (r * cols + c) as i64).collect()).collect();
            prop_assert_eq!(spiral_order(&m), reference(&m));
        }
    }
}
