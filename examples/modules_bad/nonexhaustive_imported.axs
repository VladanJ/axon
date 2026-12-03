// Expected error: E_NONEXHAUSTIVE (the match on the imported type `lib.Shape` misses `Square`;
// the no-catch-all rule applies to imported types too, and the fix lists the qualified cases)
module nonexhaustive_imported

import lib

fn f(s: lib.Shape) -> Int { match s { lib.Circle(r) => r * r } }
