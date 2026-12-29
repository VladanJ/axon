/// The grade for an exam.
fn grade(points: Int) -> Str
  requires 0 <= points && points <= 100
{
  if points >= 90 { "A" }
  else if points >= 75 { "B" }
  else if points >= 50 { "C" }
  else { "failed" }
}

test good: grade(80) == "B"
test bad: grade(20) == "failed"
