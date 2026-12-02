// Expected error: E_FORM — a type parameter may not collide with a declared type name.
module gb13

type T = T1 | T2

type Bad<T> = B(x: T)
