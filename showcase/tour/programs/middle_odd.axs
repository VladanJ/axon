/// A number between two others.
fn middle(a: Int, b: Int) -> Int
  requires a <= b
  ensures a <= result && result <= b
{
  a / 2 + b / 2 + (a % 2 + b % 2) / 2
}

test between_2_and_6: middle(a: 2, b: 6) == 4
