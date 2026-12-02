// Expected error: E_TYPE — a Tree<Str> passed where a Tree<Int> is required.
module gb3

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn size_int(t: Tree<Int>) -> Int { 1 }

fn f(x: Tree<Str>) -> Int { size_int(x) }
