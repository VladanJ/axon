// ToDo R6 (v0.71) reproducer 1: use the imported type `t1.Pt` — constructor call, field access,
// a match, and a unit test (previously: E_FORM "type Name must be capitalized").
module ut

import t1

fn dist(o: t1.Pt) -> Int
requires o.x >= -1000000 && o.x <= 1000000 && o.y >= -1000000 && o.y <= 1000000
{ o.x + o.y }

fn flip(o: t1.Pt) -> t1.Pt { t1.P(x: o.y, y: o.x) }

fn kind(o: t1.Pt) -> Str { match o { t1.P(_, _) => "point" } }

test t: dist(t1.P(x: 3, y: 4)) == 7
