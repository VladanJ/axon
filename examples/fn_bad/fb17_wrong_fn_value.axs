// expect: E_TYPE  (a Fn(Str) -> Int value where Fn(Int) -> Int is needed)
module fb17
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn slen(s: Str) -> Int { s.len() }
fn bad(x: Int) -> Int { apply(slen, x) }
