// What the author does not know stays visible (v0.94): `assume` is listed in every report, a loop
// without a termination measure is reported and never proved, `_` names the constructors it hides.
module unknowns

assume "measurements arrive in chronological order"

type Reading = Value(v: Int) | Missing | Broken(code: Int)

fn usable(r: Reading) -> Bool {
  match r { Value(v) => true, _ => false }
}

fn total(rs: List<Reading>) -> Int
requires rs.len() <= 100 && rs.all(|r| match r { Value(v) => v >= 0 && v <= 1000000, _ => true })
ensures result >= 0
assume "a missing reading counts as zero"
{
  var sum = 0
  for r in rs { match r { Value(v) => { sum += v }, _ => { sum += 0 } } }
  sum
}

// Whether this loop ends for every n is an open problem, so no measure can be given.
fn collatz_steps(n: Int) -> Int
requires n > 0 && n <= 1000
ensures result >= 0
{
  var x = n
  var steps = 0
  while x != 1 {
    x = if x % 2 == 0 { x / 2 } else { 3 * x + 1 }
    steps += 1
  }
  steps
}

test usable_value: usable(Value(3)) && !usable(Missing) && !usable(Broken(7))
test totals: total([Value(3), Missing, Broken(1), Value(4)]) == 7
test collatz_6: collatz_steps(6) == 8
test collatz_27: collatz_steps(27) == 111
