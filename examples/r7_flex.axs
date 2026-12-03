// ToDo R7 (v0.72): `?`-carrying values whose type is fixed by a LATER use — every function here
// must check cleanly AND transpile to Rust (the must-check suite; `rty("?")` compiles as `_`).
module r7_flex

type Result<A, B> = Ok(v: A) | Err(e: B)

fn use_int(x: Int) -> Int { x + 1 }
fn use_list(xs: List<Int>) -> Int { xs.len() }

// 1. Result<?, Int> fixed by a single match use (Int)
fn err_int(n: Int) -> Int {
    let r = Err(e: n)
    match r { Ok(v) => use_int(v), Err(e) => e }
}

// 2. an empty list fixed by a later push
fn empty_list(n: Int) -> Int {
    let xs = []
    let ys = xs.push(n)
    ys.len()
}

// 3. an Option<?> fixed by a match use
fn opt_int(n: Int) -> Int
requires n >= -1000000 && n <= 1000000
{
    let o = if n > 0 { Some(n) } else { None }
    match o { Some(v) => use_int(v), None => 0 }
}

// 4. an empty list fixed by a later push
fn empty_cat(a: List<Int>) -> Int
requires a.len() >= 1
{
    let xs = []
    let ys = xs.push(a[0])
    ys.len()
}

// 5. a generic callee with an unconstrained type argument, fixed by a later use
fn pair_first<A>(x: A, y: A) -> A { x }

fn flex_generic(n: Int) -> Int
requires n >= -1000000 && n <= 1000000
{
    let p = pair_first(Some(n), Some(n + 1))
    match p { Some(v) => use_int(v), None => 0 }
}

// 6. ToDo R16: the first use is a list method (`len`), which fixes the payload as a list; until
// v0.77 this was rejected ("expected a list, got ?")
fn len_first(n: Int) -> Int
requires n >= -1000000 && n <= 1000000
{
    let r = Err(e: n)
    let a = match r { Ok(v) => v.len(), Err(e) => e }
    let b = match r { Ok(v) => v.len() + 1, Err(e) => e }
    a + b
}
