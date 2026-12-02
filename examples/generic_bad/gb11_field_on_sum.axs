// Expected error: E_TYPE — field access on a multi-constructor type (Tree has Leaf and Node).
module gb11

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(t: Tree<Int>) -> Int { t.value }
