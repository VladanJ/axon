#!/usr/bin/env python3
"""Mistakes get one answer that helps (v0.106).

1. HABITS: what models write from other languages. An accepted form must compute the right value (and warn, where Axon has a form of its own); a refused form
   must give the expected code on the expected line, with a fix that says what to write.
2. Several independent mistakes in one file are all reported at once, each on its line, and nothing else is.
3. One random token of an example is deleted, doubled or replaced. Nothing crashes or hangs, every error has a line, and one mistake gives one error, close to
   the mistake (shares below; v0.105: 81.5% one error).

usage: python3 tools/check_mistakes.py [--n MISTAKES PER EXAMPLE] [--jobs N]        exit 0 iff everything holds;  AXON_ROOT=DIR tests another checkout
"""
import argparse, collections, concurrent.futures as cf, glob, json, os, random, re, signal, sys, tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.environ.get("AXON_ROOT") or HERE
sys.path.insert(0, ROOT)
ONE, NEAR = .95, .95  # of the random mistakes that are refused: exactly one error; the first error at most one line away

P = "type P { a: Int, b: Str }\n"
S = "type S = A(x: Int) | B | C\n"
GOOD = [  # (name, program with a test t, code of the expected warning or None)
    ("let mut", "fn f(x: Int) -> Int { let mut y = x; y += 1; y }\ntest t: f(1) == 2", "W_RUST_SYNTAX"),
    ("types of Rust", "fn f(x: i64, s: &str, t: String, v: Vec<i64>, b: bool, d: f64) -> i64 { if b { x + s.len() + t.len() + v.len() } else { 0 } }\ntest t: f(1, \"ab\", \"c\", [1], true, 1.0) == 5", "W_RUST_SYNTAX"),
    ("a type called String", "type String { a: Int }\nfn f(s: String) -> Int { s.a }\ntest t: f(String(a: 2)) == 2", None),
    ("slice type", "fn f(xs: &[i64]) -> Int { xs.len() }\ntest t: f(&[1, 2]) == 2", "W_RUST_SYNTAX"),
    ("elif, and, or", "fn f(x: Int) -> Int { if x > 1 and x < 5 { 1 } elif x == 9 or x == 8 { 2 } else { 3 } }\ntest t: [f(2), f(8), f(7)] == [1, 2, 3]", "W_RUST_SYNTAX"),
    ("result after a colon", "fn f(x: Int): Int { x + 1 }\ntest t: f(1) == 2", "W_RUST_SYNTAX"),
    ("comments and attributes", "# a comment\n#[derive(Debug)]\n" + P + "fn f(p: P) -> Int { p.a } # end\ntest t: f(P(a: 1, b: \"#\")) == 1", "W_RUST_SYNTAX"),
    ("struct", "pub struct P { pub a: Int, pub b: Str }\nfn f(x: Int) -> P { P { a: x, b: \"q\" } }\ntest t: f(1) == P(a: 1, b: \"q\")", "W_RUST_SYNTAX"),
    ("record written short", P + "fn f(a: Int) -> P { let b = \"q\"; P { a, b } }\ntest t: f(1) == P(a: 1, b: \"q\")", "W_RUST_SYNTAX"),
    ("type P = { ... }", "type P = {\n    a: Int,\n    b: Str,\n}\nfn f(p: P) -> Int { p.a }\ntest t: f(P(a: 4, b: \"\")) == 4", "W_RUST_SYNTAX"),
    ("Type::Constructor", S + "fn f(s: S) -> S { match s { S::A(x) => S::B, S::B => S::A(3), _ => s } }\ntest t: [f(A(1)), f(B), f(C)] == [B, A(3), C]", "W_RUST_SYNTAX"),
    ("function in a function", "fn f(n: Int) -> Int {\n    fn double(k: Int) -> Int { k * 2 }\n    double(n) + 1\n}\ntest t: f(2) == 5", "W_RUST_SYNTAX"),
    ("brace on its own line", "fn f(n: Int) -> Int\n{\n    if n > 1\n    {\n        2\n    }\n    else\n    {\n        3\n    }\n}\ntest t: [f(2), f(0)] == [2, 3]", None),
    ("a..=b", "fn f(n: Int) -> Int { var s = 0; for i in 1..=n { s += i } s }\ntest t: [f(4), f(0)] == [10, 0]", None),
    ("slices", "fn f(s: Str, xs: List<Int>) -> Bool { s[1..3] == \"bc\" && s[..2] == \"ab\" && s[2..] == \"cd\" && s[1..=1] == \"b\" && xs[1..] == [2] && xs.reverse()[1..] == [1] }\ntest t: f(\"abcd\", [1, 2])", None),
    ("/= and %=", "fn f(n: Int) -> Int { var k = n; k /= 2; k %= 5; k }\ntest t: f(17) == 3", None),
    ("if let", "fn f(o: Option<Int>) -> Int { if let Some(x) = o { x } else { -1 } }\ntest t: [f(Some(4)), f(None)] == [4, -1]", None),
    ("let else", "fn f(o: Option<Int>) -> Int {\n    let Some(x) = o else { return -1 }\n    x + 1\n}\ntest t: [f(Some(4)), f(None)] == [5, -1]", None),
    ("return in a case of a value", "fn f(m: Int) -> Int {\n    let d = match m { 2 => 28, 4 | 6 | 9 | 11 => 30, 1..=12 => 31, _ => return 0 };\n    d * 100 + m\n}\ntest t: [f(2), f(9), f(12), f(13)] == [2802, 3009, 3112, 0]", None),
    ("return in a case of +=", "fn f(n: Int) -> Int { var s = 0; for m in 1..n { s += match m { 2 => 28, 1 | 3 => 31, _ => return s } } s }\ntest t: [f(3), f(9)] == [59, 90]", None),
    ("several values", "fn f(n: Int) -> Str { match (n % 3, n % 5) { (0, 0) => \"FizzBuzz\", (0, _) => \"Fizz\", (_, 0) => \"Buzz\", _ => show(n) } }\ntest t: [f(15), f(3), f(5), f(7)] == [\"FizzBuzz\", \"Fizz\", \"Buzz\", \"7\"]", None),
    # tuples (v0.107)
    ("tuple as a result", "fn f(a: Int, b: Int) -> (Int, Int) { (a / b, a % b) }\nfn g(n: Int) -> Int { let (q, r) = f(n, 10); q * 100 + r }\ntest t: f(17, 5) == (3, 2) && g(42) == 402 && f(9, 2).0 == 4 && to_str(f(9, 2)) == \"(tuple 4 1)\"", None),
    ("list of tuples", "fn f(ps: List<(Str, Int)>) -> Int { var s = 0; for (name, n) in ps { if name == \"x\" { continue; } s += n } s + ps[0].1 }\ntest t: f([(\"a\", 2), (\"x\", 5), (\"b\", 3)]) == 7", None),
    ("swap", "fn f(n: Int) -> Int { var (a, b) = (0, 1); for _i in 0..n { (a, b) = (b, a + b); } a }\nfn g(xs: List<Int>) -> List<Int> { var ys = xs; (ys[0], ys[1]) = (ys[1], ys[0]); ys }\ntest t: f(10) == 55 && g([1, 2, 3]) == [2, 1, 3]", None),
    ("enumerate", "fn f(xs: List<Int>) -> Int { var s = 0; for (i, x) in xs.iter().enumerate() { if i == 1 { continue; } s += i * x } s }\nfn g(ps: List<(Int, Str)>) -> Int { var s = 0; for (i, (n, t)) in ps.enumerate() { s += i * n + t.len() } s }\ntest t: f([5, 6, 7]) == 14 && g([(4, \"a\"), (5, \"bc\")]) == 8", None),
    ("own function enumerate", "fn enumerate(xs: List<Int>) -> List<(Int, Int)> { [(7, xs[0])] }\nfn f(xs: List<Int>) -> Int { var s = 0; for (i, x) in xs.enumerate() { s += i * x } s }\ntest t: f([5, 6]) == 35", None),
    ("patterns with tuples", "fn f(p: (Int, Option<Str>)) -> Int { match p { (0, _) => 0, (n, Some(\"a\" | \"b\")) if n > 5 => 1, (_, Some(s)) => s.len(), (n, None) => n } }\ntest t: [f((0, None)), f((6, Some(\"b\"))), f((3, Some(\"abc\"))), f((9, None))] == [0, 1, 3, 9]", None),
    ("a name for both values", "fn f(a: Int, b: Int) -> (Int, Int) { match (a, b) { (0, y) => (y, y), p => p } }\ntest t: f(0, 3) == (3, 3) && f(1, 2) == (1, 2)", None),
    ("if let and let else with tuples", "fn f(a: Option<Int>, b: Option<Int>) -> Int { if let (Some(x), Some(y)) = (a, b) { x + y } else { -1 } }\nfn g(p: (Int, Option<Int>)) -> Int { let (a, Some(b)) = p else { return 0 }\n a * b }\ntest t: [f(Some(1), Some(2)), f(None, Some(2)), g((3, Some(5))), g((3, None))] == [3, -1, 15, 0]", None),
    ("lambdas with tuples", "fn f(ps: List<(Int, Int)>) -> List<Int> { ps.filter(|(a, _)| a > 1).map(|(a, b)| a * b) }\nfn g(xs: List<Int>) -> (Int, Int) { xs.fold((0, 0), |(s, n), x| (s + x, n + 1)) }\ntest t: f([(1, 9), (2, 3), (4, 5)]) == [6, 20] && g([4, 5]) == (9, 2)", None),
    ("let (mut a, b)", "fn f(n: Int) -> Int { let (mut a, b) = (n, 2); a += b; a }\ntest t: f(1) == 3", "W_RUST_SYNTAX"),
    ("nested tuples", "fn f(p: ((Int, Str), Int)) -> Int { let ((a, _), c) = p; a + c + p.0.1.len() }\ntest t: f(((1, \"ab\"), 3)) == 6", None),
    ("generic function on tuples", "fn swap<A, B>(p: (A, B)) -> (B, A) { (p.1, p.0) }\ntest t: swap((1, \"a\")) == (\"a\", 1) && swap(swap((1, true))).0 == 1", None),
    ("types of a tuple", "fn f(n: Int) -> Int { var (xs, m): (List<Int>, Int) = ([], 0); for i in 0..n { xs.push(i); m = i } xs.len() * 10 + m }\ntest t: f(3) == 32", None),
    ("parentheses", "fn f(x: (Int)) -> Int { let (y) = (x + 1); y }\ntest t: f(1) == 2", None),
    ("ranges that cover everything together", "fn f(n: Int) -> Int { match n { 2..9 | 0 => 1, 2.. if n == 11 => 2, 3.. => 3, 1 | ..0 => 4 } }\ntest t: [f(8), f(11), f(12), f(1)] == [1, 2, 3, 4]", None),
    ("variables in capitals", "fn f(n: Int) -> Int { let MAX = 5; let N: Int = n; var K = 1; K += N; min(K, MAX) }\ntest t: [f(1), f(9)] == [2, 5]", None),
    ("characters", "fn f(s: Str) -> Int { match s { \"a\" | 'e' => 1, '0'..='9' => 2, _ => 3 } }\ntest t: [f(\"e\"), f(\"7\"), f(\"x\")] == [1, 2, 3]", None),
]
BAD = [  # (name, program, code, line, a regular expression for the message and the fix)
    ("==>", "fn f(x: Int) -> Int\n  ensures x > 1 ==> result > 1\n{ x }", "E_SYNTAX", 2, "!a"),
    ("=> in an ensures", "fn f(x: Int) -> Int\n  ensures x > 1 => result > 1\n{ x }", "E_SYNTAX", 2, "!a"), ("=> in a requires", "fn f(x: Int, y: Int) -> Int\n  requires x > 1 => y > 1\n{ x }", "E_SYNTAX", 2, "!a"),
    ("=> in parentheses", "fn f(x: Int) -> Int\n  ensures (x > 1 => result > 1)\n{ x }", "E_SYNTAX", 2, "!a"), ("=> in a test", "fn f(x: Int) -> Int { x }\ntest a: f(1) == 1 => f(2) == 2", "E_SYNTAX", 2, "!a"),
    ("=> in an invariant", "type Q {\n    a: Int,\n} invariant a > 1 => a > 2\nfn f(x: Int) -> Int { x }", "E_SYNTAX", 3, "!a"), ("implies", "fn f(x: Int) -> Int\n  ensures x > 1 implies result > 1\n{ x }", "E_SYNTAX", 2, "!a"),
    ("=> in a body", "fn f(x: Int) -> Bool { x > 1 => x > 2 }", "E_SYNTAX", 1, "!a"), ("=> in a lambda", "fn f(xs: List<Int>) -> Int\n  ensures xs.all(|x| x > 1 => x > 0)\n{ 1 }", "E_SYNTAX", 2, "!a"),
    ("invariant in a model", "model m {\n init [1]\n next |x| [x]\n invariant |x| x == 1\n}", "E_SYNTAX", 4, "always"),
    ("type of another size", "fn f(x: Int,\n     y: i32) -> Int { 1 }", "E_TYPE_SYNTAX", 2, "i32.*use Int"), ("map type", "fn f(x: HashMap<Str, Int>) -> Int { 1 }", "E_TYPE_SYNTAX", 1, "no maps: use List<Entry>"),
    ("Result", "fn f(x: Int) -> Result<Int, Str> { x }", "E_TYPE", 1, r"Ok\(x\).*effects fail"), ("a field twice", "type Q {\n    a: Int,\n    b: Int,\n    a: Str,\n}", "E_FORM", 4, "'a' is declared twice.*rename"),
    ("a constructor twice", P + "type S = Q(x: Int)\n    | P", "E_DUPLICATE", 3, "'P' is already defined"), ("unknown import", "import nowhere\nfn f() -> Int { 1 }", "E_IMPORT", 1, "nowhere"),
    ("type of a field", "type Q {\n    a: Int,\n    b: Foo,\n}", "E_TYPE_SYNTAX", 3, "Foo"), ("macro", "fn f(x: Int) -> Str { format!(\"{}\", x) }", "E_SYNTAX", 1, r"to_str\(n\)"),
    ("f-string", "fn f(x: Int) -> Str { f\"{x}\" }", "E_SYNTAX", 1, r"to_str\(n\)"), ("vec!", "fn f(x: Int) -> List<Int> { vec![x] }", "E_SYNTAX", 1, r"write `\[a, b\]`"),
    ("map literal", "fn f(x: Int) -> Int {\n    let m = {\"a\": 1}\n    x\n}", "E_SYNTAX", 2, "no maps: use a list of records"), ("record without a name", P + "fn f(x: Int) -> P { { a: x, b: \"\" } }", "E_SYNTAX", 2, r"name the type of the record: `P\(a: x\)`"),
    ("cast", "fn f(x: Int) -> Float { x as f64 }", "E_SYNTAX", 1, r"to_float\(x\)"), ("cast of an integer", "fn f(x: Int) -> Int { x as usize }", "E_SYNTAX", 1, "leave it out"),
    ("ternary", "fn f(x: Int) -> Int { x > 1 ? 2 : 3 }", "E_SYNTAX", 1, "write `if c { a } else { b }`"), ("question mark", "fn f(x: Int) -> Int effects fail { f(x)? }", "E_SYNTAX", 1, "error goes to the caller by itself"),
    ("power", "fn f(x: Int) -> Int { x ** 2 }", "E_SYNTAX", 1, r"`x \* x`"), ("dereference", "fn f(x: Int) -> Int { let y = 1 + *x; y }", "E_SYNTAX", 1, "no references"), ("&mut", "fn f(xs: &mut Vec<Int>) -> Int { 1 }", "E_SYNTAX", 1, "return the new one"),
    ("x++", "fn f(x: Int) -> Int {\n    var y = x\n    y++\n    y\n}", "E_SYNTAX", None, r"x \+= 1"), ("step", "fn f(n: Int) -> Int { for i in 0..n step 2 { } 1 }", "E_SYNTAX", 1, "counts in ones"), ("reversed range", "fn f(n: Int) -> Int { for i in (0..n).rev() { } 1 }", "E_SYNTAX", 1, "n - 1 - k"),
    ("enumerate without a pattern", "fn f(xs: List<Int>) -> Int { for x in xs.enumerate() { } 1 }", "E_UNBOUND", 1, r"for \(i, x\) in xs\.enumerate\(\)"),
    ("too many names", "fn f(p: (Int, Int)) -> Int {\n    let (a, b, c) = p\n    a\n}", "E_TYPE", 2, r"\(_, _, _\) does not fit \(Int, Int\).*each of the 2 values"),
    ("too few names", "fn f(ps: List<(Int, Int, Str)>) -> Int {\n    var s = 0\n    for (a, b) in ps { s += a }\n    s\n}", "E_TYPE", 3, r"\(_, _\) does not fit \(Int, Int, Str\)"),
    ("too few names in a lambda", "fn f(ps: List<(Int, Int, Str)>) -> List<Int> {\n    ps.map(|(a, b)| a)\n}", "E_TYPE", 2, r"\(_, _\) does not fit \(Int, Int, Str\)"),
    ("too few names in a case", "fn f(p: (Int, Int, Str)) -> Int {\n    match p { (a, b) => a }\n}", "E_TYPE", 2, r"does not fit \(Int, Int, Str\).*\(_, _, _\) =>"),
    ("no tuple", "fn f(n: Int) -> Int {\n    let (a, b) = n\n    a\n}", "E_TYPE", 2, r"\(_, _\) does not fit Int"), ("no such value", "fn f(p: (Int, Str)) -> Int { p.2 }", "E_UNBOUND", 1, r"has no `\.2`.*\.0 to \.1"),
    (".0 of a list", "fn f(xs: List<Int>) -> Int { xs.0 }", "E_TYPE", 1, r"needs a tuple.*xs\[0\]"), (".0 of a record", P + "fn f(p: P) -> Int { p.0 }", "E_UNBOUND", 2, "its fields are a, b"),
    ("tuple of one value", "fn f() -> Int { let x = (1,); 1 }", "E_SYNTAX", 1, "at least two values.*comma"), ("a tuple may not match", "fn f(p: (Int, Option<Int>)) -> Int {\n    let (a, Some(b)) = p\n    a\n}", "E_NONEXHAUSTIVE", 2, "else"),
    ("a missing tuple case", "fn f(p: (Int, Bool)) -> Int {\n    match p { (0, true) => 1, (_, false) => 2 }\n}", "E_NONEXHAUSTIVE", 2, r"\(_, _\)"), ("name used before it is there", "fn f() -> Int { let (a, b) = (1 + 2, a + 1); b }", "E_UNBOUND", 1, "'a'"),
    ("assign to a let pair", "fn f() -> Int {\n    let (a, b) = (1, 2)\n    (a, b) = (b, a)\n    a\n}", "E_SYNTAX", 3, "not a var"), ("+= for two", "fn f() -> Int {\n    var (a, b) = (1, 2)\n    (a, b) += (b, a)\n    a\n}", "E_SYNTAX", 3, "changes one variable"),
    ("pattern as a parameter", "fn f((a, b): (Int, Int)) -> Int { a }", "E_SYNTAX", 1, r"let \(a, b\) = p"), ("name for a tuple type", "type T = (Int, Int)\nfn f(p: T) -> Int { p.0 }", "E_SYNTAX", 1, "no second name.*declare a record"),
    ("assign to a field", P + "fn f(p: P) -> P {\n    var q = p\n    q.a = 2\n    q\n}", "E_SYNTAX", 4, r"build the new value"), ("while let", "fn f(xs: List<Int>) -> Int { while let Some(x) = xs.pop() { } 1 }", "E_SYNTAX", 1, r"xs\.last\(\)"),
    ("loop", "fn f(n: Int) -> Int { loop { break } 1 }", "E_SYNTAX", 1, "while true"), ("in as an operator", "fn f(xs: List<Int>) -> Int { if 1 in xs { 1 } else { 2 } }", "E_SYNTAX", 1, r"xs\.contains\(x\)"),
    ("not", "fn f(b: Bool) -> Bool { not b }", "E_SYNTAX", 1, r"!\(\.\.\.\)"), ("result type of a lambda", "fn f(xs: List<Int>) -> Bool { let g = |x: Int| -> Bool { x > 1 }; xs.any(g) }", "E_SYNTAX", 1, "leave out `-> T`"),
    ("enum", "enum E { A, B(Int) }", "E_SYNTAX", 1, r"type E = A \| B\(value: Int\)"), ("impl", P + "impl P {\n    fn f(self) -> Int { 1 }\n}", "E_SYNTAX", 2, r"fn f\(p: P\)"), ("constant", "const LIMIT: Int = 5", "E_SYNTAX", 1, r"fn limit\(\) -> Int"),
    ("use", "use std::collections::HashMap;", "E_SYNTAX", 1, "import name"), ("def", "def f(x):", "E_SYNTAX", 1, "fn name"), ("Vec::new", "fn f() -> List<Int> { Vec::new() }", "E_SYNTAX", 1, r"write `\[\]`"), ("True", "fn f() -> Bool { True }", "E_UNBOUND", 1, "write `true`"),
    ("length", "fn f(xs: List<Int>) -> Int { xs.length() }", "E_UNBOUND", 1, r"write len\(x\)"), ("iter", "fn f(xs: List<Int>) -> List<Int> { xs.iter().map(|x| x + 1) }", "E_UNBOUND", 1, r"leave out `\.iter\(\)`"), ("unwrap", "fn f(o: Option<Int>) -> Int { o.unwrap() }", "E_UNBOUND", 1, "unwrap_or"),
    ("a type in small letters", "\ntype big_p { a: Int }", "E_FORM", 2, "write `BigP`"),
    ("a constructor in small letters", "type S =\n    A(x: Int)\n    | b", "E_FORM", 3, "write `B`"),
    ("a variable in capitals in a pattern", "fn f(o: Option<Int>) -> Int {\n    match o { Some(X) => X, None => 0 }\n}", "E_TYPE", 2, "small letter"),
    ("a misspelled constructor in a pattern", "fn f(o: Option<Option<Int>>) -> Int {\n    match o { Some(Nonne) => 1, _ => 0 }\n}", "E_TYPE", 2, "None"),
    ("0x without digits", "fn f() -> Int { 0x }", "E_SYNTAX", 1, "0x1f"), ("a power as a character", "fn f(x: Int) -> Int { x² }", "E_SYNTAX", 1, "letters, digits"),
    ("number added to a string", "fn f(x: Int) -> Str { \"a\" + x }", "E_TYPE", 1, r"to_str\(x\)"), ("characters of a string", "fn f(s: Str) -> Bool { s.all(|c| c == \"a\") }", "E_TYPE", 1, r"s\.chars\(\)"),
    ("no case for the rest", "fn f(n: Int) -> Int {\n    match n { 1 => 2, 2 => 3 }\n}", "E_NONEXHAUSTIVE", 2, "last case: `_ => ...`"), ("a guard may be false", S + "fn f(s: S) -> Int { match s { A(x) if x > 1 => 1, B => 2, C => 3 } }", "E_NONEXHAUSTIVE", 2, r"other values of A\(_\).*add the case `A\(_\)"),
    ("a constructor is missing", S + "fn f(s: S) -> Int { match s { A(1) => 1, A(_) => 2, B => 3 } }", "E_NONEXHAUSTIVE", 2, "does not handle: C.*add `C => ...`"), ("a constructor is missing in the second value", S + "fn f(s: S, n: Int) -> Int { match (n, s) { (1, A(_)) => 1, (_, B) => 2, (2, _) => 3 } }", "E_NONEXHAUSTIVE", 2, "last case"),
    ("the same case twice", "fn f(n: Int) -> Int {\n    match n {\n        1 | 2 => 2,\n        2 => 3,\n        _ => 4,\n    }\n}", "E_REDUNDANT_CASE", 4, "never match"), ("a case inside a range", "fn f(n: Int) -> Int {\n    match n {\n        1..=9 => 2,\n        4 | 5 => 3,\n        _ => 4,\n    }\n}", "E_REDUNDANT_CASE", 4, "never match"),
    ("an empty range", "fn f(n: Int) -> Int { match n { 9..=1 => 2, _ => 4 } }", "E_REDUNDANT_CASE", 1, "smaller end first"), ("a string in a match on numbers", "fn f(n: Int) -> Int {\n    match n {\n        \"a\" => 2,\n        _ => 4,\n    }\n}", "E_TYPE", 3, "Int with Str"),
    ("fields with names", P + "fn f(p: P) -> Int { match p { P { a, b } => a } }", "E_SYNTAX", 2, r"write P\(a, b\)"), ("different variables", S + "fn f(s: S) -> Int { match s { A(x) | B => 1, C => 2 } }", "E_FORM", 2, "same variables"),
    ("different variables of several values", "fn f(a: Option<Int>, b: Option<Int>) -> Int {\n    match (a, b) { (Some(x), _) | (_, Some(y)) => 1, _ => 2 }\n}", "E_FORM", 2, "same variables"), ("let else without an end", "fn f(o: Option<Int>) -> Int {\n    let Some(x) = o else { 3 }\n    x\n}", "E_FORM", 2, "return, break, continue or fail"),
    ("let of a case", "fn f(o: Option<Int>) -> Int {\n    let Some(x) = o\n    x\n}", "E_NONEXHAUSTIVE", 2, "else"), ("return inside an expression", "fn f(n: Int) -> Int { 1 + (match n { 1 => 2, _ => return 3 }) }", "E_SYNTAX", 1, "compute the value first"),
    ("a brace is missing", "fn f(n: Int) -> Int {\n    if n > 1 { 1 } else { 2\n}\n\nfn g(n: Int) -> Int { n }\n\ntest a: g(1) == 1\ntest b: g(1) == 1\n", "E_SYNTAX", 3, "'}' is missing.*line 1"), ("a bracket is missing", "fn f(xs: List<Int>) -> Int {\n    xs[1 + 2\n}\n\nfn g(n: Int) -> Int {\n    let a = 1\n    a\n}\n", "E_SYNTAX", None, "expected"),
    ("private function", None, "E_PRIVATE", 2, "declare it `pub`"), ("variable of the outer function", "fn f(n: Int) -> Int {\n    fn g(k: Int) -> Int { k + n }\n    g(1)\n}", "E_UNBOUND", 2, "pass the value as a parameter"),
]
SEVERAL = """fn days(year: Int, month: Int) -> Int {
    match month {
        2 => if year % 4 == 0 { 29 } else { 28 },
        9 as i32 => 30,
        _ => 31
    }
}

fn parse(date: Str) -> Option<HashMap> {
    let mut parts = date.split("-")
    let r = format!("{}", parts)
    let k = parts.len() > 2 ? 1 : 2
    parts = parts.push("x")
    None
}

enum E { A }

fn last(n: Int) -> Int {
    n ** 2
}
"""
SEVERAL_LINES = [4, 11, 12, 17, 20]
TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|[A-Za-z_]\w*|\d+(?:\.\d+)?|->|=>|==|!=|<=|>=|&&|\|\||\.\.|::|\S|\n[ ]*|[ ]+')


