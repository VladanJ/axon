// expect: E_TYPE  (an unannotated lambda with no expected function type)
module fb07
fn bad(x: Int) -> Int {
    let f = |a| a + 1
    f(x)
}
