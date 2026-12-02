// Expected error: E_IMPORT_CYCLE (cycle_a <-> cycle_b)
module cycle_a

import cycle_b

fn a(x: Int) -> Int { cycle_b.b(x) }
