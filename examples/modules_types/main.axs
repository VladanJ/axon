// ToDo R6 (v0.71) reproducer 2 (continued): use BOTH `a.Circle` and `b.Circle` in one module —
// previously the two constructors clashed in the global CTORS registry (E_DUPLICATE).
module main

import a
import b

fn sum(c1: a.Circle, c2: b.Circle) -> Int
requires c1.r >= -1000000 && c1.r <= 1000000 && c2.r >= -1000000 && c2.r <= 1000000
{ a.area(c1) + b.area(c2) }

test t: sum(a.A(r: 3), b.B(r: 5)) == 15
