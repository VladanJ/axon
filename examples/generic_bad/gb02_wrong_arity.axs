// Expected error: E_TYPE_SYNTAX — wrong number of type arguments (two for a one-parameter type).
module gb2

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn f(x: Tree<Int, Str>) -> Int { 0 }
