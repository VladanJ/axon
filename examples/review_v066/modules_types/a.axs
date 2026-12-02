module a

type Shape = Circle(r: Int) | Dot

fn helper(x: Int) -> Int
requires x >= 0 && x < 1000
{ x + 1 }

pub fn fa(x: Int) -> Int
requires x >= 0 && x < 1000
{ helper(x) }

pub fn area(s: Shape) -> Int { match s { Circle(r) => r * 3, Dot => 0 } }
