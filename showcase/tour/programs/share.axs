/// What each guest pays, in cents.
fn share(bill: Int, guests: Int) -> Int
  requires 0 <= bill && 0 < guests
  ensures 0 <= result && result <= bill
{
  bill / guests
}

/// Some guests have gone home. The others pay.
fn share_of_the_rest(bill: Int, guests: Int, gone: Int) -> Int
  requires 0 <= bill && 0 <= gone && gone <= guests
  ensures 0 <= result && result <= bill
{
  share(bill: bill, guests: guests - gone)
}

test two_of_four_stay: share_of_the_rest(bill: 9000, guests: 4, gone: 2) == 4500
