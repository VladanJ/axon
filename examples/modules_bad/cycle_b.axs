// Expected error: E_IMPORT_CYCLE (cycle_a <-> cycle_b)
module cycle_b

import cycle_a

pub fn b(x: Int) -> Int { cycle_a.a(x) }
