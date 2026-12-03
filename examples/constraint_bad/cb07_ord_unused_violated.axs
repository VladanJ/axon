// expect: E_TYPE  (a declared Ord is enforced even when the body does not compare)
module cb07
fn keep<T: Ord>(x: T) -> T { x }
fn bad(b: Bool) -> Bool { keep(b) }
