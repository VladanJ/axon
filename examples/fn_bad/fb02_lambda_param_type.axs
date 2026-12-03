// expect: E_TYPE  (an annotated lambda parameter of the wrong type)
module fb02
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }
fn bad(x: Int) -> Int { apply(|s: Str| s.len(), x) }
