// Generic sum types (ToDo P1-4 part 1, v0.66): type parameters on sum types and records.
// `Tree<T>` and `Result<T, E>` replace the per-type trees/results that had to be rewritten
// for every element type; the must-not and must-check companions live in
// examples/generic_bad/ and tools/check_generic_bad.py.
module generic_types

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

type Result<T, E> = Ok(value: T) | Err(error: E)

type Box<T> { value: T }   // a generic record: one constructor named like the type, field access

// ---- trees

fn size<T>(t: Tree<T>) -> Int {
    match t {
        Leaf => 0,
        Node(l, v, r) => 1 + size(l) + size(r)
    }
}

fn small_values(t: Tree<Int>) -> Bool {
    match t {
        Leaf => true,
        Node(l, v, r) => v >= -1000000 && v <= 1000000 && small_values(l) && small_values(r)
    }
}

fn sum_tree(t: Tree<Int>) -> Int
requires small_values(t) && size(t) <= 8
{
    match t {
        Leaf => 0,
        Node(l, v, r) => v + sum_tree(l) + sum_tree(r)
    }
}

fn height<T>(t: Tree<T>) -> Int {
    match t {
        Leaf => 0,
        Node(l, v, r) => 1 + max(height(l), height(r))
    }
}

fn leaves<T>(t: Tree<T>) -> List<T> {
    match t {
        Leaf => [],
        Node(l, v, r) => leaves(l) + [v] + leaves(r)
    }
}

fn contains<T>(t: Tree<T>, x: T) -> Bool {
    match t {
        Leaf => false,
        Node(l, v, r) => v == x || contains(l, x) || contains(r, x)
    }
}

// ---- results (a Rust-style Result, named exactly like Rust's on purpose: the Rust
// backend aliases std's Result so the shadowing is safe)

fn value_or(r: Result<Int, Str>, dflt: Int) -> Int {
    match r {
        Ok(v) => v,
        Err(e) => dflt
    }
}

fn err_len(r: Result<Int, Str>) -> Int {
    match r {
        Ok(v) => 0,
        Err(e) => e.len()
    }
}

fn swap<E>(r: Result<Int, E>) -> Result<E, Int> {
    match r {
        Ok(v) => Err(v),
        Err(e) => Ok(e)
    }
}

fn ok_always<E>(x: Int) -> Result<Int, E> { Ok(x) }

// ---- generic record

fn unbox(b: Box<Int>) -> Int { b.value }

fn unbox_str(b: Box<Str>) -> Str { b.value }

// ---- generics over generics: List<Tree<Int>>, Option<Tree<Str>>

fn total_size(ts: List<Tree<Int>>) -> Int {
    if ts.len() == 0 { 0 } else { size(ts[0]) + total_size(ts.slice(1, ts.len())) }
}

fn first_str_tree(t: Option<Tree<Str>>) -> Bool {
    match t {
        Some(x) => contains(x, "a"),
        None => false
    }
}

fn size_of_pair(p: Result<Tree<Int>, Tree<Int>>) -> Int {
    match p {
        Ok(t) => size(t),
        Err(t) => size(t)
    }
}

// ---- tests

test size: size(Node(Leaf, 1, Node(Leaf, 2, Leaf))) == 2

test sum: sum_tree(Node(Node(Leaf, 1, Leaf), 10, Leaf)) == 11

test height: height(Node(Leaf, 1, Node(Leaf, 2, Node(Leaf, 3, Leaf)))) == 3

test leaves: leaves(Node(Leaf, 1, Node(Leaf, 2, Leaf))) == [1, 2]

test contains: contains(Node(Leaf, "a", Leaf), "a") && !contains(Node(Leaf, "a", Leaf), "b")

test value_or: value_or(Ok(7), 0) == 7 && value_or(Err("x"), 0) == 0

test err_len: err_len(Err("abcd")) == 4 && err_len(Ok(1)) == 0

// NOTE (v0.66 limitation): `swap` and `ok_always` are checked and interpreted fine, but have no
// unit tests here — their type parameter appears only in the input's generic argument, so a
// compiled test cannot infer it (the interpreter is untyped and runs it; transpiled code requires
// inferable type arguments — see CHANGELOG v0.66).

test unbox: unbox(Box(value: 9)) == 9

test unbox_str: unbox_str(Box(value: "hi")) == "hi"

test total: total_size([Node(Leaf, 1, Leaf), Leaf]) == 1

test first: first_str_tree(Some(Node(Leaf, "a", Leaf))) && !first_str_tree(Some(Node(Leaf, "b", Leaf)))

test pair: size_of_pair(Ok(Node(Leaf, 1, Node(Leaf, 2, Leaf)))) == 2
