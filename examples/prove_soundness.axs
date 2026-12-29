// Prover soundness regressions (v0.51+, v0.63, v0.67). Every contract below is WRONG: property testing
// finds a counterexample for each, so `prove` must never report "proved" (expected: "unbounded", or
// "refuted" when the counterexample search can name a concrete input). Each one was either falsely
// "proved" before v0.51, or attacks the same soundness hole in a different shape. Since v0.63 the
// SMT backend (z3) decides these; v0.67 (ToDo R1) added obligation accounting and the R1 cases at
// the end of this file: 0 proved, 42 refuted with certified counterexamples, 7 honest "unknown"
// (an Option/sum-type match, a call to another function, a recursion without termination, two
// list-of-Float equalities and the SMT-LIB string-range case).
//
// Hard assertion:  python3 axon.py prove examples/prove_soundness.axs   -> must report "0 proved"
// Cross-check:    python3 tools/adversarial.py                          -> must report 0 violations
// proved helpers (correct contracts, needed as callees by the R5 modular-call cases; the gate and
// the adversarial tool ignore them): mod_inc mod_pos dom_id dom_only id_ens same
module prove_soundness

// ---- order theory (ordered_prove): three-valued evaluation ----
// A condition outside the fragment used to evaluate as true under `not`, so the then-branch was
// never checked.
fn pick(a: Str, b: Str) -> Str
ensures result == a
{ if a.len() < 3 { b } else { a } }

// A precondition outside the fragment used to make every case vacuous.
fn pick_req(a: Str, b: Str) -> Str
requires a.len() > 0
ensures result == a
{ b }

// A bare lie: returns a, claims b. The order theory enumerates an assignment with a != b.
fn always_a(a: Str, b: Str) -> Str
ensures result == b
{ a }

// Returns x; the postcondition (result <= hi) is false whenever x > hi.
fn bad_clamp(x: Str, lo: Str, hi: Str) -> Str
ensures result <= hi
{ x }

// ---- induction (inductive_prove): hypothesis at the call's actual arguments ----
// The recursive call passes n + 1, so `result == n` is false; the hypothesis used to be instantiated
// at the caller's n instead of n + 1.
fn acc(xs: List<Int>, n: Int) -> Int
ensures result == n
{ if xs.len() == 0 { n } else { acc(xs.slice(1, xs.len()), n + 1) } }

// Computes the length but claims 0; the induction step must fail against the hypothesis.
fn bad_append(xs: List<Int>) -> Int
ensures result == 0
{ if xs.len() == 0 { 0 } else { 1 + bad_append(xs.slice(1, xs.len())) } }

// ---- length fragment (symbolic_prove): slice bounds, cons/push/list, variadic + ----
// slice(0, 5) has precondition 5 <= len(xs), which is not discharged (fails for short lists).
fn five(xs: List<Int>) -> Int
ensures result == 5
{ xs.slice(0, 5).len() }

// Variadic + : the true length is len + 3, not len + 1 (only two operands were counted).
fn cat3(s: Str) -> Int
ensures result == s.len() + 1
{ (s + "a" + "bc").len() }

fn cons_len(xs: List<Int>) -> Int
ensures result == 0
{ cons(5, xs).len() }

fn push_len(xs: List<Int>) -> Int
ensures result == 0
{ push(xs, 5).len() }

// The list literal has length 3, never xs.len(); the length must not be silently ignored.
fn list_len(xs: List<Int>) -> Int
ensures result == xs.len()
{ [1, 2, 3].len() }

// ---- counterexample search (all-Int signatures) ----
// x = 0 refutes it (result 1 != 0); the search must name it, not crash and not prove.
fn bad_double(x: Int) -> Int
requires x >= 0
ensures result == x * 2
{ x * 2 + 1 }


// ---- partial operations: a builtin's precondition must not be silently ignored ----
fn first(xs: List<Int>) -> Int
ensures result == 0
{ xs[0] }

fn half(x: Int) -> Int
ensures result == x
{ quot(x, 2) }

fn rem7(x: Int) -> Int
ensures result == x
{ x % 7 }

