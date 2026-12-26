// v0.104: types that have the name of a builtin type or of something in Rust's standard library.
// `Option<T>` is not declared: `Some(x)` and `None` are builtin.
module own_types

/// A list of one's own; the literals `[1, 2]` stay builtin lists.
type List<T> = Nil | Cons(head: T, tail: List<T>)

type Result<T, E> = Ok(value: T) | Err(error: E)

/// `File` is also the builtin type of an open file; this one hides it.
type File { path: Str, size: Int }

type Vec { x: Int, y: Int }

type String = Empty | Text(text: Str)

type Box { file: File, at: Vec }

fn length(xs: List<Int>) -> Int
{ match xs { Nil => 0, Cons(h, t) => 1 + length(t) } }

fn parse(s: Str) -> Result<Int, String> {
    match parse_int(s) { Some(n) => Ok(n), None => if s == "" { Err(Empty) } else { Err(Text(s)) } }
}

fn value(r: Result<Int, String>) -> Int {
    match r { Ok(v) => v, Err(e) => match e { Empty => 0, Text(t) => t.len() } }
}

fn larger(a: File, b: File) -> File { if b.size > a.size { b } else { a } }

fn label(b: Box) -> Str { b.file.path + ":" + b.at.x.to_str() + "," + b.at.y.to_str() }

fn first_large(files: List<File>, size: Int) -> Option<File>
{
    match files {
        Nil => None,
        Cons(f, rest) => if f.size >= size { Some(f) } else { first_large(rest, size) },
    }
}

fn path_or(o: Option<File>, other: Str) -> Str { match o { Some(f) => f.path, None => other } }

test a_list: length(Cons(1, Cons(2, Nil))) == 2
test a_builtin_list: [1, 2, 3].len() == 3
test results: [value(parse("12")), value(parse("")), value(parse("abc"))] == [12, 0, 3]
test files: larger(File(path: "a", size: 1), File(path: "b", size: 2)).path == "b"
test nested: label(Box(file: File(path: "a", size: 1), at: Vec(x: 1, y: 2))) == "a:1,2"
test options: path_or(first_large(Cons(File(path: "a", size: 1), Cons(File(path: "b", size: 5), Nil)), 3), "-") == "b"
test no_option: path_or(first_large(Nil, 3), "-") == "-"
