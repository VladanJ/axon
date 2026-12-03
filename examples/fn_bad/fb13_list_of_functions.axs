// expect: E_TYPE  (function values cannot be stored in a list yet)
module fb13
fn inc(x: Int) -> Int { x }
fn bad(x: Int) -> Int {
    let fs = [inc, inc]
    fs.len()
}
