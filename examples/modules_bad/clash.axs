// Expected error: E_DUPLICATE (the import name clashes with a function of the importing module)
module clash

import lib

fn lib(x: Int) -> Int { x }
