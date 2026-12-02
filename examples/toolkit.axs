// A layered "text + number toolkit". Six layers, a genuine dependency DAG:
//   1 strings (leaf) -> 2 lists -> 3 number/date -> 4 parsing (unbounded Str)
//   5 formatting -> 6 top-level pipeline. Contracts only on the important invariants.
module toolkit

// ---------------------------------------------------------------- layer 1: strings (leaf)
fn str_is_empty(s: Str) -> Bool { s.len() == 0 }
fn str_head(s: Str) -> Str { if s.len() == 0 { "" } else { s[0] } }
fn starts_with(s: Str, pre: Str) -> Bool { s.len() >= pre.len() && s.slice(0, pre.len()) == pre }
fn ends_with(s: Str, suf: Str) -> Bool { s.len() >= suf.len() && s.slice(s.len() - suf.len(), s.len()) == suf }
fn is_digit(c: Str) -> Bool { c.len() == 1 && c >= "0" && c <= "9" }
fn is_lower(c: Str) -> Bool { c.len() == 1 && c >= "a" && c <= "z" }
fn is_upper(c: Str) -> Bool { c.len() == 1 && c >= "A" && c <= "Z" }
fn is_alpha(c: Str) -> Bool { is_lower(c) || is_upper(c) }
fn is_alnum(c: Str) -> Bool { is_alpha(c) || is_digit(c) }
fn is_space(c: Str) -> Bool { c == " " || c == "\t" || c == "\n" }
fn trim_left(s: Str) -> Str { if s.len() == 0 { "" } else if is_space(s[0]) { trim_left(s.slice(1, s.len())) } else { s } }
fn trim_right(s: Str) -> Str { if s.len() == 0 { "" } else if is_space(s[s.len() - 1]) { trim_right(s.slice(0, s.len() - 1)) } else { s } }
fn trim(s: Str) -> Str { trim_right(trim_left(s)) }
fn count_char(s: Str, c: Str) -> Int { if s.len() == 0 { 0 } else if s[0] == c { 1 + count_char(s.slice(1, s.len()), c) } else { count_char(s.slice(1, s.len()), c) } }
fn str_reverse(s: Str) -> Str { if s.len() == 0 { "" } else { str_reverse(s.slice(1, s.len())) + s[0] } }
fn digit_val(c: Str) -> Int
requires is_digit(c)
{ c.code() - 48 }
fn hex_val(c: Str) -> Int
requires c.len() == 1
{ if is_digit(c) { digit_val(c) } else if is_lower(c) { c.code() - 87 } else { c.code() - 55 } }

// ---------------------------------------------------------------- layer 2: lists (monomorphic)
fn int_sum(xs: List<Int>) -> Int { if xs.len() == 0 { 0 } else { xs[0] + int_sum(xs.slice(1, xs.len())) } }
fn int_max(xs: List<Int>) -> Int
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else if xs[0] > int_max(xs.slice(1, xs.len())) { xs[0] } else { int_max(xs.slice(1, xs.len())) } }
fn int_min(xs: List<Int>) -> Int
requires xs.len() > 0
{ if xs.len() == 1 { xs[0] } else if xs[0] < int_min(xs.slice(1, xs.len())) { xs[0] } else { int_min(xs.slice(1, xs.len())) } }
fn int_reverse(xs: List<Int>) -> List<Int> { if xs.len() == 0 { [] } else { int_reverse(xs.slice(1, xs.len())).push(xs[0]) } }
fn str_join(xs: List<Str>, sep: Str) -> Str { if xs.len() == 0 { "" } else if xs.len() == 1 { xs[0] } else { xs[0] + sep + str_join(xs.slice(1, xs.len()), sep) } }
fn int_take(xs: List<Int>, n: Int) -> List<Int> { int_reverse(take_rev(xs, n)) }
fn take_rev(xs: List<Int>, n: Int) -> List<Int> { if n <= 0 || xs.len() == 0 { [] } else { take_rev(xs.slice(1, xs.len()), n - 1).push(xs[0]) } }

