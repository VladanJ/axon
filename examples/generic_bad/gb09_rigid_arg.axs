// Expected error: E_TYPE — the caller's rigid T does not match the callee's required Tree<Int>.
module gb9

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn sum_int(t: Tree<Int>) -> Int { 0 }

fn f<T>(t: Tree<T>) -> Int { sum_int(t) }
