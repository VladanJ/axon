// Expected error: E_UNBOUND (`Circle` is `lib`'s constructor; the unqualified name is not known
// here — with modules each declaring their own types, unqualified constructor references stay
// unambiguous only inside the declaring module)
module unqualified_ctor

import lib

fn f(r: Int) -> Int { Circle(r) + 1 }
