// The outside world (v0.96): the clock, randomness, files and the network are effects a function declares.
// Tests run in a simulated world, or replay a recording made with
//   axon.py run examples/outside.axs visit '"/tmp/visits.txt"' --allow fs --record examples/outside.visit.json
module outside

// Counts a visit in a file; None if the file does not hold a number.
fn visit(path: Str) -> Option<Int>
effects fs
{
  let before = match read_file(path) { Some(text) => parse_int(text.split("\n")[0]), None => Some(0) }
  match before {
    Some(n) => if n >= 0 && n < 1000000 && write_file(path, show(n + 1)) { Some(n + 1) } else { None },
    None => None
  }
}

fn roll(sides: Int) -> Int
requires sides >= 1 && sides <= 100
ensures result >= 1 && result <= sides
effects random
{ random_int(1, sides) }

fn elapsed(rounds: Int) -> Int
requires rounds >= 0 && rounds <= 20
ensures result >= 0
effects clock random
{
  let start = now_ms()
  var total = 0
  for i in 0..rounds { total += roll(6) }
  if total < 0 { return 0 }
  now_ms() - start
}

test first_visit: visit("v") == Some(1)
test third_visit { let a = visit("v")
  let b = visit("v")
  visit("v") == Some(3) }
test not_a_number { let ok = write_file("v", "many")
  ok && visit("v") == None }
test rolls: roll(6) <= 6
// both backends draw the same numbers in tests
test sequence: [random_int(0, 999), random_int(0, 999), random_int(0, 999), random_int(0, 999),
  random_int(-9223372036854775808, 9223372036854775807)] == [535, 700, 679, 444, -7261621834428681061]
test clock: elapsed(5) == 1
test recorded_visit replay "outside.visit.json": visit("/tmp/visits.txt") == Some(42)
