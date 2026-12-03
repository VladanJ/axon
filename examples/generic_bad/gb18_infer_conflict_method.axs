module r16

type Result<A, B> = Ok(v: A) | Err(e: B)

// ToDo R16: the payload is fixed as Int by `v + 1`, then used with `.len()`; the error must name
// the fixed type (Int) and both lines, not "got ?"
fn repro(n: Int) -> Int {
    let r = Err(e: n)
    let a = match r { Ok(v) => v + 1, Err(e) => e }
    let b = match r { Ok(v) => v.len(), Err(e) => e }
    a + b
}
