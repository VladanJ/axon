// expect: E_TYPE  (functions cannot be compared)
module fb11
fn bad(f: Fn(Int) -> Int, g: Fn(Int) -> Int) -> Bool { f == g }
