// expect: E_EFFECT  (an effectful lambda passed where a pure function is required)
module fb04
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn bad(x: Int) -> Int
effects io
{ apply(|a| { print("hi"); a }, x) }
