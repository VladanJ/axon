// Expected error: E_TYPE — the rigid type parameter T (the function's own) cannot equal Int:
// a match arm returning 0 where the other arm returns the caller-chosen T.
module gb8

type Result<T, E> = Ok(value: T) | Err(error: E)

fn value_of<T>(r: Result<T, Str>) -> T {
    match r {
        Ok(v) => v,
        Err(e) => 0
    }
}
