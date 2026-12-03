// ToDo R6 (v0.71) reproducer 2: two modules each declare their own `Circle`; constructors are
// registered qualified (`a.Circle`, `b.Circle`), so the two never clash.
module a

type Circle = A(r: Int)

pub fn area(c: Circle) -> Int
requires c.r >= -1000000 && c.r <= 1000000
{ c.r * c.r }
