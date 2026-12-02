module main

import a
import b

fn both(x: Int) -> Int
requires x >= 0 && x < 1000
{ a.fa(x) + b.fb(x) }

test sums: both(10) == 31