class Slow(Exception): pass


def alarm(*_): raise Slow()


def errors(path):
    """(errors, warnings, results of the tests), without a traceback for anything that Axon should report itself."""
    import axon as A
    try: mod = A.load_file(path)
    except A.AxError as e: return (e.d.get("syntax_errors") or [e.d]), [], []
    A.CURRENT["mod"] = mod; ck = A.Checker(mod); ck.check(); errs = A.add_lines([dict(e) for e in ck.errors], mod)
    return errs, ck.warnings, [] if errs else [A.run_unit_test(mod, *t)["status"] for t in mod.tests]


def write(d, name, text):
    p = os.path.join(d, re.sub(r"\W+", "_", name) + ".axs")
    with open(p, "w") as f: f.write(text)
    return p


def table(d):
    bad = []
    for name, src, warning in GOOD:
        try: errs, warns, tests = errors(write(d, name, src))
        except Exception as e: errs, warns, tests = [{"code": "crash", "message": repr(e)}], [], []
        codes = {w["code"] for w in warns} & {"W_RUST_SYNTAX"}
        if errs or tests != ["passed"] or codes != ({warning} if warning else set()): bad.append({"case": name, "got": str(errs or (tests, sorted(codes)))[:300]})
    write(d, "low", "module low\nfn hidden(n: Int) -> Int { n }\npub fn shown(n: Int) -> Int { n }\n")
    for name, src, code, line, words in BAD:
        src = src or "import low\nfn f(n: Int) -> Int { low.shown(n) + low.hidden(n) }"
        try: errs = errors(write(d, name, src))[0]
        except Exception as e: errs = [{"code": "crash", "message": repr(e)}]
        got = [(e.get("code"), e.get("line"), f"{e.get('message')} | {e.get('fix')}") for e in errs]
        if not got or got[0][0] != code or line and got[0][1] != line or not got[0][1] or not re.search(words, got[0][2], re.S) or len(got) > 1 and name != "impl": bad.append({"case": name, "got": str(got)[:400]})
    lines = [e.get("line") for e in errors(write(d, "several", SEVERAL))[0]]
    if lines != SEVERAL_LINES: bad.append({"case": "several mistakes", "got": f"lines {lines} instead of {SEVERAL_LINES}"})
    return bad


