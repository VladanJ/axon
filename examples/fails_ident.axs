module fails

// ToDo R15: `fails` is an ordinary identifier everywhere except between a test name and an
// error code
fn fails(x: Int, y: Int) -> Bool
requires x > -1000 && x < 1000 && y > -1000 && y < 1000
ensures result == (x > y)
{ let fails = x - y; fails > 0 }

fn guarded(x: Int) -> Int
requires x >= 0
{ x }

test fails: fails(3, 2)
test call_fails: fails(1, 2) == false
test still_expected fails E_REQUIRES: guarded(-1)
