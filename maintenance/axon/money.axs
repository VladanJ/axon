// Amounts in cents, and the numbers that commands contain.
module money

// "12.50" or "12"; at most 7 digits before the point, exactly 2 after it.
pub fn parse(s: Str) -> Option<Int>
ensures match result { Some(c) => c >= 0 && c <= 999999999, None => true }
{
    let parts = s.split(".")
    let whole = parts[0]
    if !whole.is_digit() || whole.len() > 7 || parts.len() > 2 { return None }
    if parts.len() == 1 { return Some(unwrap_or(whole.parse_int(), 0) * 100) }
    let frac = parts[1]
    if !frac.is_digit() || frac.len() != 2 { return None }
    Some(unwrap_or(whole.parse_int(), 0) * 100 + unwrap_or(frac.parse_int(), 0))
}

pub fn show_money(cents: Int) -> Str
requires cents >= 0
{
    let frac = cents % 100
    show(cents / 100) + "." + (if frac < 10 { "0" } else { "" }) + show(frac)
}

// A whole number in lo..=hi, digits only.
pub fn parse_within(s: Str, lo: Int, hi: Int) -> Option<Int>
requires lo <= hi
ensures match result { Some(n) => n >= lo && n <= hi, None => true }
{
    if !s.is_digit() || s.len() > 6 { return None }
    match s.parse_int() {
        Some(n) => if n >= lo && n <= hi { Some(n) } else { None },
        None => None
    }
}

pub fn parse_quantity(s: Str) -> Option<Int> { parse_within(s, lo: 1, hi: 100000) }

// `p` percent of an amount, rounded down.
pub fn percent(amount: Int, p: Int) -> Int
requires amount >= 0 && amount <= 1000000000000000 && p >= 0 && p <= 100
ensures result >= 0 && result <= amount
{ amount * p / 100 }

test parse_cents: parse("12.50") == Some(1250)
test parse_whole: parse("7") == Some(700)
test parse_bad: ["", ".", "1.", "1.5", "1.505", "-1", "a", "1.2.3", "12345678"].all(|s| parse(s) == None)
test show_pads: show_money(1205) == "12.05"
test quantity_bounds: parse_quantity("0") == None && parse_quantity("100000") == Some(100000) && parse_quantity("100001") == None
test percent_down: percent(199, 10) == 19
