use std::cmp::Reverse;
use std::collections::BinaryHeap;

pub fn topo_order(n: i64, edges: &[Vec<i64>]) -> Vec<i64> {
    let n = n.max(0) as usize;
    let mut adj: Vec<Vec<usize>> = vec![Vec::new(); n];
    let mut indeg = vec![0usize; n];
    for e in edges {
        let (u, v) = (e[0] as usize, e[1] as usize);
        adj[u].push(v);
        indeg[v] += 1;
    }
    let mut heap: BinaryHeap<Reverse<usize>> = (0..n).filter(|&i| indeg[i] == 0).map(Reverse).collect();
    let mut out = Vec::with_capacity(n);
    while let Some(Reverse(u)) = heap.pop() {
        out.push(u as i64);
        for &v in &adj[u] {
            indeg[v] -= 1;
            if indeg[v] == 0 {
                heap.push(Reverse(v));
            }
        }
    }
    if out.len() == n {
        out
    } else {
        vec![]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn reference(n: usize, edges: &[Vec<i64>]) -> Vec<i64> {
        let mut placed = vec![false; n];
        let mut out = Vec::new();
        for _ in 0..n {
            let next = (0..n).find(|&v| {
                !placed[v] && edges.iter().all(|e| e[1] as usize != v || placed[e[0] as usize])
            });
            match next {
                Some(v) => {
                    placed[v] = true;
                    out.push(v as i64);
                }
                None => return vec![],
            }
        }
        out
    }

    #[test]
    fn examples() {
        assert_eq!(topo_order(4, &[vec![1, 0], vec![2, 0], vec![3, 1]]), vec![2, 3, 1, 0]);
        assert_eq!(topo_order(3, &[]), vec![0, 1, 2]);
        assert_eq!(topo_order(2, &[vec![0, 1], vec![1, 0]]), Vec::<i64>::new());
        assert_eq!(topo_order(0, &[]), Vec::<i64>::new());
        assert_eq!(topo_order(2, &[vec![1, 1]]), Vec::<i64>::new());
        assert_eq!(topo_order(2, &[vec![1, 0], vec![1, 0]]), vec![1, 0]);
    }

    proptest! {
        #[test]
        fn matches_reference(n in 0usize..7, raw in proptest::collection::vec((0usize..7, 0usize..7), 0..10)) {
            let edges: Vec<Vec<i64>> = if n == 0 { vec![] } else {
                raw.iter().map(|&(u, v)| vec![(u % n) as i64, (v % n) as i64]).collect()
            };
            prop_assert_eq!(topo_order(n as i64, &edges), reference(n, &edges));
        }
    }
}
