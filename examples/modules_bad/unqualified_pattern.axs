// Expected error: E_NONEXHAUSTIVE / E_TYPE (the match on the imported type must be exhaustive and
// the patterns must be qualified — `Circle(r) => ...` is not `lib`'s constructor here)
module unqualified_pattern

import lib

fn f(s: lib.Shape) -> Int { match s { Circle(r) => r, Square(s_) => s_ } }
