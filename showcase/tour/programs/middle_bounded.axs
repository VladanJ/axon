/// A number between two others.
fn middle(a: Int, b: Int) -> Int
  requires 0 <= a && a <= b
  ensures a <= result && result <= b
{
  a + (b - a) / 2
}

test between_2_and_6: middle(a: 2, b: 6) == 4
