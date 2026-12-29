/// 1 + 2 + ... + n
fn sum_to(n: Int) -> Int
  requires 0 <= n && n <= 1000000
  ensures 2 * result == n * (n + 1)
{
  var sum = 0
  var i = 0
  while i < n
    invariant 0 <= i && i <= n && 2 * sum == i * (i + 1)
  {
    i = i + 1
    sum = sum + i
  }
  sum
}

test four: sum_to(4) == 10
