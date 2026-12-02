// Expected error: E_NONEXHAUSTIVE — a match on Tree that handles only Leaf.
module gb5

type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)

fn size(t: Tree<Int>) -> Int {
    match t {
        Leaf => 0
    }
}
