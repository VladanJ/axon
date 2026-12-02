// Expected error: E_PRIVATE (lib.secret is not pub)
module private

import lib

fn f(x: Int) -> Int { lib.secret(x) }
