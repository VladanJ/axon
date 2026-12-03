// expect: E_TYPE  (T declares only Eq but is ordered with <)
module cb04
fn bad<T: Eq>(a: T, b: T) -> Bool { a < b }
