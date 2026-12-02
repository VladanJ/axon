// More surface-syntax features: inferred list types, while with flags, chars, records, method calls.
type Point { x: Int, y: Int }
fn squares(n: Int) -> List<Int>
    requires n >= 0 && n <= 30
    domain n in 0..30
{
    var xs = []
    for i in 0..n { xs.push(i * i) }
    xs
}
fn first_neg(xs: List<Int>) -> Int {
    var i = 0
    var found = -1
    var done = false
    while !done && i < xs.len() {
        if xs[i] < 0 { found = i; done = true }
        i += 1
    }
    found
}
fn caesar(s: Str, k: Int) -> Str
    requires k >= 0 && k <= 25
{
    var out = ""
    for c in s.chars() {
        if c.is_lower() { out = out + str_from_code('a'.code() + (c.code() - 'a'.code() + k) % 26) }
        else { out = out + c }
    }
    out
}
fn norm1(p: Point) -> Int
requires p.x >= -4611686018427387904 && p.x <= 4611686018427387903 &&
          p.y >= -4611686018427387904 && p.y <= 4611686018427387903
{ abs(p.x) + abs(p.y) }

fn twice(n: Int) -> Int
requires n >= -4611686018427387904 && n <= 4611686018427387903
{ n * 2 }
fn words(s: Str) -> List<Str> { s.split(" ").filter(|w| w != "") }
fn idx(xs: List<Int>, v: Int) -> Int { xs.find(v).unwrap_or(-1) }
test sq { let s = squares(4); s == [0, 1, 4, 9] }
test fn1: first_neg([3, -1, -2]) == 1
test cz: caesar("xyz-a", 3) == "abc-d"
test dm: div(-7, 2) == -4 && mod(-7, 2) == 1 && -7 / 2 == -3 && -7 % 2 == -1
test rec: norm1(Point(x: -3, y: 4)) == 7
test meth: 5.twice() == 10
test ws: words(" a  b ") == ["a", "b"]
test fd: idx([4, 5, 6], 6) == 2 && idx([1], 9) == -1
test rg: range(2, 5) == [2, 3, 4]
