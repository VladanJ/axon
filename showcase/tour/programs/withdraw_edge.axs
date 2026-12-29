type Refused = TooLittle(missing: Int)

/// Takes money out of an account.
fn withdraw(balance: Int, amount: Int) -> Int
  requires 0 <= balance && 0 <= amount
  effects fail Refused
  fails if amount > balance
  ensures result == balance - amount
{
  if amount >= balance { fail(TooLittle(missing: amount - balance)) }
  balance - amount
}

test small_sum: withdraw(balance: 100, amount: 30) == 70
