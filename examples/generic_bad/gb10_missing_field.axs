// Expected error: E_UNBOUND — a generic record has no field named `missing`.
module gb10

type Box<T> { value: T }

fn f(b: Box<Int>) -> Int { b.missing }
