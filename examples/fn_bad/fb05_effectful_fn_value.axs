// expect: E_EFFECT  (a function with effects used as a value)
module fb05
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn noisy(x: Int) -> Int
effects io
{ print("x"); x }
fn bad(x: Int) -> Int
effects io
{ apply(noisy, x) }
