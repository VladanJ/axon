// expect: E_TYPE  (the returned lambda has the wrong parameter type)
module fb16
fn bad() -> Fn(Int) -> Int { |s: Str| 1 }