// ---------------------------------------------------------------- layer 3: number theory + dates
fn abs(n: Int) -> Int
requires n > -9223372036854775808
ensures result >= 0
{ if n < 0 { 0 - n } else { n } }
fn sign(n: Int) -> Int { if n < 0 { -1 } else if n > 0 { 1 } else { 0 } }

fn gcd(a: Int, b: Int) -> Int
requires a >= 0 && b >= 0
ensures result >= 0
domain a in 0..100
domain b in 0..100
{ if b == 0 { a } else { gcd(b, a % b) } }

fn factorial(n: Int) -> Int
requires n >= 0
ensures result >= 1
domain n in 0..12
{ if n <= 1 { 1 } else { n * factorial(n - 1) } }

fn fib(n: Int) -> Int
requires n >= 0
domain n in 0..15
{ if n <= 1 { n } else { fib(n - 1) + fib(n - 2) } }

fn power(base: Int, exp: Int) -> Int
requires exp >= 0
domain base in 0..10
domain exp in 0..10
{ if exp == 0 { 1 } else { base * power(base, exp - 1) } }

fn is_prime(n: Int) -> Bool
domain n in 0..100
{ if n < 2 { false } else { no_divisor(n, n - 1) } }

fn no_divisor(n: Int, d: Int) -> Bool { if d <= 1 { true } else if n % d == 0 { false } else { no_divisor(n, d - 1) } }

