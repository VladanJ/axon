// Expected error: E_TYPE_SYNTAX (lib has no type `Circle`; a wrong module qualification must not
// load — the checker suggests the real type)
module unknown_imported_type

import lib

fn f(c: lib.Circle) -> Int { c.r }
