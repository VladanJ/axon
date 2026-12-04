// ToDo P2-5 (v0.88): non-tail recursion up to 100,000 nested calls (until v0.87: 3,000) in the
// interpreter, and in compiled Rust (`cargo test` threads get a 1 GiB stack from the generated
// .cargo/config.toml). Negative control: on v0.87 every deep_* test fails with E_DEPTH in the
// interpreter, and `cargo test` aborts with a stack overflow.

fn sum_to(n: Int) -> Int
requires n >= 0 && n <= 100000
domain n in 0..200
{ if n == 0 { 0 } else { n + sum_to(n - 1) } }

// pushing onto the recursive call's result: the fresh list is extended in place (v0.86)
fn build_up(n: Int) -> List<Int>
requires n >= 0 && n <= 100000
domain n in 0..200
ensures result.len() == n
{ if n == 0 { [] } else { build_up(n - 1).push(n) } }

// recursion through list functions with lambdas (any, fold run as plain loops since v0.88)
fn via_any(n: Int) -> Bool
requires n >= 0 && n <= 100000
domain n in 0..200
{ if n == 0 { true } else { [n].any(|k| via_any(k - 1)) } }

fn via_fold(n: Int) -> Int
requires n >= 0 && n <= 100000
domain n in 0..200
ensures result == n
{ if n == 0 { 0 } else { [n].fold(0, |acc, k| acc + via_fold(k - 1)) + 1 } }

// a list of nested lists, built and measured recursively
fn depth_of(xs: List<List<Int>>, i: Int) -> Int
requires i >= 0 && i <= xs.len() && xs.len() <= 100000
{ if i == xs.len() { 0 } else { 1 + depth_of(xs, i + 1) } }

fn nest(n: Int) -> Int
requires n >= 0 && n <= 100000
domain n in 0..200
{ depth_of(range(n).map(|k| [k]), 0) }

test small: sum_to(3) == 6
test deep_sum: sum_to(60000) == 1800030000
test deep_build: build_up(30000).len() == 30000
test deep_any: via_any(30000)
test deep_fold: via_fold(30000) == 30000
test deep_nest: nest(40000) == 40000
