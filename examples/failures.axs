// Failures in signatures (v0.111): which failure, exactly when, and what the caller does about it.
// `axon.py prove examples/failures.axs` shows both `fails if` for all inputs.
module failures

type BankError = Insufficient(missing: Int) | Frozen

type Account { balance: Int, frozen: Bool }
  invariant 0 <= balance && balance <= 1000000

/// Takes money out, or says what is missing. `fails if` is exact: it fails then, and only then.
fn withdraw(a: Account, amount: Int) -> Account
  requires 0 < amount && amount <= 1000000
  effects fail BankError
  fails if a.frozen || amount > a.balance
  ensures result == Account(balance: a.balance - amount, frozen: false)
{
  if a.frozen { fail(Frozen) }
  if amount > a.balance { fail(Insufficient(amount - a.balance)) }
  Account(balance: a.balance - amount, frozen: false)
}

/// The failure of `withdraw` passes through; the signature has to say so. The proof uses only what
/// `withdraw` promises: without `frozen: false` in its `ensures`, the second call could fail again.
fn withdraw_twice(a: Account, amount: Int) -> Account
  requires 0 < amount && amount <= 1000000
  effects fail BankError
  fails if a.frozen || 2 * amount > a.balance
  ensures result.balance == a.balance - 2 * amount
{
  withdraw(withdraw(a, amount), amount)
}

/// `try` turns the failure into a value, so this function cannot fail.
fn withdraw_or_keep(a: Account, amount: Int) -> Account
  requires 0 < amount && amount <= 1000000
  ensures result.balance <= a.balance
  ensures (result.balance == a.balance) == (a.frozen || amount > a.balance)
{
  match try withdraw(a, amount) {
    Ok(b) => b,
    Err(_) => a,
  }
}

fn receipt(a: Account, amount: Int) -> Str
  requires 0 < amount && amount <= 1000000
{
  match try withdraw(a, amount) {
    Ok(b) => "ok, " + to_str(b.balance) + " left",
    Err(Insufficient(m)) => "missing " + to_str(m),
    Err(Frozen) => "account is frozen",
  }
}

test takes_money: withdraw(Account(balance: 100, frozen: false), 30).balance == 70
test too_much fails fail: withdraw(Account(balance: 100, frozen: false), 130)
test second_time fails fail: withdraw_twice(Account(balance: 100, frozen: false), 60)
test kept: withdraw_or_keep(Account(balance: 100, frozen: true), 30).balance == 100
test receipts: receipt(Account(balance: 100, frozen: false), 30) == "ok, 70 left"
  && receipt(Account(balance: 100, frozen: false), 130) == "missing 30"
  && receipt(Account(balance: 100, frozen: true), 30) == "account is frozen"