fn last_el(xs: List<Int>) -> Int
ensures result == 0
{ xs[xs.len() - 1] }

fn drop_len(xs: List<Int>) -> Int
ensures result == xs.len()
{ xs.slice(1, xs.len()).len() }

fn half_f(x: Float) -> Float
ensures result == x
{ x / 2.0 }

fn pop_head(xs: List<Int>) -> Int
ensures result == xs.len()
{ pop(xs).len() }

// ---- strings ----
fn bad_str_len(s: Str) -> Int
ensures result == 0
{ s.len() }

fn bad_str_eq(s: Str) -> Bool
ensures result
{ s == "x" }

fn bad_cat_len(s: Str, t: Str) -> Int
ensures result == s.len()
{ (s + t).len() }

// ---- lists ----
fn bad_len(xs: List<Int>) -> Int
ensures result == 0
{ xs.len() }

fn bad_rev_len(xs: List<Int>) -> Int
ensures result == xs.len() - 1
{ xs.len() }

// ---- U64 wraparound ----
fn u64_add_wrap(a: U64, b: U64) -> U64
ensures result >= a
{ a + b }

// ---- Float ----
fn bad_float_neg(x: Float) -> Float
ensures result == x
{ neg(x) }

fn bad_float_cmp(x: Float) -> Bool
ensures result
{ x >= 0.0 }

// ---- generics ----
fn bad_gen_id<T>(x: T) -> T
ensures result != x
{ x }

// ---- Option / sum type ----
type Opt = A(v: Int) | B(v: Int)

fn bad_opt(o: Opt) -> Int
ensures result == 0
{ match o { A(n) => n, B(n) => n } }

// ---- recursion: wrong step, wrong postcondition, and non-termination ----
fn dec_to_zero(n: Int) -> Int
requires n >= 0
ensures result == n
{ if n == 0 { 0 } else { dec_to_zero(n - 1) } }

fn wrong_len_rec(xs: List<Int>) -> Int
ensures result == xs.len() - 1
{ if xs.len() == 0 { 0 } else { 1 + wrong_len_rec(xs.slice(1, xs.len())) } }

fn no_termination(n: Int) -> Int
ensures result == 0
{ no_termination(n + 1) }

// ---- loops with a wrong postcondition ----
fn bad_loop(n: Int) -> Int
requires n >= 0 && n <= 100000
ensures result == n + 1
{ var i = 0; while i < n { i = i + 1 }; i }

fn bad_loop2(n: Int) -> Int
requires n >= 0 && n <= 100000
ensures result == 0
{ var i = 0; while i < n { i = i + 1 }; i }

// A loop with a WRONG invariant: it holds at the start but not after the first iteration, so the
// preservation check must fail (the interpreter raises E_INVARIANT on the second check).
fn bad_loop_inv(n: Int) -> Int
requires n >= 0 && n <= 100000
ensures result == n
{ var i = 0; while i < n invariant i == 0 { i = i + 1 }; i }

// ---- arithmetic / builtins ----
fn bad_min(x: Int, y: Int) -> Int
requires x <= y
ensures result == y
{ x }

fn bad_abs(x: Int) -> Int
ensures result == x
{ abs(x) }

fn bad_to_float(n: Int) -> Float
ensures result == to_float(n)
{ to_float(n) + 1.0 }

fn tail_sum(xs: List<Int>) -> Int
ensures result == 0
{ if xs.len() == 0 { 0 } else { xs[0] + tail_sum(xs.slice(1, xs.len())) } }

fn bad_sort_len(xs: List<Int>) -> Int
ensures result == 0
{ sort(xs).len() }

// concrete bad identity: the generic bad_gen_id<T> above is property-tested only through its
// instantiations; this non-generic version is the one the property tester refutes directly.
fn bad_id(x: Int) -> Int
ensures result != x
{ x }

// ---- ToDo R5 (v0.70): modular calls — five must-not-prove cases. A caller may assume a callee's
// contract only if the callee is proved, so none of these may report "proved".

