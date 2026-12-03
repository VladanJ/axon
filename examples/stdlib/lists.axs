// The list library from stdlib.axs (v0.65 split, ToDo P1-3). Every function is `pub`: the
// importing module calls them qualified (`lists.reverse(...)`). v0.80 (ToDo P1-4 part 3): the
// functions that order their elements declare `T: Ord` (it was inferred before; same hashes).
module lists


pub fn reverse<T>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { reverse(xs.slice(1, xs.len())).push(xs[0]) }
}

// v0.79 (ToDo P1-4 part 2): one filtering recursion, parameterized by a function value, replaces
// the three copies that member, count and remove each spelled out
pub fn keep_if<T>(xs: List<T>, p: Fn(T) -> Bool) -> List<T> {
    if xs.len() == 0 { [] } else if p(xs[0]) { cons(xs[0], keep_if(xs.slice(1, xs.len()), p)) } else { keep_if(xs.slice(1, xs.len()), p) }
}

pub fn member<T>(xs: List<T>, x: T) -> Bool { keep_if(xs, |y| y == x).len() > 0 }

pub fn count<T>(xs: List<T>, x: T) -> Int
ensures result >= 0
{ keep_if(xs, |y| y == x).len() }

pub fn take<T>(xs: List<T>, k: Int) -> List<T>
requires k >= 0
{
    if k <= 0 || xs.len() == 0 { [] } else if k >= xs.len() { xs } else { xs.slice(0, k) }
}

pub fn drop<T>(xs: List<T>, k: Int) -> List<T>
requires k >= 0
{
    if k <= 0 { xs } else if k >= xs.len() { [] } else { xs.slice(k, xs.len()) }
}

pub fn append<T>(a: List<T>, b: List<T>) -> List<T>
ensures result.len() == a.len() + b.len()
{
    if a.len() == 0 { b } else { cons(a[0], append(a.slice(1, a.len()), b)) }
}

pub fn remove<T>(xs: List<T>, x: T) -> List<T> { keep_if(xs, |y| y != x) }

pub fn dedup<T>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { cons(xs[0], dedup(remove(xs.slice(1, xs.len()), xs[0]))) }
}

pub fn max2<T: Ord>(a: T, b: T) -> T
ensures result >= a && result >= b
{ if a > b { a } else { b } }

pub fn min2<T: Ord>(a: T, b: T) -> T
ensures result <= a && result <= b
{ if a < b { a } else { b } }

pub fn clamp<T: Ord>(x: T, lo: T, hi: T) -> T
requires lo <= hi
ensures result >= lo && result <= hi
{ if x < lo { lo } else if x > hi { hi } else { x } }

// v0.79: one reduction replaces the two copies in max and min
pub fn reduce<T>(xs: List<T>, f: Fn(T, T) -> T) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { f(xs[0], reduce(xs.slice(1, xs.len()), f)) } }

pub fn max<T: Ord>(xs: List<T>) -> T
requires xs.len() > 0
{ reduce(xs, |a, b| max2(a, b)) }

pub fn min<T: Ord>(xs: List<T>) -> T
requires xs.len() > 0
{ reduce(xs, |a, b| min2(a, b)) }

pub fn is_sorted<T: Ord>(xs: List<T>) -> Bool {
    if xs.len() <= 1 { true } else if xs[0] > xs[1] { false } else { is_sorted(xs.slice(1, xs.len())) }
}

pub fn last<T>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else { last(xs.slice(1, xs.len())) } }

pub fn init<T>(xs: List<T>) -> List<T>
requires xs.len() > 0
{ if xs.len() == 1 { [] } else { cons(xs[0], init(xs.slice(1, xs.len()))) } }

pub fn flatten<T>(xss: List<List<T>>) -> List<T> {
    if xss.len() == 0 { [] } else { cat(xss[0], flatten(xss.slice(1, xss.len()))) }
}

pub fn replicate<T>(x: T, n: Int) -> List<T>
requires n >= 0
{ if n <= 0 { [] } else { cons(x, replicate(x, n - 1)) } }

pub fn intersperse<T>(xs: List<T>, sep: T) -> List<T> {
    if xs.len() == 0 { [] } else if xs.len() == 1 { xs } else { cons(xs[0], cons(sep, intersperse(xs.slice(1, xs.len()), sep))) }
}

pub fn insert<T: Ord>(x: T, xs: List<T>) -> List<T> {
    if xs.len() == 0 { [x] } else if x <= xs[0] { cons(x, xs) } else { cons(xs[0], insert(x, xs.slice(1, xs.len()))) }
}

pub fn sort<T: Ord>(xs: List<T>) -> List<T> {
    if xs.len() == 0 { [] } else { insert(xs[0], sort(xs.slice(1, xs.len()))) }
}

pub fn merge<T: Ord>(a: List<T>, b: List<T>) -> List<T> {
    if a.len() == 0 { b } else if b.len() == 0 { a } else if a[0] <= b[0] { cons(a[0], merge(a.slice(1, a.len()), b)) } else { cons(b[0], merge(a, b.slice(1, b.len()))) }
}
