/// The grade for an exam.
fn grade(points: Int) -> Str
  requires 0 <= points && points <= 100
{
  match points {
    90..=100 => "A",
    76..=89 => "B",
    50..=75 => "C",
    _ => "failed",
  }
}

test good: grade(80) == "B"
test bad: grade(20) == "failed"
