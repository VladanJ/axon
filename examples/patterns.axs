// Patterns in `match`, `if let` and `let ... else`, slices and `a..=b` (v0.106).
module patterns

type Expr = Num(n: Int) | Add(a: Expr, b: Expr) | Mul(a: Expr, b: Expr) | Neg(e: Expr)
type Point { x: Int, y: Int }

// Numbers, `|`, ranges and guards. The contract is proved.
fn days(year: Int, month: Int) -> Int
    requires year >= 1 && year <= 9999
    ensures result >= 0 && result <= 31
    ensures (result == 0) == (month < 1 || month > 12)
{
    match month {
        2 if year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        1..=12 => 31,
        _ => 0,
    }
}

// Strings; the ranges are everything there is, so no `_` is needed.
fn grade(points: Int) -> Str
    ensures match result { "A" => points >= 90, "B" => points >= 80 && points < 90, _ => points < 80 }
{
    match points { 90.. => "A", 80..90 => "B", ..80 => "C" }
}

// Several values at once.
fn fizzbuzz(n: Int) -> Str {
    match (n % 3, n % 5) { (0, 0) => "FizzBuzz", (0, _) => "Fizz", (_, 0) => "Buzz", _ => to_str(n) }
}

// Patterns in patterns: the first case that fits counts.
fn simplify(e: Expr) -> Expr {
    match e {
        Add(Num(0), x) | Add(x, Num(0)) => simplify(x),
        Mul(Num(0), _) | Mul(_, Num(0)) => Num(0),
        Mul(Num(1), x) | Mul(x, Num(1)) => simplify(x),
        Neg(Neg(x)) => simplify(x),
        Add(a, b) => Add(simplify(a), simplify(b)),
        Mul(a, b) => Mul(simplify(a), simplify(b)),
        Neg(x) => Neg(simplify(x)),
        Num(_) => e,
    }
}

fn place(p: Point) -> Str {
    match p { Point(0, 0) => "origin", Point(_, 0) => "x axis", Point(0, _) => "y axis", Point(x, y) if x == y => "diagonal", _ => "plane" }
}

// "12-34" is Some(46). `let ... else` leaves the function where the pattern does not fit.
fn sum_of_range(s: Str) -> Option<Int> {
    let Some(i) = s.find("-") else { return None }
    let Some(a) = s[..i].parse_int() else { return None }
    let Some(b) = s[i + 1..].parse_int() else { return None }
    if a < -1000000 || a > 1000000 || b < -1000000 || b > 1000000 { return None }
    Some(a + b)
}

// A case may leave the loop or the function.
fn days_before(year: Int, month: Int) -> Int
    requires year >= 1 && year <= 9999
{
    var sum = 0
    for m in 1..=12 {
        if m >= month { break }
        sum += match days(year, m) { 0 => return -1, d => d }
    }
    sum
}

fn vowels(s: Str) -> Int {
    var n = 0
    for c in s { match c { "a" | "e" | "i" | "o" | "u" => { n += 1 } _ => {} } }
    n
}

fn first_word(line: Str) -> Str { if let Some(i) = line.find(" ") { line[..i] } else { line } }

test days: [days(2024, 2), days(1900, 2), days(2000, 2), days(2023, 13), days(2023, 11)] == [29, 28, 29, 0, 30]
test grades: [grade(95), grade(90), grade(80), grade(-3)] == ["A", "A", "B", "C"]
test fizz: range(1, 16).map(|n| fizzbuzz(n)).join(" ") == "1 2 Fizz 4 Buzz Fizz 7 8 Fizz Buzz 11 Fizz 13 14 FizzBuzz"
test simple: simplify(Add(Mul(Num(1), Neg(Neg(Num(7)))), Num(0))) == Num(7)
test places: [Point(0, 0), Point(3, 0), Point(0, 3), Point(4, 4), Point(1, 2)].map(|p| place(p)) == ["origin", "x axis", "y axis", "diagonal", "plane"]
test sums: [sum_of_range("12-34"), sum_of_range("12"), sum_of_range("a-1"), sum_of_range("1-")] == [Some(46), None, None, None]
test before: [days_before(2024, 1), days_before(2024, 3), days_before(2023, 13)] == [0, 60, 365]
test vowels: vowels("education") == 5
test words: [first_word("let it be"), first_word("one")] == ["let", "one"]
