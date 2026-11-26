// Benchmark driver for the crate generated from examples/binsearch.ax (see run.sh).
use binsearch::*;
use std::rc::Rc;
use std::time::Instant;

fn main() {
    let args: Vec<i64> = std::env::args().skip(1).map(|a| a.parse().unwrap()).collect();
    let (n, m) = (*args.get(0).unwrap_or(&5000), *args.get(1).unwrap_or(&1_000_000));
    let xs: Rc<Vec<i64>> = Rc::new((0..n).map(|i| (i * 7919) % 10007).collect());
    let t0 = Instant::now();
    let sorted = sort(xs);
    let t1 = Instant::now();
    let mut hits = 0i64;
    for k in 0..m {
        if let Found::At(_) = bsearch(sorted.clone(), (k * 31) % 10007) { hits += 1; }
    }
    let t2 = Instant::now();
    let label = if ax_contracts() { "rust (generated, contracts ON)" } else { "rust (generated, contracts off)" };
    println!("{{\"impl\": \"{}\", \"n\": {}, \"m\": {}, \"sort_s\": {:.4}, \"search_s\": {:.4}, \"hits\": {}}}",
             label, n, m, (t1 - t0).as_secs_f64(), (t2 - t1).as_secs_f64(), hits);
}