fn clamp(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi
ensures result >= lo && result <= hi
domain x in 0..20
domain lo in 0..10
domain hi in 10..20
{ if x < lo { lo } else if x > hi { hi } else { x } }

fn is_leap(y: Int) -> Bool
domain y in 1800..2200
{ y % 400 == 0 || (y % 4 == 0 && y % 100 != 0) }

fn days_in_month(m: Int, y: Int) -> Int
requires m >= 1 && m <= 12
ensures result >= 28 && result <= 31
domain m in 1..12
domain y in 1900..2100
{ if m == 2 { if is_leap(y) { 29 } else { 28 } } else if m == 4 || m == 6 || m == 9 || m == 11 { 30 } else { 31 } }

fn valid_date(m: Int, d: Int, y: Int) -> Bool
requires m >= 1 && m <= 12 && d >= 1 && d <= 31
domain m in 1..12
domain d in 1..31
domain y in 1999..2001
{ d >= 1 && d <= days_in_month(m, y) }

fn to_base(n: Int, base: Int) -> Str
requires base >= 2 && base <= 16
domain n in 0..255
domain base in 2..16
{ if n == 0 { "0" } else { to_base_pos(n, base) } }

fn to_base_pos(n: Int, base: Int) -> Str { if n == 0 { "" } else { to_base_pos(n / base, base) + base_digit(n % base) } }
fn base_digit(d: Int) -> Str { if d < 10 { digit_char(d) } else { letter_char(d - 10) } }
fn digit_char(d: Int) -> Str { if d == 0 { "0" } else if d == 1 { "1" } else if d == 2 { "2" } else if d == 3 { "3" } else if d == 4 { "4" } else if d == 5 { "5" } else if d == 6 { "6" } else if d == 7 { "7" } else if d == 8 { "8" } else { "9" } }
fn letter_char(d: Int) -> Str { if d == 0 { "a" } else if d == 1 { "b" } else if d == 2 { "c" } else if d == 3 { "d" } else if d == 4 { "e" } else { "f" } }

// ---------------------------------------------------------------- layer 4: parsing (unbounded Str)
fn parse_nat(s: Str) -> Option<Int> { if s.len() == 0 { None } else if all_digits(s, 0) { Some(parse_from(s, 0)) } else { None } }
fn parse_from(s: Str, i: Int) -> Int { if i >= s.len() { 0 } else { digit_val(s[i]) * power(10, s.len() - 1 - i) + parse_from(s, i + 1) } }
fn is_number(s: Str) -> Bool { s.len() > 0 && all_digits(s, 0) }
fn all_digits(s: Str, i: Int) -> Bool { if i >= s.len() { true } else if !is_digit(s[i]) { false } else { all_digits(s, i + 1) } }
fn word_count(s: Str) -> Int { count_words(trim(s), false) }
fn count_words(s: Str, in_word: Bool) -> Int { if s.len() == 0 { if in_word { 1 } else { 0 } } else if is_space(s[0]) { if in_word { 1 + count_words(s.slice(1, s.len()), false) } else { count_words(s.slice(1, s.len()), false) } } else { count_words(s.slice(1, s.len()), true) } }
fn longest_word(s: Str) -> Int { longest_run(trim(s), 0, 0, 0) }
fn longest_run(s: Str, i: Int, cur: Int, best: Int) -> Int { if i >= s.len() { if cur > best { cur } else { best } } else if is_space(s[i]) { longest_run(s, i + 1, 0, if cur > best { cur } else { best }) } else { longest_run(s, i + 1, cur + 1, best) } }

// ---------------------------------------------------------------- layer 5: formatting
fn int_to_roman(n: Int) -> Str
requires n >= 0 && n <= 3999
ensures n == 0 || result.len() > 0
domain n in 0..3999
{ if n >= 1000 { "M" + int_to_roman(n - 1000) } else if n >= 900 { "CM" + int_to_roman(n - 900) } else if n >= 500 { "D" + int_to_roman(n - 500) } else if n >= 400 { "CD" + int_to_roman(n - 400) } else if n >= 100 { "C" + int_to_roman(n - 100) } else if n >= 90 { "XC" + int_to_roman(n - 90) } else if n >= 50 { "L" + int_to_roman(n - 50) } else if n >= 40 { "XL" + int_to_roman(n - 40) } else if n >= 10 { "X" + int_to_roman(n - 10) } else if n >= 9 { "IX" + int_to_roman(n - 9) } else if n >= 5 { "V" + int_to_roman(n - 5) } else if n >= 4 { "IV" + int_to_roman(n - 4) } else if n >= 1 { "I" + int_to_roman(n - 1) } else { "" } }

fn pad_left(s: Str, n: Int) -> Str
requires n >= 0
domain n in 0..8
{ if s.len() >= n { s } else { pad_left(" " + s, n) } }

fn format_list(xs: List<Int>) -> Str { format_from(xs, 0) }
fn format_from(xs: List<Int>, i: Int) -> Str { if i >= xs.len() { "" } else if i == xs.len() - 1 { to_base(xs[i], 10) } else { to_base(xs[i], 10) + ", " + format_from(xs, i + 1) } }

// ---------------------------------------------------------------- layer 6: top-level pipeline
fn analyze(s: Str) -> Int { word_count(s) + longest_word(s) + count_char(s, " ") }
fn checksum(s: Str) -> Int { checksum_from(s, 0) % 256 }
fn checksum_from(s: Str, i: Int) -> Int { if i >= s.len() { 0 } else { s[i].code() + checksum_from(s, i + 1) } }
fn summarize(nums: List<Int>) -> Str
requires nums.len() > 0 && int_sum(nums) >= -9223372036854775808 && int_sum(nums) <= 9223372036854775807
{ str_join([to_base(int_sum(nums), 10), to_base(int_max(nums), 10), to_base(nums.len(), 10)], "/") }

// ---------------------------------------------------------------- tests
test gcd_commutes: gcd(12, 18) == gcd(18, 12)
test factorial_5: factorial(5) == 120
test clamp_low: clamp(3, 5, 10) == 5
test clamp_high: clamp(12, 5, 10) == 10
test leap_2000: is_leap(2000)
test leap_1900: !is_leap(1900)
test parse_nat_42: parse_nat("42") == Some(42)
test parse_nat_empty: parse_nat("") == None
test roman_2024: int_to_roman(2024) == "MMXXIV"
test to_base_255: to_base(255, 16) == "ff"
test word_count: word_count("  a   bb c ") == 3
test checksum_abc: checksum("abc") == 294 % 256
// `+` on strings builds a rope in the interpreter (v0.56): builtins must see a plain string, and a
// rope as deep as a long fold must still flatten (v0.57 regressions)
test show_concat: show("ab" + "cd") == "abcd"
test show_concat_len: show("a" + "b").len() == 2
test deep_fold_concat: range(60000).fold("", |acc, x| acc + "x")[59999] == "x"
