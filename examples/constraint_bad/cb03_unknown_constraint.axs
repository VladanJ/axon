// expect: E_TYPE_SYNTAX  (an unknown constraint name)
module cb03
fn bad<T: Hashable>(x: T) -> T { x }
