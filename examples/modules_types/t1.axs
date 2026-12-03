// ToDo R6 (v0.71) reproducer 1: a type declared in one module and *used* from another.
module t1

type Pt = P(x: Int, y: Int)

pub fn mk(x: Int) -> Pt { P(x: x, y: 0) }
