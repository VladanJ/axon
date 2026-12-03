// One semantics (ToDo P0-2): the interpreter and compiled Rust must mean the same thing.
//
// One function per divergence class — the four historical ones plus an overflow case for every
// Int operation — with contracts and unit tests that pass under BOTH `axon.py test` and
// `cargo test` of the transpiled crate. The error cases (E_OVERFLOW and builtin preconditions,
// which must coincide message-for-message with the Rust panics) are compared by
// `tools/difftest.py`, which now compares outcomes, not only values: the boundary values in the
// generator (Int ±2^63 boundaries, Float NaN/±inf/subnormals, U64 0/2^63/2^64-1, strings with
// \r \x1d \u2028) drive those cases.
//
// Trick: the overflow functions use (domain ...) rather than `requires` — the property tester
// respects domains, so `test` stays green, while difftest's generator ignores them and feeds the
// boundary values straight into the function, where the interpreter's E_OVERFLOW is compared
// with the compiled Rust panic.
module semantics

// ---- (1) v0.56: show of a concatenated string was quoted in the interpreter only ----
fn show_concat(a: Str, b: Str) -> Str
ensures result == show(a + b)
{ show(a + b) }

// `show` of a string is the string itself at the top level (both backends; quoted only when
// nested inside a list), so the values are pasted back into source unquoted.
test show_concat_empty: show_concat("", "") == ""
test show_concat_plain: show_concat("ab", "c") == "abc"
test show_concat_escapes: show_concat("a\"b\\c", "\t") == "a\"b\\c\t"

// ---- (2) v0.53: float division by zero is an error in both backends, not IEEE inf ----
fn fdiv_nonzero(x: Float, d: Float) -> Float
requires d != 0.0 && d == d && x == x
ensures result == x / d || !(result == result)  // NaN (e.g. inf / -inf) is allowed as the exact IEEE result
{ x / d }

test fdiv_exact: fdiv_nonzero(6.0, 4.0) == 1.5

// ---- (3) v0.53: min/max with NaN — Python's order (keep the first unless strictly
// smaller/larger), never f64::min/max (which drop NaN and may pick either zero). The raw variants
// have no contract so difftest can feed NaN straight through and compare the values. ----
fn fmin2(a: Float, b: Float) -> Float
requires a == a && b == b
ensures (b < a && result == b) || (!(b < a) && result == a)
{ min(a, b) }

fn fmax2(a: Float, b: Float) -> Float
requires a == a && b == b
ensures (b > a && result == b) || (!(b > a) && result == a)
{ max(a, b) }

fn fmin_raw(a: Float, b: Float) -> Float { min(a, b) }
fn fmax_raw(a: Float, b: Float) -> Float { max(a, b) }

test fmin_ok: fmin2(0.0, 1.0) == 0.0 && fmin2(1.0, 0.0) == 0.0
test fmax_ok: fmax2(0.0, 1.0) == 1.0 && fmax2(1.0, 0.0) == 1.0
test fmin_negzero: fmin2(0.0, -0.0) == 0.0  // not strictly smaller: keep the first
test fmax_negzero: fmax2(-0.0, 0.0) == -0.0  // not strictly larger: keep the first

// ---- (4) v0.41/v0.58: shifts — the count must be in 0..63, a left shift that loses bits is an
// overflow error in both backends, and right shift is arithmetic (floor). ----
fn shl_one(n: Int) -> Int
requires 0 <= n && n < 62
ensures result > n
{ shl(1, n) }

fn shl_checked(x: Int, n: Int) -> Int
domain x in -1000..1000
domain n in 0..30
{ shl(x, n) }

fn shr_arith(x: Int, n: Int) -> Int
requires 0 <= n && n < 63
ensures x - result * shl(1, n) >= 0 && x - result * shl(1, n) < shl(1, n)
{ shr(x, n) }

test shl_one_10: shl_one(10) == 1024
test shl_one_61: shl_one(61) == 2305843009213693952
test shl_ok: shl_checked(7, 3) == 56
test shr_arith_neg: shr_arith(-7, 1) == -4
test shr_arith_exact: shr_arith(-8, 1) == -4

// ---- (5) Int is i64 in both backends: overflow is E_OVERFLOW with the exact message compiled
// Rust panics with. The safe domain is declared; difftest drives 2^63-1 / -2^63 through the
// domain-less paths and compares the error outcomes. ----
fn add_checked(a: Int, b: Int) -> Int
domain a in -1000000..1000000
domain b in -1000000..1000000
ensures result == a + b
{ a + b }