def mistake(a):
    path, seed, d = a; r = random.Random(f"{os.path.basename(path)}:{seed}")
    with open(path) as f: t = TOKEN.findall(f.read())
    i = r.choice([i for i, x in enumerate(t) if x.strip() and not x.startswith("//")]); line = "".join(t[:i]).count("\n") + 1; k = r.random()
    t[i] = "" if k < .4 else t[r.choice([i for i, x in enumerate(t) if x.strip() and not x.startswith("//")])] if k < .8 else t[i] + " " + t[i]
    p = write(d, f"{os.path.basename(path)[:-4]}_{seed}", "".join(t)); signal.signal(signal.SIGALRM, alarm); signal.alarm(20)
    import axon as A
    try: A.load_file(p); return None  # accepted, or an error that the checker finds later
    except A.AxError as e:
        errs = e.d.get("syntax_errors") or [e.d]
        if not all(x.get("line") for x in errs): return {"case": p, "got": "no line: " + str(errs)[:300]}
        return len(errs), abs(errs[0]["line"] - line)
    except Slow: return {"case": p, "got": "takes more than 20 s"}
    except Exception as e: return {"case": p, "got": repr(e)[:300]}
    finally: signal.alarm(0)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=25); ap.add_argument("--jobs", type=int, default=6); a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="axon-mistakes-") as d:
        bad = table(d); files = [f for f in sorted(glob.glob(os.path.join(HERE, "examples", "*.axs"))) if os.path.getsize(f) < 9000]
        for f in files: write(d, os.path.basename(f)[:-4], open(f).read())  # for the imports of the copies
        with cf.ProcessPoolExecutor(a.jobs) as ex: res = [x for x in ex.map(mistake, [(f, s, d) for f in files for s in range(a.n)], chunksize=8) if x]
    bad += [x for x in res if isinstance(x, dict)]; res = [x for x in res if isinstance(x, tuple)]; n = len(res)
    one, near = sum(x[0] == 1 for x in res) / n, sum(x[1] <= 1 for x in res) / n
    if one < ONE: bad.append({"case": "random mistakes", "got": f"{one:.1%} give exactly one error"})
    if near < NEAR: bad.append({"case": "random mistakes", "got": f"{near:.1%} are reported at most one line away"})
    what = f"{len(GOOD) + len(BAD)} habits; {n} random mistakes: {one:.1%} give one error, {near:.1%} at most one line away"
    print(json.dumps({"ok": not bad, "summary": ("OK: " if not bad else f"FAIL ({len(bad)}): ") + what, "failures": bad[:20]}, indent=1, ensure_ascii=False))
    return 0 if not bad else 1


if __name__ == "__main__": sys.exit(main())
