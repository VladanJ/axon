// expect: E_TYPE  (passes its own T, declared Eq, to a callee requiring Ord)
module cb05
fn max2<T: Ord>(a: T, b: T) -> T { if a > b { a } else { b } }
fn bad<T: Eq>(a: T, b: T) -> T { max2(a, b) }
