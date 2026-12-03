// expect: E_TYPE  (T: Ord instantiated with List<Int>)
module cb02
fn max2<T: Ord>(a: T, b: T) -> T { if a > b { a } else { b } }
fn bad(xs: List<Int>) -> List<Int> { max2(xs, xs) }
