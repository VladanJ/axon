// expect: E_TYPE  (calling a local that is an Int)
module fb08
fn bad(x: Int) -> Int {
    let n = x + 1
    n(2)
}
