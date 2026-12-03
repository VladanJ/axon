// expect: E_TYPE  (a generic function used as a value)
module fb06
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn ident<T>(x: T) -> T { x }
fn bad(x: Int) -> Int { apply(ident, x) }
