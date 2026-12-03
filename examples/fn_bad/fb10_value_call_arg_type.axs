// expect: E_TYPE  (a function value called with an argument of the wrong type)
module fb10
fn bad(f: Fn(Int) -> Int) -> Int { f("one") }
