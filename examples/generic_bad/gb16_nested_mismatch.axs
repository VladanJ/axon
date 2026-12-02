// Expected error: E_TYPE — List<Tree<Str>> does not match List<Tree<Int>>.
module gb16

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn sizes(ts: List<Tree<Int>>) -> Int { ts.len() }

fn f(xs: List<Tree<Str>>) -> Int { sizes(xs) }
