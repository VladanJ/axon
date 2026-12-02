// Expected error: E_TYPE — `JNull` is a constructor of Json, not of Tree.
module gb7

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

type Json = JNull | JInt(v: Int)

fn size(t: Tree<Int>) -> Int {
    match t {
        JNull => 0,
        Node(l, v, r) => 1
    }
}