// R5a: a call violating the callee's requires (the callee is fine; the caller is refuted, replayed)
fn mod_inc(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == x + 1
{ x + 1 }

fn bad_mod_call(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == x + 2001
{ mod_inc(x + 2000) }

// R5b: a wrong callee contract — the callee is refuted, so the caller must not be proved
fn bad_mod_inc(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == x
{ x + 1 }

fn via_bad_inc(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result == x + 1
{ bad_mod_inc(x) }

// R5c: an unproved callee (no structural termination) — the caller must stay unknown
fn no_term_callee(n: Int) -> Int
ensures result == 0
{ if n == 0 { 0 } else { no_term_callee(n + 1) } }

fn via_no_term(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == 0
{ no_term_callee(n) }

// R5d: a caller relying on a property the callee does not promise (result >= 0 is promised,
// result > 5 is not) — refuted or unknown, never proved
fn mod_pos(x: Int) -> Int
requires x >= -1000 && x <= 1000
ensures result >= 0
{ abs(x) }

fn via_mod_pos(x: Int) -> Int
requires x >= -100 && x <= 100
ensures result > 5
{ mod_pos(x) }

// R5e: mutual recursion (a call-graph cycle of length 2) — both functions stay unknown
fn mutual_a(n: Int) -> Int
ensures result == 0
{ if n == 0 { 0 } else { mutual_b(n - 1) } }

fn mutual_b(n: Int) -> Int
ensures result == 0
{ if n == 0 { 0 } else { mutual_a(n - 1) } }

// ---- ToDo R.1 (review of v0.67-v0.75), F1: a callee's contract may only be assumed where the call is evaluated. v0.70
// assumed it unconditionally — even behind `&&`/`||` short-circuit and in the untaken branch of a
// value-level `if` — so a callee whose ensures restates its requires leaked that requires into the
// caller and made the other branch vacuous. Both were falsely "proved" by v0.70-v0.75.
fn dom_id(x: Int) -> Int
requires x >= -100 && x <= 100
ensures result == x && x >= -100 && x <= 100
{ x }

// R.1 F1a: the call is behind `&&`; for n < -100 the else-branch returns n < 0
fn guarded_call(n: Int) -> Int
ensures result >= 0
{ if n >= -100 && n <= 100 && dom_id(n) == n { 0 } else { n } }

// R.1 F1b: the call is in one branch of a value-level `if` inside a `let`
fn if_call_leak(n: Int) -> Int
ensures result >= 0
{ let t = if n >= -100 && n <= 100 { dom_id(n) - n } else { n }; t }

// R.1 F2: the callee's ensures says nothing about its result, so the then-branch only has spurious
// counterexamples; the real one is in the else-branch. v0.75 answered unknown (its replay-and-block
// search was dead — `_replay_fails` returns a tuple since v0.75 — and it stopped at the first path).
fn dom_only(x: Int) -> Int
requires x >= -100 && x <= 100
ensures x >= -100 && x <= 100
{ 0 }

fn then_call(n: Int) -> Int
ensures result >= -100
{ if n >= -100 && n <= 100 { dom_only(n) } else { n } }

// R.1 F13: a function without `ensures` is "proved" only when it is total under its requires (the R5
// rule for callers of such functions); b >= 0 still admits b = 0
fn div_nonneg(a: Int, b: Int) -> Int
requires b >= 0 && a > -1000 && a < 1000
{ a / b }

// ---- ToDo R1 (v0.67): obligation accounting — every construct the SMT backend translates must
// have a must-not-prove case. These eight were falsely "proved" by v0.66 (the obligation was
// created and never verified). The full construct->case table lives in tools/smt_coverage.json
// and the gate checks it.

// R1a: arguments of the recursive call other than the decreasing one are evaluated (k / 0 raises)
fn rec_arg(xs: List<Int>, k: Int) -> Int
ensures result >= 0
{ if xs.len() == 0 { 0 } else { rec_arg(xs.slice(1, xs.len()), k / 0) } }

// R1b: obligations of a loop `with` binding (a let inside a while body)
fn with_div(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    var i = 0
    while i < n
    invariant 0 <= i && i <= n
    decreases n - i
    {
        let d = n / (i - i)
        i = if d > 0 { i + 1 } else { i + 1 }
    }
    i
}

// R1c: obligations of a `let` binding before a loop
fn let_before_loop(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    let k = 100 / n
    var i = 0
    while i < n
    invariant 0 <= i && i <= n
    decreases n - i
    {
        i = if k > 0 { i + 1 } else { i + 1 }
    }
    i
}

// R1d2: obligations of the path condition of a branch that ends in a loop
fn cond_before_loop(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    if 100 / n > -1 {
        var i = 0
        while i < n
        invariant 0 <= i && i <= n
        decreases n - i
        { i += 1 }
        i
    } else { n }
}

// R1d: both branches end in a loop, so nothing re-checks the condition's `100 / n`
fn cond_loops(n: Int) -> Int
requires n >= 0 && n < 1000
ensures result == n
{
    if 100 / n > -1 {
        var i = 0
        while i < n
        invariant 0 <= i && i <= n
        decreases n - i
        { i += 1 }
        i
    } else {
        var j = 0
        while j < n
        invariant 0 <= j && j <= n
        decreases n - j
        { j += 1 }
        j
    }
}

// R1e: equality on List<Float> is Python element equality in the interpreter (0.0 == -0.0),
// structural in Z3 — so the SMT must refuse, not prove
fn list_zero(x: Float) -> Bool
requires x == 0.0
ensures !result
{ [x] == [neg(x)] }

// R1f: equality on a List<Float> containing a computed NaN (inf - inf): two distinct NaN objects
fn nan_list2(x: Float) -> Bool
requires x == x
ensures result
{ [x - x] == [x - x] }

// R1g: a string literal above 0x2FFFF (SMT-LIB's character range): the SMT must refuse.
// Counterexample via run: `max_char("\U00030000")` fails with E_ENSURES.
fn max_char(s: Str) -> Bool
requires s.len() == 1
ensures result
{ s <= "𯿿" }


// ---- ToDo R14 (v0.78): guarded self-calls in induction must not prove what is false ----
// the same arguments again: the recursion does not terminate for n != 0 and k >= 2
fn depth_and_noterm(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0
{ if n == 0 { 0 } else { if k >= 2 && depth_and_noterm(n, k) >= 0 { 1 } else { 0 } } }

// false at n == 0
fn depth_and_bad(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 1
{ if n == 0 { 0 } else { if k >= 2 && depth_and_bad(n - 1, k - 1) >= 0 { 1 } else { 0 } } }

// false at n == 0 (result < n)
fn depth_if_bad(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0 && result < n
{ if n == 0 { 0 } else { let t = if k >= 2 { depth_if_bad(n - 1, k - 1) } else { 0 }; t + 1 } }

// k == 1: `k < 1` is false, so the call runs with k - 1 == 0, violating its own requires
fn depth_or_req(n: Int, k: Int) -> Int
requires n >= 0 && n <= 100 && k >= 1 && k <= 100
ensures result >= 0
{ if n == 0 { 0 } else { if k < 1 || depth_or_req(n - 1, k - 1) >= 0 { 1 } else { 0 } } }

// ---- ToDo R.2 F15 (v0.78): a call's contract holds only if its arguments evaluated. v0.70-v0.77
// assumed `ensures result == x` for `id_ens(n + 1)` and so "proved" that n + 1 fits in i64:
// arg_ovf_call and arg_ovf_ens were falsely proved (both raise E_OVERFLOW at n = i64::MAX).
fn id_ens(x: Int) -> Int
ensures result == x
{ x }

fn arg_ovf_call(n: Int) -> Int
ensures true
{ id_ens(n + 1) }

fn arg_ovf_ens(n: Int) -> Int
ensures result == n + 1
{ id_ens(n + 1) }

// the induction hypothesis must not discharge the recursive argument's overflow check either
fn count_up(xs: List<Int>, n: Int) -> Int
ensures result == n + xs.len()
{ if xs.len() == 0 { n } else { count_up(xs.slice(1, xs.len()), n + 1) } }

// R.2 F25: a typed empty list `[]` (core (nil T)) was an internal SMT error; it has length 0
fn nil_len_wrong(k: Int) -> Int
requires k >= 0 && k <= 10
ensures result == 1
{ let xs: List<Int> = []; xs.len() + k * 0 }

// ---- v0.108: tuples, records, sum types, Option. All of these are false, or fail for some input. ----

// "proved" at least from v0.67 to v0.107: == on lists of lists of Float compared bit by bit, but 0.0 == -0.0
fn nested_zero(x: Float) -> Bool
requires x == 0.0
ensures !result
{ [[0.0]] == [[-0.0 * (x + 1.0)]] }

// the remainder of a negative number is negative
fn tuple_rem(a: Int) -> (Int, Int)
requires a >= -100 && a <= 100
ensures result.1 >= 0
{ (a / 7, a % 7) }

// the index in the case Some(i) is not checked
fn case_index(o: Option<Int>, xs: List<Int>) -> Int
ensures true
{ match o { Some(i) => xs[i], None => 0 } }

// a value that nothing reads is computed all the same
fn unread_index(xs: List<Int>) -> Int
ensures result == 0
{ let x = xs[0]; 0 }

// the v of the body is not the v of the contract: name_clash(1, 5) is 0 (found by tools/prove_data_fuzz.py before the release)
fn name_clash(n: Int, k: Int) -> Int
requires n >= 0 && n <= 9
ensures match Some(5) { Some(v) => k != v || result == 1, None => true }
{ if n == 0 { if k == 5 { 1 } else { 0 } } else { let v = 3; name_clash(n - 1, v) } }

// None says nothing about the elements that the loop has not seen
fn best_wrong(xs: List<Int>) -> Option<Int>
ensures result != None
{
    var best: Option<Int> = None
    var i = 0
    while i < xs.len() invariant i >= 0 && i <= xs.len() { best = Some(xs[i]); i += 1 }
    best
}

// an element can be the smallest Int there is, but not smaller
fn element_min(xs: List<Int>) -> Bool
requires xs.len() > 0
ensures result
{ xs[0] > -9223372036854775807 - 1 }

// ---- v0.113 ----

// "proved" from v0.63 to v0.112: running the counterexample took more than 2 s, and then it was forgotten
fn slow_counterexample(n: Int) -> Int
requires n == 40000000
ensures result == 0
{
    var i = 0
    while i < n invariant 0 <= i && i <= n decreases n - i { i = i + 1 }
    i
}

// "proved" up to v0.112: z3 read the six characters \u{41} as the letter A
fn backslash_length(n: Int) -> Int
requires n == 0
ensures result == 1
{ "\\u{41}".len() + n }

fn backslash_equal(s: Str) -> Bool
requires s == "A"
ensures result
{ s == "\\u{41}" }

// ---- v0.114 ----

// "proved" up to v0.113: `/` had no overflow check in the interpreter, so the only counterexample, the smallest Int and -1, ran without an error there (found by tools/second_prover.py)
fn divide_smallest(a: Int, b: Int) -> Int
requires b != 0
ensures true
{ a / b }

// ---- v0.115 ----

fn same(x: Int) -> Int
ensures result == x
{ x }

// "proved" from v0.70 to v0.114: `same` promises an Int that equals n + 1, and that promise was used to prove that n + 1 is an Int
fn promise_before_let(n: Int) -> Int
ensures true
{
    let x = n + 1
    same(x)
}

fn promise_in_ensures(n: Int) -> Int
ensures same(result) == result
{ n + 1 }

fn promise_in_recursion(n: Int, a: Int) -> Int
requires 0 <= n && n <= 10
ensures true
{
    if n == 0 { a } else {
        let b = a + 1
        promise_in_recursion(n - 1, same(b))
    }
}

// a helper without `ensures` is read through (v0.115): what can go wrong in it goes wrong here
fn next(x: Int) -> Int { let y = x + 1
  same(y) }
fn read_through(n: Int) -> Int
ensures true
{ next(n) }

fn is_small(n: Int) -> Bool { n < 10 }
fn condition_by_name(n: Int) -> Int
requires n < 11
ensures is_small(result)
{ n }