fn sub_checked(a: Int, b: Int) -> Int
domain a in -1000000..1000000
domain b in -1000000..1000000
ensures result == a - b
{ a - b }

fn mul_checked(a: Int, b: Int) -> Int
domain a in -1000..1000
domain b in -1000..1000
ensures result == a * b
{ a * b }

fn neg_checked(x: Int) -> Int
domain x in -1000000..1000000
ensures result == 0 - x
{ -x }

fn abs_checked(x: Int) -> Int
domain x in -1000000..1000000
ensures result >= 0
{ abs(x) }

fn div_checked(a: Int, b: Int) -> Int
domain a in -1000..1000
domain b in -1000..1000
requires b != 0
ensures abs(a - result * b) < abs(b) && (a - result * b) * b >= 0  // floor division
{ div(a, b) }

fn rem_checked(a: Int, b: Int) -> Int
domain a in -1000..1000
domain b in -1000..1000
requires b != 0
ensures result == a - (a / b) * b  // truncating remainder
{ rem(a, b) }

fn sum_checked(xs: List<Int>) -> Int
domain xs in -1000000..1000000
ensures result == xs.fold(0, |a, b| a + b)
{ sum(xs) }

test add_ok: add_checked(2, 3) == 5
test sub_ok: sub_checked(2, 5) == -3
test mul_ok: mul_checked(-6, 7) == -42
test neg_ok: neg_checked(42) == -42
test abs_ok: abs_checked(-42) == 42
test div_floor: div_checked(-7, 2) == -4
test rem_trunc: rem_checked(-7, 2) == -1
test sum_ok: sum_checked([1, 2, 3]) == 6

// ---- ToDo R8 (v0.73): expected-failure tests — the overflow checks themselves, one per case.
// Every test here passes iff the interpreter raises exactly the named code; the Rust tests are
// #[should_panic(expected = ...)] with the matching message substring, so both backends agree.
test ovf_add fails E_OVERFLOW: add_checked(9223372036854775807, 1)
test ovf_sub fails E_OVERFLOW: sub_checked(-9223372036854775808, 1)
test ovf_mul fails E_OVERFLOW: mul_checked(4611686018427387904, 2)
test ovf_neg fails E_OVERFLOW: neg_checked(-9223372036854775808)
test ovf_abs fails E_OVERFLOW: abs_checked(-9223372036854775808)
test ovf_shl fails E_OVERFLOW: shl_checked(1, 63)
test ovf_quot_min fails E_OVERFLOW: div_checked(-9223372036854775808, -1)
test ovf_quot_zero fails E_REQUIRES: div_checked(1, 0)
test ovf_rem_min fails E_OVERFLOW: rem_checked(-9223372036854775808, -1)
test ovf_divmod_min fails E_OVERFLOW: ops_divmod(-9223372036854775808, -1)
test ovf_sum fails E_OVERFLOW: sum_checked([9223372036854775807, 1])
test ovf_fold fails E_OVERFLOW: [9223372036854775807, 1].fold(0, |a, b| a + b)

// The surface operators are C-style pairs: `/` truncates (quot) and `%` is the truncating
// remainder (rem); floor division/modulo are the `div`/`mod` builtins.
fn ops_divmod(a: Int, b: Int) -> List<Int>
domain a in -1000..1000
domain b in -1000..1000
requires b != 0
{ [a / b, a % b, div(a, b), mod(a, b)] }

// The surface operators pair C-style: `/` truncates (quot) and `%` is the truncating remainder
// (rem); the floor pair is the `div`/`mod` builtins.
test divmod_edges: ops_divmod(-7, 2) == [-3, -1, -4, 1] && ops_divmod(7, -2) == [-3, 1, -4, -1]
// ---- (v0.76, review R.1) surface `/` by zero: the interpreter's error names the builtin `fdiv`;
// the Rust backend named it `quot` (it compiled `/` to ax_quot/ax_uquot). The domains keep the
// property tester away from 0; difftest ignores them, so its boundary values (0 for Int and for
// U64) reach the division. ----
fn idiv_raw(a: Int, b: Int) -> Int
domain a in -1000..1000
domain b in 1..1000
{ a / b }

fn udiv_raw(a: Int, b: Int) -> U64  // Int parameters: domains apply to Int only
domain a in 0..1000
domain b in 1..1000
{ to_u64(a) / to_u64(b) }

test idiv_zero fails E_REQUIRES: idiv_raw(1, 0)
test udiv_zero fails E_REQUIRES: udiv_raw(1, 0)
