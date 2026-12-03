// expect: E_TYPE  (functions cannot be shown)
module fb12
fn bad(f: Fn(Int) -> Int) -> Str { show(f) }
