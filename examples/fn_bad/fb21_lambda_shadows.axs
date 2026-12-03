// expect: E_SHADOW  (a lambda parameter shadows a local)
module fb21
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn bad(x: Int) -> Int { apply(|x| x + 1, 3) }
