// expect: E_ARITY  (a function value called with too many arguments)
module fb09
fn bad(f: Fn(Int) -> Int) -> Int { f(1, 2) }
