// Invariants of types (v0.109): a rule about data is written once, next to the data, and holds for every value of the type,
// also in code that somebody adds later without knowing the rule.
module invariants

type Item { price: Int, qty: Int }
  invariant price >= 0 && price <= 1000000
  invariant qty > 0 && qty <= 1000

// `total` could always be computed. It is stored, so a rule has to keep it true.
type Cart { items: List<Item>, total: Int }
  invariant items.len() <= 100
  invariant total == sum_of(items)

type Booking = Free | Held(from: Int, to: Int) invariant from < to | Paid(from: Int, to: Int, cents: Int)
  invariant from < to
  invariant cents > 0

// The keys of the left part are smaller and those of the right part larger, everywhere in the tree.
type Tree = Leaf | Node(left: Tree, key: Int, right: Tree) invariant all_below(left, key) && all_above(right, key)

fn sum_of(items: List<Item>) -> Int {
    var total = 0
    for x in items { total += x.price * x.qty }
    total
}

fn all_below(t: Tree, k: Int) -> Bool {
    match t { Leaf => true, Node(left, key, right) => key < k && all_below(left, k) && all_below(right, k) }
}

fn all_above(t: Tree, k: Int) -> Bool {
    match t { Leaf => true, Node(left, key, right) => key > k && all_above(left, k) && all_above(right, k) }
}

fn add(c: Cart, x: Item) -> Option<Cart> {
    if c.items.len() >= 100 { return None }
    Some(Cart(items: c.items.push(x), total: c.total + x.price * x.qty))
}

fn insert(t: Tree, k: Int) -> Tree {
    match t {
        Leaf => Node(left: Leaf, key: k, right: Leaf),
        Node(left, key, right) =>
            if k < key { Node(left: insert(left, k), key: key, right: right) }
            else if k > key { Node(left: left, key: key, right: insert(right, k)) }
            else { t }
    }
}

// The rule about `from` and `to` is known here, so no `requires` has to repeat it.
fn nights(b: Booking) -> Int
ensures result >= 0
{
    match b {
        Free => 0,
        Held(from, to) => if from >= 0 { to - from } else { 0 },
        Paid(from, to, cents) => if from >= 0 { to - from } else { 0 }
    }
}

fn longer(b: Booking) -> Booking {
    match b {
        Free => Free,
        Held(from, to) => if to < 1000 { Held(from: from, to: to + 1) } else { b },
        Paid(from, to, cents) => b
    }
}

test added: add(Cart([], 0), Item(price: 250, qty: 2)) == Some(Cart([Item(price: 250, qty: 2)], 500))
test wrong_total fails E_TYPE_INVARIANT: Cart([Item(price: 250, qty: 2)], 250)
test no_nights fails E_TYPE_INVARIANT: Held(from: 3, to: 3)
test in_order: insert(insert(insert(Leaf, 2), 1), 3) == Node(left: Node(left: Leaf, key: 1, right: Leaf), key: 2, right: Node(left: Leaf, key: 3, right: Leaf))
test out_of_order fails E_TYPE_INVARIANT: Node(left: Node(left: Leaf, key: 5, right: Leaf), key: 2, right: Leaf)
