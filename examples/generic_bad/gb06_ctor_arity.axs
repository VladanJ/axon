// Expected error: E_ARITY — Node has 3 fields; the call gives 2 arguments.
module gb6

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(t: Tree<Int>) -> Int { 0 }

test t: f(Node(Leaf, 1)) == 0
