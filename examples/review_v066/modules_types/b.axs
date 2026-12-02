module b

type Mark = Circle(label: Str) | Cross

fn helper(x: Int) -> Int
requires x >= 0 && x < 1000
{ x * 2 }

pub fn fb(x: Int) -> Int
requires x >= 0 && x < 1000
{ helper(x) }

pub fn label(m: Mark) -> Str { match m { Circle(l) => l, Cross => "x" } }
