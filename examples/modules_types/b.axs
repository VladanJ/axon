// ToDo R6 (v0.71) reproducer 2 (continued): the second `Circle` — same name, different module.
module b

type Circle = B(r: Int)

pub fn area(c: Circle) -> Int
requires c.r >= -1000000 && c.r <= 1000000
{ c.r + 1 }
