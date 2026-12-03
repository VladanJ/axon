// expect: E_TYPE  (map with a two-parameter function)
module fb18
fn add(a: Int, b: Int) -> Int { a }
fn bad(xs: List<Int>) -> List<Int> { xs.map(add) }
