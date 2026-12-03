// expect: E_TYPE  (T: Ord instantiated with Bool)
module cb01
fn max2<T: Ord>(a: T, b: T) -> T { if a > b { a } else { b } }
fn bad(x: Bool) -> Bool { max2(x, true) }
