// Expected error: E_TYPE_SYNTAX — `Tree` takes one type argument; a bare generic name is not a type.
module gb1

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(x: Tree) -> Int { 0 }
