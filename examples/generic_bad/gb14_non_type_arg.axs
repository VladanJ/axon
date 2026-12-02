// Expected error: E_SYNTAX — a type argument must be a type, not a literal.
module gb14

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(x: Tree<5>) -> Int { 0 }
