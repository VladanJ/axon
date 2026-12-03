module r7

type Result<A, B> = Ok(v: A) | Err(e: B)

fn get(n: Int) -> Result<Int, Int> { if n > 0 { Ok(v: n) } else { Err(e: n) } }

fn use_int(x: Int) -> Int { x + 1 }
fn use_list(xs: List<Int>) -> Int { xs.len() }

// R7 reproducer: `r` has type Result<?, Int>; the `Ok` payload is used as Int in one match and as
// a list in the next — must be E_TYPE, not silently accepted
fn repro(n: Int) -> Int {
    let r = Err(e: n)
    let a = match r { Ok(v) => use_int(v), Err(_) => 0 }
    let b = match r { Ok(v) => use_list(v), Err(_) => 0 }
    a + b
}
