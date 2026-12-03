// expect: E_TYPE  (a two-parameter lambda where Fn(Int) -> Int is expected)
module fb01
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn bad(x: Int) -> Int { apply(|a, b| a, x) }
