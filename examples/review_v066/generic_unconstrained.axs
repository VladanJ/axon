// Review of v0.59-v0.66 (ToDo R7): `Err(n)` leaves the Ok type as `?`, and the checker accepts `v`
// as an Int in one match and as a list in the other. On v0.66 `check` accepts this file and
// `python3 axon.py rust` crashes with E_INTERNAL. Required after R7: `check` reports E_TYPE.
module generic_unconstrained

type Result<T, E> = Ok(value: T) | Err(error: E)

// must be rejected: an Err with an unconstrained Ok type, then the Ok side used as two types
fn two(n: Int) -> Int {
    let r = Err(n)
    let a = match r { Ok(v) => v + 1, Err(e) => e }
    let b = match r { Ok(v) => v.len(), Err(e) => e }
    a + b
}
