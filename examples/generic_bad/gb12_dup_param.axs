// Expected error: E_FORM — a duplicate type parameter.
module gb12

type Pair<T, T> = P(a: T, b: T)
