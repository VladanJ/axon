// Expected error: E_TYPE — Node's field needs T (= Int from the argument), not a Str.
module gb4

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(t: Tree<Int>) -> Int { 0 }

test t: f(Node(Leaf, "x", Leaf)) == 0
