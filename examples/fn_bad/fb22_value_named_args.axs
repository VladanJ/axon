// expect: E_FORM  (a function value takes positional arguments only)
module fb22
fn bad(f: Fn(Int) -> Int) -> Int { f(x: 1) }
