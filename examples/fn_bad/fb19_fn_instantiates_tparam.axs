// expect: E_TYPE  (a function type instantiating a type parameter)
module fb19
fn ident<T>(x: T) -> T { x }
fn inc(x: Int) -> Int { x }
fn bad(x: Int) -> Int {
    let g = ident(inc)
    g(x)
}
