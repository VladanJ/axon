// expect: E_TYPE  (a function type in a type declaration)
module fb14
type Handler = Handler(run: Fn(Int) -> Int)
fn bad(x: Int) -> Int { x }
