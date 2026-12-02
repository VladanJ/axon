// Review of v0.59-v0.66 (ToDo R.0): interpreter-vs-Rust probe of the Int/U64 edge cases most likely
// to escape the v0.64 overflow checks. This one PASSES (it is evidence, not a finding):
//   python3 tools/difftest.py examples/review_v066/semantics_probe.axs 60
//   -> ok, 1263 cases, 423 error outcomes compared, 0 mismatches (reviewer, v0.66)
// Suggested: move these functions into examples/semantics.axs.
module semantics_probe

fn parse_big(s: Str) -> Int { unwrap_or(parse_int(s), 0) }
fn neg_u(a: U64) -> U64 { -a }
fn sum_list(xs: List<Int>) -> Int { xs.sum() }
fn fold_add(xs: List<Int>) -> Int { xs.fold(0, |acc, x| acc + x) }
fn fold_mul(xs: List<Int>) -> Int { xs.fold(1, |acc, x| acc * x) }
fn abs_i(x: Int) -> Int { abs(x) }
fn shr_neg(x: Int) -> Int { shr(x, 63) }
fn notx(x: Int) -> Int { ~x }
fn len_plus(xs: List<Int>, k: Int) -> Int { xs.len() + k }
fn sorted_last(xs: List<Int>) -> List<Int> { xs.sort() }
fn minmax(a: Int, b: Int) -> Int { min(a, b) - max(a, b) }
fn idx(xs: List<Int>, i: Int) -> Int { xs[i] }
fn show_int(x: Int) -> Str { show(x) }
fn to_str_i(x: Int) -> Str { to_str(x) }
