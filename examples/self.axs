// Self-hosting: Axon's S-expression reader and a small arithmetic evaluator, written in Axon.
// The reader parses (+ 1 (* 2 3)) into a tree; the evaluator computes it. This is the heart of
// a self-hosted Axon: read + eval.

module selfhost

type Sexp = SNum(n: Int) | SSym(name: Str) | SList(xs: List<Sexp>)

type Read = R(e: Sexp, i: Int)

type Binding = Bind(name: Str, val: Int)

fn is_digit(c: Str) -> Bool { c.len() == 1 && c >= "0" && c <= "9" }
fn is_ws(c: Str) -> Bool { c == " " || c == "\t" || c == "\n" }

fn skip_ws(s: Str, i: Int) -> Int {
    if i >= s.len() { i } else if is_ws(s[i]) { skip_ws(s, i + 1) } else { i }
}

fn read_digits(s: Str, i: Int, acc: Int, neg: Bool) -> Read {
    if i < s.len() && is_digit(s[i]) { read_digits(s, i + 1, acc * 10 + (s[i].code() - 48), neg) }
    else { R(SNum(if neg { -acc } else { acc }), i) }
}

fn read_num(s: Str, i: Int) -> Read {
    if s[i] == "-" { read_digits(s, i + 1, 0, true) } else { read_digits(s, i, 0, false) }
}

fn sym_end(s: Str, i: Int) -> Int {
    if i >= s.len() || is_ws(s[i]) || s[i] == "(" || s[i] == ")" { i }
    else { sym_end(s, i + 1) }
}

fn read_sym(s: Str, i: Int) -> Read { R(SSym(s.slice(i, sym_end(s, i))), sym_end(s, i)) }

fn read_list(s: Str, i: Int, acc: List<Sexp>) -> Read {
    let j = skip_ws(s, i)
    if j >= s.len() || s[j] == ")" { R(SList(acc), if j < s.len() { j + 1 } else { j }) }
    else {
        let r = read_expr(s, j)
        match r { R(e, k) => read_list(s, k, push(acc, e)) }
    }
}

fn read_expr(s: Str, i: Int) -> Read {
    let j = skip_ws(s, i)
    if j >= s.len() { R(SNum(0), j) }
    else if s[j] == "(" { read_list(s, j + 1, []) }
    else if is_digit(s[j]) { read_num(s, j) }
    else if s[j] == "-" && j + 1 < s.len() && is_digit(s[j + 1]) { read_num(s, j) }
    else { read_sym(s, j) }
}

// ---- evaluator: arithmetic over Int, with if/min/max ----
fn min2(a: Int, b: Int) -> Int { if a < b { a } else { b } }
fn max2(a: Int, b: Int) -> Int { if a > b { a } else { b } }

fn ev(e: Sexp, env: List<Binding>) -> Int {
    match e {
        SNum(n) => n,
        SSym(name) => lookup(env, name),
        SList(xs) => ev_list(xs, env),
    }
}

fn ev_list(xs: List<Sexp>, env: List<Binding>) -> Int {
    if xs.len() == 0 { 0 }
    else {
        match xs[0] {
            SNum(n) => 0,
            SSym(name) => ev_op(name, xs, env),
            SList(inner) => 0,
        }
    }
}

fn ev_op(name: Str, xs: List<Sexp>, env: List<Binding>) -> Int {
    if name == "+" { ev(xs[1], env) + ev(xs[2], env) }
    else if name == "-" { ev(xs[1], env) - ev(xs[2], env) }
    else if name == "*" { ev(xs[1], env) * ev(xs[2], env) }
    else if name == "div" { ev(xs[1], env) / ev(xs[2], env) }
    else if name == "mod" { ev(xs[1], env) % ev(xs[2], env) }
    else if name == "min" { min2(ev(xs[1], env), ev(xs[2], env)) }
    else if name == "max" { max2(ev(xs[1], env), ev(xs[2], env)) }
    else if name == "if" { if ev(xs[1], env) != 0 { ev(xs[2], env) } else { ev(xs[3], env) } }
    else if name == "let" { ev_let(xs, env) }
    else { 0 }
}

// (let NAME VALUE BODY) — bind NAME to VALUE in BODY
fn ev_let(xs: List<Sexp>, env: List<Binding>) -> Int {
    match xs[1] {
        SNum(n) => 0,
        SSym(name) => ev(xs[3], push(env, Bind(name, ev(xs[2], env)))),
        SList(inner) => 0,
    }
}

fn lookup(env: List<Binding>, name: Str) -> Int {
    if env.len() == 0 { 0 }
    else {
        match env[0] {
            Bind(n, v) => if n == name { v } else { lookup(env.slice(1, env.len()), name) },
        }
    }
}

// ---- top level: read every expression, evaluate each, return the last value ----
fn run(s: Str) -> Int { run_all(s, 0, 0) }

fn run_all(s: Str, i: Int, last: Int) -> Int {
    let j = skip_ws(s, i)
    if j >= s.len() { last }
    else {
        let r = read_expr(s, j)
        match r { R(e, k) => run_all(s, k, ev(e, [])) }
    }
}

test selfhost_arith: run("(+ 1 (* 2 3))") == 7
test selfhost_if: run("(if 1 10 20)") == 10
test selfhost_nested: run("(max (div 10 2) (* 3 3))") == 9
test selfhost_neg: run("(- 10 (+ 3 2))") == 5
test selfhost_chain: run("(+ 1 2) (* 3 4)") == 12
test selfhost_let: run("(let x 5 (+ x 1))") == 6
test selfhost_let_nested: run("(let x 2 (let y 3 (* x y)))") == 6
