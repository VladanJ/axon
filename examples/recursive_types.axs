// Types that contain lists of themselves: trees, a syntax tree, a state with its history.
type Tree { value: Int, children: List<Tree> }

pub fn size(t: Tree) -> Int
ensures result >= 1
{ 1 + sizes(t.children) }

fn sizes(ts: List<Tree>) -> Int
ensures result >= 0
{ if ts.len() == 0 { 0 } else { size(ts[0]) + sizes(ts.slice(1, ts.len())) } }

pub fn height(t: Tree) -> Int
ensures result >= 1
{ 1 + t.children.fold(0, |m, c| max(m, height(c))) }

pub fn mirror(t: Tree) -> Tree
ensures size(result) == size(t)
{ Tree(value: t.value, children: t.children.map(|c| mirror(c)).reverse()) }

pub fn values(t: Tree) -> List<Int>
ensures result.len() == size(t)
{
    var out = [t.value]
    for c in t.children { out = out + values(c) }
    out
}

test mirror_twice: mirror(mirror(Tree(1, [Tree(2, []), Tree(3, [Tree(4, [])])]))) == Tree(1, [Tree(2, []), Tree(3, [Tree(4, [])])])
test size_4: size(Tree(1, [Tree(2, []), Tree(3, [Tree(4, [])])])) == 4
test order: values(mirror(Tree(1, [Tree(2, []), Tree(3, [Tree(4, [])])]))) == [1, 3, 4, 2]
test height_3: height(Tree(1, [Tree(2, []), Tree(3, [Tree(4, [])])])) == 3

type Expr = Num(n: Int) | Name(s: Str) | Call(f: Str, args: List<Expr>) | Do(body: List<Stmt>)
type Stmt = Set(name: Str, e: Expr) | When(c: Expr, yes: List<Stmt>, no: List<Stmt>)

pub fn names(e: Expr) -> Int
ensures result >= 0
{
    match e {
        Num(n) => 0,
        Name(s) => 1,
        Call(f, args) => 1 + args.fold(0, |k, a| k + names(a)),
        Do(body) => body.fold(0, |k, s| k + names_of(s))
    }
}

fn names_of(s: Stmt) -> Int
ensures result >= 0
{
    match s {
        Set(n, e) => 1 + names(e),
        When(c, yes, no) => names(c) + yes.fold(0, |k, x| k + names_of(x)) + no.fold(0, |k, x| k + names_of(x))
    }
}

test names_5: names(Call("f", [Name("x"), Do([Set("y", Num(1)), When(Name("c"), [Set("z", Num(2))], [])])])) == 5

type State { items: List<Str>, past: List<State> }

pub fn add(s: State, x: Str) -> State
ensures undo(result) == s
{ State(items: s.items.push(x), past: s.past.push(s)) }

pub fn undo(s: State) -> State {
    if s.past.len() == 0 { s } else { s.past[s.past.len() - 1] }
}

test undo_twice: undo(undo(add(add(State([], []), "a"), "b"))) == State([], [])
