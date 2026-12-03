// expect: E_TYPE  (the lambda returns Str, the function type needs Int)
module fb03
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn bad(x: Int) -> Int { apply(|a| "a", x) }
