// ToDo P1-4 part 2 (v0.79): function types and values — the must-check suite. Every function
// here checks, runs, transpiles to Rust (`Rc<dyn Fn>`), and its tests pass in both backends.
//   - function types: Fn(Int, Int) -> Int (pure: function types carry no effects)
//   - lambdas as values: |x: Int| x + 1, or |x| ... where a function type is expected
//     (a parameter of type Fn, a `let` annotation, the return type)
//   - named pure functions as values: apply(inc, 3)
//   - closures over immutable values: adder(n) returns |x| x + n
//   - calls through a value: f(x) where f: Fn(Int) -> Int
//   - map/filter/fold/any/all/count/position accept any function value of the right shape
module fn_values

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn inc(x: Int) -> Int
requires x < 1000000 && x > -1000000
{ x + 1 }

fn is_even(x: Int) -> Bool { x % 2 == 0 }

fn add(a: Int, b: Int) -> Int
requires a < 1000000 && a > -1000000 && b < 1000000 && b > -1000000
{ a + b }

// 1. a function parameter, called directly
fn apply(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }

// 2. called twice
fn twice(f: Fn(Int) -> Int, x: Int) -> Int { f(f(x)) }

// 3. a closure over a parameter, returned
fn adder(n: Int) -> Fn(Int) -> Int
requires n < 1000 && n > -1000
{ |x| x + n }

// 4. composition: the result type types the untyped lambda
fn compose(f: Fn(Int) -> Int, g: Fn(Int) -> Int) -> Fn(Int) -> Int { |x| g(f(x)) }

// 5. currying: a function returning a function returning a function
fn curry_add(a: Int) -> Fn(Int) -> Fn(Int) -> Int
requires a < 1000 && a > -1000
{ |b| |c| a + b + c }

// 6. typed lambdas in both branches of an if
fn pick(up: Bool) -> Fn(Int) -> Int {
    if up { |x: Int| x + 1 } else { |x: Int| x - 1 }
}

// 7. a contract that calls the function parameter
fn apply_checked(f: Fn(Int) -> Int, x: Int) -> Int
ensures result == f(x)
{ f(x) }

// 8. two-argument function values and fold
fn fold_with(xs: List<Int>, init: Int, f: Fn(Int, Int) -> Int) -> Int { xs.fold(init, f) }

// 9-14. every HOF builtin with a function value instead of a literal lambda
fn map_with(xs: List<Int>, f: Fn(Int) -> Int) -> List<Int> { xs.map(f) }
fn keep(xs: List<Int>, p: Fn(Int) -> Bool) -> List<Int> { xs.filter(p) }
fn any_with(xs: List<Int>, p: Fn(Int) -> Bool) -> Bool { xs.any(p) }
fn all_with(xs: List<Int>, p: Fn(Int) -> Bool) -> Bool { xs.all(p) }
fn count_with(xs: List<Int>, p: Fn(Int) -> Bool) -> Int { xs.count(p) }
fn find_with(xs: List<Int>, p: Fn(Int) -> Bool) -> Option<Int> { xs.position(p) }

// 15. generic higher-order functions: the lambda's parameter type comes from the other arguments
fn map_tree<A, B>(t: Tree<A>, f: Fn(A) -> B) -> Tree<B> {
    match t {
        Leaf => Leaf,
        Node(l, v, r) => Node(left: map_tree(l, f), value: f(v), right: map_tree(r, f))
    }
}

fn fold_tree<A>(t: Tree<A>, init: Int, f: Fn(Int, A) -> Int) -> Int {
    match t {
        Leaf => init,
        Node(l, v, r) => fold_tree(r, f(fold_tree(l, init, f), v), f)
    }
}

fn map_list<A, B>(xs: List<A>, f: Fn(A) -> B) -> List<B> {
    if xs.len() == 0 { [] } else { cons(f(xs[0]), map_list(xs.slice(1, xs.len()), f)) }
}

// 16. a generic function whose lambda captures a value of the rigid type parameter
fn keep_equal<T>(xs: List<T>, x: T) -> Int { xs.count(|y| y == x) }

fn tree3(a: Int, b: Int, c: Int) -> Tree<Int> {
    Node(left: Node(left: Leaf, value: a, right: Leaf), value: b, right: Node(left: Leaf, value: c, right: Leaf))
}

fn tree_sum(t: Tree<Int>) -> Int { fold_tree(t, 0, |acc, v| acc + v) }

// 17. all of it together, with a `let`-annotated lambda and named functions as values
fn demo(x: Int) -> Int
requires x < 1000 && x > -1000
{
    let add3 = adder(3)
    let dbl: Fn(Int) -> Int = |y| y * 2
    let both = compose(f: add3, g: dbl)
    let t = map_tree(tree3(x, 1, 2), |v| v + 1)
    tree_sum(t) + both(x) + apply(inc, x) + twice(dbl, 1) + [1, 2].map(add3).sum()
}

test apply_named: apply(inc, 41) == 42
test apply_lambda: apply(|x| x * 3, 5) == 15
test twice_closure: twice(adder(10), 1) == 21
test compose_order: compose(f: adder(1), g: |x| x * 10)(2) == 30
test curry: curry_add(1)(2)(3) == 6
test pick_up: pick(true)(5) == 6
test pick_down: pick(false)(5) == 4
test checked: apply_checked(|x| x - 7, 10) == 3
test fold_sum: fold_with([1, 2, 3, 4], 0, add) == 10
test fold_lambda: fold_with([1, 2, 3], 1, |a, b| a * b) == 6
test map_named: map_with([1, 2, 3], inc) == [2, 3, 4]
test keep_even: keep([1, 2, 3, 4], is_even) == [2, 4]
test any_even: any_with([1, 3, 4], is_even)
test all_even: !all_with([2, 3], is_even)
test count_even: count_with([2, 4, 5], is_even) == 2
test find_even: find_with([1, 3, 6, 8], is_even) == Some(2)
test tree_map: tree_sum(map_tree(tree3(1, 2, 3), |v| v * 10)) == 60
test tree_to_bool: fold_tree(map_tree(tree3(1, 2, 3), is_even), 0, |acc, b| if b { acc + 1 } else { acc }) == 1
test list_map_generic: map_list(["a", "bb"], |s| s.len()) == [1, 2]
test keep_equal_str: keep_equal(["a", "b", "a"], "a") == 2
test demo_1: demo(1) == 7 + 8 + 2 + 4 + 9
