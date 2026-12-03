// expect: E_TYPE  (T: Ord instantiated with a declared sum type)
module cb06
type Color = Red | Green
fn max2<T: Ord>(a: T, b: T) -> T { if a > b { a } else { b } }
fn bad(c: Color) -> Color { max2(c, Red) }
