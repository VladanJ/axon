// Expected error: E_IMPORT (there is no such module on disk)
module missing

import no_such_module

fn f(x: Int) -> Int { no_such_module.g(x) }
