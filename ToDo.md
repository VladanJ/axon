# Axon ToDo — what would make Axon worth choosing over Python/Rust for LLM-driven development

This file is a work order for an LLM implementer. It comes from five code reviews of v0.25–v0.75
(see `CHANGELOG.md` v0.51, v0.57, v0.58 for what the first three found and fixed; section **R**
lists the findings of the fourth, all done by v0.75; section **R.1** lists the findings of the fifth,
mostly fixed by the reviewer in v0.76, and the tasks R12–R17, done in v0.78 together with the
findings F15–F19 of section **R.2**). The review sections are done, and so are P1-4, P2-5, P2-6 and
P3-7 (v0.79–v0.90): nothing in this work order remains open (see the status summary at the end).
Each task has:

- **Why** — the concrete problem, with evidence from this repository.
- **What** — the required behaviour (design freedom is allowed where noted).
- **Proof of done** — the evidence you must produce. A task without its proofs is not done.

Read the ground rules first: most problems found in earlier reviews were not missing features but
unverified claims, soundness holes and silent behaviour changes.

Priorities: **P0** (trust) before **P1** (scale) before **P2** (performance/interop) before **P3**
(ergonomics). Do one task (or one coherent part of a task) per version/commit.

---

## 0. Ground rules (apply to every task)

These exist because each of them was violated before:

| # | Rule | What went wrong before |
|---|---|---|
| G1 | **No unverifiable claims.** Every number or "0 mismatches" in `CHANGELOG.md`/`README.md` must be produced by a *committed* script, and the entry must quote the exact command. | v0.41–v0.55 claimed "0 mismatches vs zlib/hashlib/heapq/re/…" with no committed harness; v0.56 claimed "319× faster" — loops were in fact not faster at all (fixed in v0.57). |
| G2 | **Every fix gets a regression test that fails on the previous commit and passes on the new one.** Put both outputs (before/after) in the commit message or CHANGELOG entry. | Several "fixes" had no test, so their effect was never demonstrated. |
| G3 | **Run the full regression gate (task 0) before every commit** and compare against the previous commit. Every difference must be explained in the CHANGELOG. | Regressions (e.g. a `fold` over 60,000 strings failing with `E_DEPTH` in v0.56) were shipped unnoticed. |
| G4 | **Every oracle/harness needs a negative control:** show it reports failures when the reference or the implementation is deliberately broken. | A harness that can never fail proves nothing. |
| G5 | **Hash stability.** Compare `axon.py hash` of every example against the previous commit. Changed hashes must be intentional and listed in the CHANGELOG. | v0.53 silently changed 31 function hashes (restored in v0.57). |
| G6 | **Soundness over completeness.** When a verifier is unsure it must answer `unknown`, never `proved`. | v0.36–v0.40 provers reported "proved" for false contracts in 5 different ways (fixed in v0.51). |
| G7 | **Never weaken a check or edit an expected value to make a test pass.** If an old expected value was wrong, say so explicitly and show why. | — |
| G8 | **Optimizations must not change observable behaviour.** Compare the *full* JSON output of `axon.py test` (not only the summary line) and `tools/difftest.py` results before/after. | The v0.56 rope made `show(a + b)` return a quoted string in the interpreter only. |
| G9 | **The interpreter and compiled Rust must agree** on values *and* on errors (see P0-2). Any new builtin or type needs a `tools/difftest.py` run in the same commit. | `show` quoting, float division by zero, `min`/`max` with NaN and left shifts all diverged at some point. |
| G10 | **One version per commit**, CHANGELOG newest-first, honest scope notes ("not done", "limitation"). | — |
| G11 | **This file is the specification; do not rewrite it.** You may only change a task's status line and append to "Already done". Never delete or reword a requirement. If you think one is wrong, add a "Proposed change" note below it and keep the requirement. Evidence goes into the CHANGELOG. | v0.63–v0.66 replaced P0-1, P0-2 and P1-3 with "what was done" reports: the modular-calls requirement disappeared, and two false statements were added (R9). |
| G12 | **No `E_INTERNAL`, ever.** Every command on every input either succeeds or reports a documented error code. A missing or too-old optional dependency (z3, cargo) degrades to `unknown` or a documented error. The gate checks this. | v0.64 made `prove` crash on 28 examples without z3; z3 4.8.12 crashes on `z3.Abs`; `axon.py rust` crashes on a program the checker accepts (R3, R7). |
| G13 | **Soundness coverage is per construct, not per count.** Every construct a verifier translates needs at least one must-not-prove case, and a fuzzer explores combinations. | The 42-case must-not-prove suite had no recursive call with extra arguments, no `let`/`with` around a loop and no list equality: six false proofs (R1, R2). |
| G14 | **A regression test must be able to fail.** Before relying on a test, show it fails on the old behaviour. When the behaviour is an error, use an expected-failure test (R8). | All 22 unit tests of `examples/semantics.axs` also pass on v0.63, which had no overflow checks (R8). |
| G15 | **A version requirement names the failure it avoids**, with a reproducer, and is established by running the gate *and the fuzzer* on the versions it names. | v0.69 required z3 ≥ 4.9 because of a false claim about `Int2BV`. The reviewer then lowered it to 4.8.12 after running only the suites, but 4.8.12 deadlocks in z3's timer (R.1 F4). |
| G16 | **When a function's return shape changes, update every caller in the same commit** (grep for the name) and add a test that fails if a caller still uses the old shape. | v0.75 made `_replay_fails` return `(ok, err)`; three callers kept testing it as a bool, a tuple is always truthy, and the counterexample search silently died (R.1 F2). |

---

## R.1 Review of v0.67–v0.75 (2026-12-03): findings, what v0.76 fixed, what is open — R12–R17 done (v0.78)

A reviewer re-ran the claims of v0.67–v0.75 (R1–R11) and attacked the new code. Much of it holds:
- R3/R4 behave as specified with `AXON_NO_Z3=1`.
- R6: imported generic types, same-named local/imported types and qualified constructors work;
  difftest gives 200 cases, 0 mismatches.
- R7 conflicts are detected, and the R8 codes pass in both backends.
- No example produces `E_INTERNAL`.

But **R5 (modular calls) reopened R1: the SMT backend again said "proved" for false contracts**
(F1), and a v0.75 refactoring silently disabled the counterexample search (F2). The reviewer fixed
F1–F10, F13 and F14 in **v0.76**; see `CHANGELOG.md` v0.76 for commands, before/after outputs and
negative controls. **R12–R17 below are open.**

### R.1.0 Findings (all reproduced; status after v0.76)

| # | Severity | Finding | Status |
|---|---|---|---|
| F1 | **critical** | `call_val` assumed a callee's `ensures` **unconditionally** (`call_assume`), also where the call is not evaluated: behind `&&`/`\|\|` short-circuit and in the untaken branch of a value-level `if`. A callee whose `ensures` restates its `requires` (`dom_id`: `requires -100 <= x <= 100`, `ensures result == x && -100 <= x <= 100`) leaked that range into the caller and made the other branch vacuous: `fn guarded_call(n: Int) -> Int ensures result >= 0 { if n >= -100 && n <= 100 && dom_id(n) == n { 0 } else { n } }` was **proved** (false for `n = -101`), as was `let t = if … { dom_id(n) - n } else { n }; t`. The assumption also discharged the callee's own `requires` obligation (circular). | **Fixed (v0.76).** `SMT.guard` holds the conditions under which the current subterm is evaluated (short-circuit operands, `if` branches); every obligation is `guard ⟹ cond`; a call assumes `guard ∧ requires(args) ⟹ ensures(args, r)` (always sound for a fresh `r` when the callee is proved total and correct). Cases `guarded_call`, `if_call_leak` in `prove_soundness.axs`. |
| F2 | high | v0.75 changed `_replay_fails` to return `(ok, err)`, but three callers still used it as a bool (a tuple is always truthy): `_solve_refute` (twice) and the no-z3 path of `_smt_or_legacy`. In the z3 path, the replay-and-block search accepted the first model, so when that model was spurious no other model was tried. The final `_certify` replay masked this as `unknown`. Without z3, the hand-written provers' refutations were no longer replayed at all (G6 for refutations). | **Fixed (v0.76).** Six must-not cases were `unknown` ("counterexample did not fail on replay") on v0.75 and are refuted on v0.76: `half_f`, `bad_float_neg`, `bad_float_cmp`, `bad_loop`, `bad_loop2`, `then_call`. `_z3_body` also no longer stops at the first `unknown` path. |
| F3 | medium | Obligations inside `&&`/`\|\|`/`if` were unguarded, so true idioms were unprovable: `xs.len() > 0 && xs[0] == 1`, `if b != 0 { a / b } else { 0 }` inside an expression. | **Fixed (v0.76)** by the same guard. `first_is_one`, `head_or_zero`, `guarded_in_dom`, `in_dom`, `safe_div`, `div_by_seven` in `prove_complete.axs` (v0.75: five of the six unbounded, through F3 or F13). |
| F4 | medium | R3 asked to *determine* the minimum z3 by running the gate on 4.8.12 and on current PyPI. v0.69 instead chose 4.9.0 and justified it with a false claim: that `Int2BV`'s argument order differs before 4.9, when 4.8.12 already has `(a, num_bits)`. The reviewer first lowered the minimum to 4.8.12 (also wrong: only the suites had been run, not the fuzzer). The fuzzer then hung, and the cause is a z3 bug: z3 < 4.9.0 can **deadlock** in its `scoped_timer` (Z3Prover/z3#5371, #5990, #6102). On 4.8.12, `fn f(a: Int) -> Int ensures true { a + 100 }` hangs `prove` forever at 0% CPU, and the solver timeout cannot interrupt it. | **Fixed (v0.76).** The minimum stays 4.9.0, now with the real reason in `axon_smt.py`, README and DESIGN.md §16. On z3-solver 4.9.0.0 the full gate is green (v0.77). The query above answers `unknown` (timeout); `prove_soundness` is identical to 5.4.1. |
| F5 | medium | The R10 snapshot pinned z3-4.13.3 outcomes, including the F1/F2-degraded ones, so the gate fails on any other z3 version. | **Fixed (v0.76).** The snapshot is keyed by z3 version (`{"by_z3": {version: results}}`): an exact comparison when the running version has an entry, format checks always, and `--update-r10` records an entry. Timeout and "no replayable counterexample" outcomes are volatile. Only `5.4.1` is pinned (R12). |
| F6 | medium | Gate gaps: the R7 step "`rust` on every example, never `E_INTERNAL`" was missing; `E_INTERNAL` inside expected-failure files was invisible; `examples/modules_types/` was not run; `prove_no_z3` only flagged `smt` proofs; per-file keys were basenames (`stdlib/main.axs` and `modules_types/main.axs` collide). | **Fixed (v0.76).** New `no_internal` step (check/render/rust on every example), test/prove output scanned for `E_INTERNAL`/`Traceback`, `modules_types/` included, any proof by smt/symbolic/inductive/ordered fails `prove_no_z3`, keys are paths relative to `examples/`. |
| F7 | medium | A constant overflow such as `test t fails E_OVERFLOW: 9223372036854775807 + 1` made the generated crate **fail to compile**: rustc's deny-by-default `arithmetic_overflow` lint. | **Fixed (v0.76).** The prelude allows `arithmetic_overflow` and `unconditional_panic`; the panic happens at run time as in the interpreter. |
| F8 | low | `tools/check_all.baseline.json` was not refreshed: no environment block, still v0.66's 537.3 s. | **Fixed (v0.76)** (refreshed from the full v0.76 gate). |
| F9 | high | The R2 fuzzer could not produce the F1 shape: its helper `g` only had `ensures result == x`, and no template put a call under `&&` or in one `if` branch. Run against v0.75 with seed 7 and 400 functions, the original generator found **0** violations. | **Fixed (v0.76).** Templates 6 (`guarded_call`) and 7 (`if_call`); the helper sometimes restates its `requires` in its `ensures`. Same seed against v0.75: **28 violations**; against v0.76: 0. |
| F10 | low | The status summary says the fuzzer ran 10,000 cases. The CHANGELOG (v0.68) says 20,000 *generated* (8,193 checked); R2 asks for ≥ 20,000 functions. | **Fixed (v0.76)**: 0 violations over 20,558 checked functions (seeds 3 and 4, 25,000 generated each, z3 5.4.1); see CHANGELOG. |
| F11 | low | `fails` became a reserved surface keyword (v0.73), so `module fails`, `let fails = …` and `fn fails(…)` no longer parse. | **Fixed (v0.78, R15).** |
| F12 | low | The R7 conflict message says `got ?` instead of the resolved type of the first use (e.g. `let r = Err(n)`, then `v + 1` and `v.len()`). | **Fixed (v0.78, R16).** |
| F13 | medium | R5 incomplete: `z3_prove` returned `unknown` for a function without `ensures` ("no ensures"). Such a function was never proved, so every caller was "relies on unproved". | **Fixed (v0.76).** Without `ensures`, "proved" means total under the requires. `div_nonneg` (b may be 0) is refuted, `safe_div` is proved, and `div_by_seven` is proved through it. |
| F14 | medium | Found by the v0.76 gate: surface `/` by zero is `precondition of builtin 'fdiv'` in the interpreter but `'quot'` in Rust, because Int/U64 `/` compiled to `ax_quot`/`ax_uquot` (G9). No example ever divided by zero through `/`, so difftest never saw it. | **Fixed (v0.76).** `ax_idiv`/`ax_udiv`. `semantics.axs` `idiv_raw`/`udiv_raw` give 10 difftest mismatches with the old mapping and 0 with the fix. |

### R12 (P0) — Run the gate on the z3 you use and on the minimum, and pin both snapshots — DONE (v0.77: 4.9.0, 5.4.1; v0.78: 4.13.4)

**Why.** The reviewer ran three z3 versions:
- z3 4.8.12: unusable (F4).
- z3 5.4.1 (PyPI): the full gate is green and the snapshot is pinned.
- z3 4.9.0, the documented minimum: only the suites and the fuzzer.

Your environment had 4.13.3, where nothing has been run since v0.76.

**How.**
1. In a venv, run `pip install z3-solver==4.9.0.0`.
2. Run `python3 tools/check_all.py --json --update-r10`.
3. Repeat steps 1–2 with your usual z3 (4.13.x).
4. If 4.9.0 fails or hangs anywhere, raise `Z3_MIN` to the oldest version that passes. Name the
   failure in the comment next to `Z3_MIN` (G15).

**Proof of done.**
- `tools/r10_snapshot.json` has entries for `4.9.0`, your version and `5.4.1`.
- The CHANGELOG quotes both gate summaries with their `environment` blocks.
- `python3 tools/prove_fuzz.py --seed 7 --count 400` reports 0 violations on each version and
  completes (a hang is a failure).

### R13 (P1) — The prover must not hang when the solver hangs — DONE (v0.78)

**Why.** F4 showed that a z3 bug can block `Solver.check()` uninterruptibly. Then `prove` hangs at
0% CPU, and a gate step only times out after 3,600 s.

**How.**
- Give every gate step a timeout sized to its normal duration times about 5 (e.g. `prove` of one
  file: 300 s; the quick fuzzer: 600 s already).
- Report a timeout as a failure that names the command, not as a missing result.
- Optional: in `axon.py prove`, a per-function wall-clock watchdog that reports
  `unknown: solver did not return within Ns`. A thread calling `z3.main_ctx().interrupt()` is not
  enough for a deadlock; a subprocess per function is.

**Proof of done.**
- With a fake z3 whose `check()` sleeps forever (monkeypatched in a test script), the gate fails
  within its step timeout and names the file.

### R14 (P1) — Guarded self-calls in structural induction — DONE (v0.78)

**Why.** The F1 guard is used by `_z3_body` and `_z3_loop`, but not by `_z3_induct`. A
self-call behind `&&`/`||` or in one branch of a value-level `if` is not handled by the induction
at all. These three true contracts are all `unbounded` on v0.75 and on v0.76 (verified with z3
5.4.1). The recursive `requires` (`k >= 1`) holds only where the call is evaluated:
```
fn depth_and(n: Int, k: Int) -> Int
requires n >= 0 && k >= 1
ensures result >= 0
{ if n == 0 { 0 } else { if k >= 2 && depth_and(n - 1, k - 1) >= 0 { 1 } else { 0 } } }
// -> unbounded: "relies on unproved depth_and" (the self-call in a condition goes the modular way)

fn depth_if(n: Int, k: Int) -> Int
requires n >= 0 && k >= 1
ensures result >= 0 && result <= n
{ if n == 0 { 0 } else { let t = if k >= 2 { depth_if(n - 1, k - 1) } else { 0 }; t + 1 } }
// -> unbounded: "no replayable counterexample found" (no induction hypothesis for this call)

fn depth_or(n: Int, k: Int) -> Int
requires n >= 0 && k >= 1
ensures result >= 0
{ if n == 0 { 0 } else { if k < 2 || depth_or(n - 1, k - 1) >= 0 { 1 } else { 0 } } }
```

**How.** Handle self-calls in every expression position in `_z3_induct`. Register the
argument/decrease obligations through `obligation()`, which applies the guard. Assume the
induction hypothesis as `guard ∧ requires(args) ⟹ ensures(args, r)`, like F1; the decrease
obligation is guarded too.

**Proof of done.**
- `depth_and`, `depth_if` and `depth_or` become proved (add them to `prove_complete.axs`).
- Must-not cases (add them to `prove_soundness.axs`), never proved:
  - `depth_and` calling `depth_and(n, k)` (no decrease, loops forever for `k >= 2`): unknown or
    refuted;
  - each of the three with `ensures result >= 1` (false at `n == 0`): refuted.
- The fuzzer has a template with a self-call under `&&`. Its negative control against v0.76 must
  produce 0 violations: v0.76 is incomplete here, not unsound, so this proves the template runs.

### R15 (P2) — `fails` as a contextual keyword (F11) — DONE (v0.78)

**How.**
- `fails` is a keyword only directly after `test NAME`. Everywhere else it is an identifier.

**Proof of done.**
- A must-check file with `module fails`, `fn fails(x: Int) -> Int` and `let fails = 1` checks,
  runs and transpiles.
- `semantics.axs`'s expected-failure tests still pass in both backends.

### R16 (P2) — The R7 conflict message names the resolved type (F12) — DONE (v0.78)

**How.**
- When an inference variable conflicts, print its type as fixed by the first use, together with
  that use's line: "`v` is used as Int at line 7 and as List<…> at line 9".

**Proof of done.**
- The reviewer's probe (`let r = Err(n)`, then `v + 1` and `v.len()` in two `match`es) reports
  both types and both lines.
- A case in `tools/check_generic_bad.py` pins the message.

### R17 (P1) — Fuzzer: fewer invalid functions, calls everywhere — DONE (v0.78)

**Why.**
- 59% of generated functions are discarded as invalid, which wastes about half of every run.
- Calls appear only in a few templates.

**How.**
- Classify invalid functions by reason (print counts per reason) and fix the top reasons in the
  generator.
- Let the grammar generate calls to 1–3 helpers with random contract strength (exact, weaker,
  restating requires, none) in every expression position: short-circuit operands, `if`
  conditions and branches, `let` values, loop bodies and loop conditions.

**Proof of done.**
- Invalid share below 25%.
- Against v0.75 (`git worktree add /tmp/v075 15f6975`), violations within 2,000 functions show
  both F1 shapes.
- 0 violations over ≥ 20,000 **checked** functions on HEAD (paste seed and counts).

---

## R.2 Findings while implementing R12–R17 (v0.78), P3-7 (v0.84) and CI (v0.85) — all fixed

| # | Severity | Finding | Fix and evidence (CHANGELOG v0.78) |
|---|---|---|---|
| F15 | **critical** | A call's contract was assumed even where its **arguments** fail. `fn f(n: Int) -> Int ensures true { g(n + 1) }`, with `g` proved by `ensures result == x`, was **proved** on v0.70–v0.77. Assuming `r == n + 1` with `r` in i64 range implies `n + 1` fits, so the call discharged its own argument's overflow check. Yet `f(9223372036854775807)` raises `E_OVERFLOW`. Found because the first R14 draft did the same for self-calls (`count_up`). | A call assumes `guard ∧ args_ok ∧ requires(args) ⟹ ensures(args, r)`, where `args_ok` are the obligations of evaluating its arguments (`call_val`, `self_call_val`). `arg_ovf_call`, `arg_ovf_ens` and `count_up` in `prove_soundness.axs`. The fuzzer template `arg_overflow_call` finds it in v0.77 and v0.75 within 2,000 functions. |
| F16 | medium | R10 claimed a "surface line" per failure, but every reported line was the **function header**: `_re_expr` (module qualification, since v0.65) rebuilt every expression list, so the line marks of all sub-nodes were lost. | Rewritten nodes inherit their line, and marked nodes are kept alive (`axon_surface.MARKED`), so `id()` keys cannot be reused. R10 lines now point at the failing `ensures` or body line. All snapshot entries were re-recorded (`check_all.py --r10-only --update-r10`). |
| F17 | medium | The documented no-z3 mode did not pass the gate. Replayed refutations from the hand-written provers had no obligation or line (R10 format), and the completeness threshold on `prove_complete.axs` assumed z3. | `_replay_report` adds obligation/error/path/line from the replay's error. The threshold is skipped (recorded) without z3. CI runs the quick gate without z3. |
| F18 | high | The R2 fuzzer discarded **58%** of its functions because of rendering bugs:<br>- string literals were printed bare;<br>- `True`/`False`/`!=`/`(u64 N)` were printed, which core does not have;<br>- the recursion argument order was fixed;<br>- `cond_loops_body` had no `return` (the R1 `cond_loops` class was never generated by the grammar);<br>- a `with` name was used out of scope.<br>Calls went to one helper only. | 0% invalid at seeds 5, 7 and 42. 1–3 helpers with exact, weaker, restating or no ensures, called in every Int position, loop bodies and loop conditions. Violations report their generator source. |
| F19 | medium | The Rust backend typed a never-resolved `?` inside a resolved type as `_` (`Result<Rc<Vec<_>>, i64>`), which rustc cannot infer (E0283). R7 specified `()`. | Unresolved inference variables in inferred let types compile as `()` (`r7_flex.axs` `len_first`). |
| F20 | high | Found in v0.84 by the P3-7 benchmark. `axon_rust.transpile` on a module from `axon.load()` (the Python API, which `benchmark/harness.py` uses) emitted **no functions**, only tests. `RustGen.crate` kept a function only if `fn_mod.get(name) == ""`, and modules without a module graph have no `fn_mod`. Broken since v0.65. Every Axon benchmark solution failed to compile in the harness. The CLI (`load_file`) was not affected. | `fn_mod.get(name, "")`. New gate step `api_transpile`: every import-free example (50 files, 633 functions) is loaded via `axon.load`, checked, and transpiled; every function must be emitted. **Negative control:** with the fix reverted, the step fails. |
| F21 | low | `axon.py rust` on a module with tests but no functions failed with `E_INTERNAL` (`'RustGen' object has no attribute 'cur_fn'`) when a test used `let`. Found while building the F20 negative control. Tests emitted after functions also read the *last* function's `?`-let records. | `cur_fn` is initialised and reset to `None` before the tests. `examples/tests_only.ax`: check/test/prove/hash/render/rust OK, `cargo test` 2/2. |
| F22 | high | Found in v0.85 because the CI full gate of v0.81 ran for over 75 minutes (v0.80: 18). Since v0.81 a non-terminating self tail call loops instead of failing fast with `E_DEPTH`. `tools/difftest.py` skipped each 2 s interpreter timeout and retried, up to 2,500 tries per function. `prove_soundness.axs` (`no_termination`, …) went over any timeout. | difftest stops a function after 10 slow cases (`slow_functions` in its output and in the gate report), like the property tester's `W_SLOW`. `prove_soundness.axs`: 105 s, 4,810 cases, 0 mismatches. |
| F23 | high | Also v0.81: the Rust tail-call loop pushed the `ensures` frame after evaluating the arguments. An argument that moves a parameter (`let __a0 = xs;`) made the push a use after move, so `binsearch_recursive.ax` did not compile (E0382). | The frame is pushed first. `cargo test` 4/4 with and without contracts, difftest 632 cases, 0 mismatches. |
| F24 | medium | `axon_smt._gate` reported a counterexample replay that *timed out* (2 s alarm) as "did not fail on replay (spurious…)". Under load this flipped `bad_loop` and broke the R10 snapshot. | A distinct reason with "timeout" (volatile in R10, like solver timeouts). `_gate` on a 5.5M-iteration replay: v0.84 "spurious", v0.85 "timeout". |
| F25 | medium | Found in v0.86 by the gate on a new example: the SMT encoded a typed empty list `[]` (core `(nil T)`) with the element sort, so z3 raised "Non-sequence … passed to Empty". Every function with `var xs: List<Int> = []` was `unbounded` with an `internal:` reason since v0.63. | `(nil T)` is `Empty(Seq(T))`. `prove_complete.axs` `nil_len` proved; `prove_soundness.axs` `nil_len_wrong` refuted (in `smt_coverage.json`). |
| F26 | high | Found by the v0.88 full gate: the per-case timer raised `_Slow` from the signal handler. Python runs handlers late (after a long C operation such as freeing a 100,000-frame traceback), so the exception could land in an `except`/`finally` after the case had finished; difftest of `prove_soundness.axs` crashed. Pre-existing, made likely by deeper recursion. | The handler only sets a flag; the interpreter polls it per call, loop iteration and `forall`/`exists` step and raises inside the case (`arm`/`disarm`). |
| F27 | low | Noticed in v0.83, fixed in v0.89: `load_file` (every CLI command) stripped the `(module ...)` forms before building the module, so every module loaded by path was named `main` (in `render`, `graph` and the Rust crate name) since v0.65. | The root module gets its declared name, or the file name without a `module` line (as documented). Crate names that clash with Rust's own crates get `_ax`. Full gate green with the new crate names. |

---

## R. Review of v0.59–v0.66 (2026-12-02): open findings — do these first

A reviewer re-ran every claim of v0.59–v0.66 and tried to break the new code. Much of it holds
(the gate, the oracles, one semantics, function-level modules). But the most important property —
**"proved" can be trusted** — does not hold yet: the SMT backend reports "proved" for wrong
contracts in six different ways. Fix the items below **in order** before starting P1-4 part 2.
Reproducers are in [`examples/review_v066/`](examples/review_v066/README.md) (a subdirectory, so the
gate does not run them yet; move each case into the regular suites once its finding is fixed).

### R.0 Verdict per task (what the review found)

| Task | Status | Evidence |
|---|---|---|
| Task 0 gate | **Done** | `python3 tools/check_all.py` reproduced green (970 s here): 42 files, 55,833 difftest cases, 1,721 contract mutants, 38/38 replays. Needs z3 (see R3). |
| P0-1 trusted proofs | **Not done** | R1 (six false proofs), R2 (no systematic coverage), R3 (crashes without/with old z3), R4 (hand-written provers prove alone), R5 (modular calls dropped). |
| P0-2 one semantics | **Done**, one proof gap | Reviewer probe `examples/review_v066/semantics_probe.axs`: 1,263 interpreter-vs-Rust cases incl. 423 error outcomes, 0 mismatches. Gap: R8 (the overflow unit tests cannot fail). |
| P1-3 modules | **Partial** | Functions work (40/40 stdlib hashes unchanged, diamond imports, same-named private helpers, Rust). Types cannot be imported: R6. |
| P1-4 type system | Part 1 of 3 | Generic sum types behave on the reviewer's probes except R7. Suites 16/30 must-not, 15 functions/30 must-check (complete them with parts 2–3). |
| P2, P3 | Not started | — |

### R1 (P0, critical) — Six false "proved" results in the SMT backend — DONE (v0.67)

**Why.** Each of these functions has a wrong contract (`python3 axon.py test` finds a counterexample
for every one, and `tools/adversarial.py` flags all six), yet `python3 axon.py prove` reports
"proved". Reproducer: `examples/review_v066/smt_false_proofs.axs`. Every case is the same bug class:
**`axon_smt.py` creates an obligation (or translates an expression) and never verifies it.**

| Case | Construct | Where in `axon_smt.py` (v0.66) | Counterexample |
|---|---|---|---|
| `rec_arg` | arguments of the recursive call other than the decreasing one are never evaluated | `_z3_induct`: the call's `args` are only substituted into the requires/ensures (`_subst_many`), never translated on their own | `rec_arg([0], k)` evaluates `k / 0` |
| `with_div` | obligations of loop `with` bindings (a `let` inside a `while` body) | `_z3_loop`: `for wn, wx in ws:` appends obligations that no `_verify` call receives | `n = 1` |
| `let_before_loop` | obligations of `let` bindings before a loop | `_z3_loop`: `for n, e in lets:` — same | `n = 0` |
| `cond_loops` | obligations of the path condition of a branch that ends in a loop | `_z3_body`: `pc_obls` is computed but the loop branch never passes it to `_verify` | `n = 0` |
| `list_zero` | `==` on `List<Float>` | `SMT.bool`, `h == "="`: Z3 sequence equality is structural, Python compares elements with `==` (`[0.0] == [-0.0]` is `True`) | `x = 0.0` |
| `nan_list2` | `==` on `List<Float>` containing a computed NaN | same (`[x - x] == [x - x]` is `False` in Python for `x = inf`: two distinct NaN objects) | `x = inf` |

**How.**

1. **Make the bug class impossible first (obligation accounting).** Replace the bare list
   `SMT.obl` with an API that tracks every obligation from creation to discharge:
   - `smt.obligation(cond, what)` appends `(id, cond, what)` and returns the id; `what` is a short
     description with the source construct (e.g. `"fdiv divisor != 0"`).
   - `_verify(smt, ctx, obl_ids, ensures, timeout)` marks each id as discharged once it is proved.
   - At the end of `z3_prove`, if the status is "proved" but some created obligation was never
     discharged, return `("unknown", "internal: unverified obligation: <what>")`. The gate must
     fail on any result whose reason starts with `internal:` (it is a prover bug, not a result).
   - With this in place, every future "forgot to verify" becomes an honest `unknown`, never a false
     `proved`.
2. **Then fix each site** so the functions are actually proved or refuted:
   - `_z3_induct`: translate **every** argument of the recursive call with `smt.val` and verify its
     obligations under the step path context (`pos`). Build the induction hypothesis by binding the
     parameters to these translated values in a fresh environment (not by AST substitution), so each
     argument is evaluated exactly once. Check the recursive call's `requires` the same way.
   - `_z3_loop`, `with` bindings: verify the obligations of each `with` value under `pos` (the
     loop-continues context), in order (a later `with` may use an earlier one).
   - `_z3_loop`, `lets` before the loop: verify each binding's obligations under `ctx`, in order.
   - `_z3_body`, loop branch: verify `pc_obls` before calling `_z3_loop`.
   - Path-condition obligations, everywhere: verify the obligations of condition `c_k` under
     `requires ∧ c_1 ∧ … ∧ c_(k-1)` (the prefix), not under the full path that already assumes `c_k`.
     Assuming the condition whose evaluation you are proving safe is circular (e.g.
     `if xs[5] == xs[5] + 1` makes the context unsatisfiable). Today this is only harmless because
     the sibling branch re-checks the same obligation — which is exactly what broke in `cond_loops`.
     Make `_paths` yield each condition together with its prefix.
   - Equality on lists (and later on records/sum types) whose element type contains `Float`:
     return `None` (unknown). Python list equality is "identical object, or `==`" per element, which
     Z3 cannot model. Lists of `Int`/`Str`/`Bool`/`U64` keep structural equality (exact).
   - Strings: Z3 characters range over 0..0x2FFFF only (SMT-LIB), Python strings go to 0x10FFFF.
     `max_char` in the reproducer (`s <= "…"` for any 1-character `s`, where the literal is the raw
     character U+2FFFF — Axon has no `\u` escape) is wrong: U+30000 violates it. z3 4.8.12
     answers unknown; check it on a current z3. Rule:
     if a string literal in the function or its contract contains a code point ≥ 0x20000, answer
     unknown (documented residual: the contract would have to enumerate the top of the Z3 alphabet
     to exploit the gap).

**Proof of done.**
- `python3 axon.py prove examples/review_v066/smt_false_proofs.axs` → **0 proved**; each refuted
  case carries a counterexample that `tools/replay_refutations.py` confirms. Move all cases into
  `examples/prove_soundness.axs` (≥ 50 wrong contracts afterwards) and delete the reproducer.
- **Negative control for obligation accounting:** temporarily remove one of the fixes above (e.g.
  the `with` verification); the affected function must report `unknown` with reason
  `internal: unverified obligation …` (not "proved"), and the gate must fail. Paste both runs.
- **Coverage table (G13):** in the header of `prove_soundness.axs` (or a JSON file the gate reads),
  list every construct the SMT backend translates — every head handled in `SMT.val`/`SMT.bool`,
  `let`, `if` condition, each loop clause (init, invariant, until, decreases, with, next, result),
  `let` before a loop, recursion (base, step, every argument, recursive `requires`) — and name the
  must-not-prove case that covers it. The gate fails if a listed case is missing or proved.
- `prove_complete.axs` still ≥ 29 proved; `tools/prove_mutants.py` 0 violations; R2 0 violations.

### R2 (P0) — A prover fuzzer, so the next R1 is found by a tool, not a reviewer — DONE (v0.68)

**Why.** The must-not-prove suite was written by hand and missed six constructs. A grammar-based
fuzzer explores combinations nobody thinks of.

**How.** Add `tools/prove_fuzz.py --seed S --count N`:
- Generate small random functions from a grammar over the SMT fragment: parameters `Int`,
  `List<Int>`, `Str`, `Float`, `U64`; bodies from `let`, `if`, arithmetic, every partial operation
  (`get`, `slice`, `pop`, `quot`/`rem`/`div`/`mod`, `/`, `to_int`, `to_float`), list and string
  operations, `==` on every type, `while` loops with `invariant`/`decreases` and `let`s in the body,
  structural recursion with extra arguments. Contracts: `ensures result OP e` with a random `e`,
  sometimes the true value; random `requires`.
- For each function: run the SMT `prove` and the property tester (boundary generators, several
  seeds). A **violation** is "proved" plus a property-test counterexample. Print counts (generated,
  proved, refuted, unknown, violations) and every violation with its source.
- Deterministic for a given `--seed`; a `--quick` mode for the gate.

**Proof of done.**
- **Negative control:** run it against v0.66 (`git worktree add /tmp/v066 f8411cb`); it must find
  violations from at least four of the six R1 classes within 5,000 functions. Paste the output.
- After R1: **0 violations over ≥ 20,000 functions** (paste counts and the seed).
- The gate runs `--quick` (≥ 500 functions, fixed seed).

### R3 (P0) — `prove` must never crash because of z3 — DONE (v0.69)

**Why.**
- Without z3, `prove` crashes with `E_INTERNAL` on 28 of the example files. Cause, `axon_smt.py`
  line 35 (introduced in v0.64):
  `I64_LO, I64_HI = z3.IntVal(-(2**63)), z3.IntVal(2**63 - 1) if z3 else (None, None)` — the
  `if … else` binds only to the second element, so `z3.IntVal` runs even when `z3` is `None`.
- With z3 4.8.12 (the version Ubuntu 24.04 installs with `apt install python3-z3`), `prove` crashes
  on `prove_complete.axs` and `prove_soundness.axs`: `z3.Abs` does not exist in that version
  (used 3 times in `axon_smt.py`). No minimum z3 version is documented anywhere.
- The gate therefore only passes with a recent z3, and nothing tests the "z3 missing" path that
  README and DESIGN promise.

**How.**
- Fix line 35: `I64_LO, I64_HI = (z3.IntVal(-(2**63)), z3.IntVal(2**63 - 1)) if z3 else (None, None)`.
- Replace `z3.Abs(x)` with a local helper `_abs(x) = z3.If(x >= 0, x, -x)` — removes the version
  dependency.
- Add an environment variable `AXON_NO_Z3=1` that makes `axon_smt.py` behave as if z3 were missing
  (to test the fallback on any machine).
- At import, read `z3.get_version()`; below the documented minimum, behave as if z3 were missing,
  with the reason `z3 X.Y.Z too old (need >= …)`. Determine the minimum by running the full gate on
  z3 4.8.12 (apt) and on the current PyPI `z3-solver`.
- In `_smt_or_legacy`, wrap the call to `z3_prove` in `try/except Exception` and report that
  function as `unknown` with reason `internal: smt error: <type>: <message>` instead of crashing the
  whole command. (With R1's rule, the gate fails on any `internal:` reason, so bugs stay visible.)
- Document the requirement in README (install section) and DESIGN.md §16:
  `pip install "z3-solver>=X"` or `apt install python3-z3`, and what `prove` does without it.

**Proof of done.**
- New gate step `prove_no_z3`: `AXON_NO_Z3=1 python3 axon.py prove FILE` on every example — no
  `E_INTERNAL`, and no function "proved" except by the bounded `(domain ...)` prover (see R4).
- The full gate passes on z3 4.8.12 **and** on the current PyPI z3; paste both summaries (with
  `z3.get_version_string()`) in the CHANGELOG.
- The gate reports the z3 version it ran with.

### R4 (P0) — Without z3, the hand-written provers must not say "proved" — DONE (v0.69)

**Why.** `_smt_or_legacy` (in `axon.py`) falls back to `symbolic_prove`/`inductive_prove`/
`ordered_prove` when z3 is missing and returns their "proved". That violates G6 and P0-1 point 4
("they may never be the only reason for proved"). Worse, these provers predate v0.64 and model `Int`
as unbounded: `fn inc(x: Int) -> Int ensures result > x { x + 1 }` would be "proved", although
`inc(9223372036854775807)` raises `E_OVERFLOW`. (Today the R3 crash hides this.)

**How.** Preferred: delete `symbolic_prove`, `inductive_prove`, `ordered_prove` and their helpers
(z3 covers their fragment); keep the bounded `(domain ...)` prover. Acceptable alternative: without
z3 they may only *refute*, and only with a counterexample confirmed by `_replay_fails`; otherwise
`unbounded` with reason `z3 not available`. Update README, DESIGN.md §16 and SPEC accordingly.

**Proof of done.** With `AXON_NO_Z3=1`: `inc` above and `examples/symbolic.axs` report 0 proved;
`tools/adversarial.py` reports 0 symbolic proofs; the R3 gate step passes.

### R5 (P0, restored requirement) — Modular calls in the SMT backend — DONE (v0.70)

**Why.** P0-1 required "calls are modular: at a call site, prove the callee's `requires`, then
assume its `ensures`". v0.63 did not implement it, and the v0.63 rewrite of this file removed the
requirement without a note. Today any call to another function makes `prove` answer unknown, so only
leaf functions can be proved — most real code cannot.

**How.**
- At a call `g(a1, …, an)` to a pure user function (no effects; imported functions included):
  translate the arguments (verify their obligations), add the obligations
  `g.requires[params := args]`, and return a fresh constant `r` of `g`'s return sort with the
  assumptions `g.ensures[params := args, result := r]` (plus the i64 bounds for an `Int` result).
- **Soundness condition:** assuming `g`'s contract is only valid if `g` itself is proved (total and
  correct). Prove functions in reverse topological order of the call graph. A caller is "proved"
  only if every callee it uses is "proved"; otherwise report it `unknown` with reason
  `relies on unproved g`. Mutual recursion (a call-graph cycle longer than one) → unknown.
  Self-recursion keeps the structural-induction rule.
- A callee without `ensures` contributes its `requires` obligations and an unconstrained result.
  A generic callee is instantiated at the call's types; since generic functions are never "proved"
  today, their callers stay unknown.

**Proof of done.**
- `examples/prove_modular.axs`: ≥ 10 callers proved through callee contracts (e.g. `clamp` via
  `max`/`min` helpers, a distance via `abs`, list-length helpers), including one cross-module call.
- New must-not-prove cases (into `prove_soundness.axs`): a call violating the callee's `requires`
  (refuted, replayed); a wrong callee contract (callee refuted, caller not proved); an unproved
  callee (caller unknown); a caller relying on a property the callee does not promise (refuted or
  unknown, never proved); mutual recursion (unknown).
- `tools/prove_mutants.py` 0 violations, R2 fuzzer extended with calls: 0 violations.

### R6 (P1) — Imported types do not load; constructors clash across modules — DONE (v0.71)

**Why.** v0.65 claims "types and constructors are importable", but importing any module that
declares a type fails with `E_FORM … with a capitalized Name`. The module loader (`load_file` in
`axon.py`) renames the type to `mod.Name`, then `load_types` rejects it because the first character
of `t1.Pt` is not uppercase. No stdlib module and no `modules_bad` case declares a type, so this was
never exercised. Also, constructors live in one global table (`CTORS`), so two modules declaring a
`Circle` constructor would clash, and the hasher encodes constructors as `ctor:<TypeName>.<Ctor>`,
so module-prefixed type names would make hashes depend on the module.
Reproducers: `examples/review_v066/modules_types/` (`ut.axs` imports `t1.axs`; `main.axs` imports
`a.axs` and `b.axs`, which both declare `Circle`).

**How.**
- `load_types`: check the capitalization of the last dotted component.
- Naming scheme (document it in SPEC and SURFACE): inside its module a type and its constructors are
  used unqualified; from an importing module as `mod.Type`, `mod.Ctor(...)`, and in patterns
  `mod.Ctor(x) => …`. Register constructors internally under the qualified name, so two modules may
  both declare `Circle`. The surface parser must accept dotted names in type positions
  (`List<a.Shape>`) and in patterns.
- Visibility: either add `pub type` (a non-pub type used from another module is `E_PRIVATE`), or
  document that all types are importable.
- Values: decide what `vshow` prints for a constructor of an imported type (recommended: the
  unqualified name, so moving a type does not change any output), and make Rust's `AxShow` print
  exactly the same (difftest must agree).
- Hashing: replace `ctor:<TypeName>.<Ctor>` by a **content hash of the type declaration**
  (constructor names, field names and field types, type parameters by position, referenced types
  by their own content hash; mutually recursive types hashed together as one group) plus the
  constructor index. Moving a type between modules then changes no hash, and two different types
  that happen to share a constructor name never share a hash.
- Rust: emit each enum inside its module's `mod` and reference it as `crate::mod::Type::Ctor`
  from other modules.

**Proof of done.**
- The two reproducers load; `main.axs` uses both `a.Circle` and `b.Circle` and its test passes;
  difftest 0 mismatches; `cargo test` passes.
- **Move types without changing hashes:** split `examples/huffman.axs` (or `json.axs`) so its types
  live in their own module. Every function hash is unchanged (paste the empty hash diff, as for the
  stdlib split); tests pass; difftest 0 mismatches.
- `examples/modules_bad/` gains: unknown qualified constructor, constructor used unqualified from
  another module, private type (if `pub type` exists), an import name clashing with a local type.
  `tools/check_modules_bad.py` covers ≥ 8 cases.

### R7 (P1) — The unknown type `?` acts as a wildcard; the Rust backend crashes on it — DONE (v0.72)

**Why.** In `examples/review_v066/generic_unconstrained.axs`, `let r = Err(n)` has type
`Result<?, Int>`, and the checker accepts `v` (the `Ok` payload) as an `Int` in one `match` and as a
list in the next: `?` is treated as "anything" at each use instead of one unknown type per binding.
The interpreter never runs that branch, but `python3 axon.py rust` crashes with
`E_INTERNAL: TypeError: 'NoneType' object is not subscriptable`. v0.66 documents a related
limitation (unconstrained type arguments), but a crash violates G12.

**How.**
- When a `let` binds a value whose type contains `?`, replace each `?` with a fresh flexible
  inference variable owned by the current function, keep a per-function substitution, and unify on
  every use. The first use fixes the type; a conflicting later use is `E_TYPE` with both locations
  ("`v` is used as Int here and as List<…> there").
- An inference variable still unresolved at the end of the function is harmless in the interpreter
  (no such value ever exists), but the Rust backend needs a concrete type: emit `()` for it, or stop
  with a documented `E_RUST_INFER` whose fix suggests an annotation
  (`let r: Result<Int, Int> = Err(n)`). Never `E_INTERNAL`.
- Apply the same to generic calls with unconstrained type arguments (the v0.66 limitation
  `swap<E>(Ok(3))`).

**Proof of done.**
- The reproducer reports `E_TYPE`. At least five programs in which `?` is resolved by a later use
  are still accepted and transpile (add them to the must-check suite).
- New gate step: `python3 axon.py rust` on every example that checks (and every must-check file)
  succeeds or returns a documented error code — never `E_INTERNAL`.

### R8 (P1) — Expected-failure tests (needed for G2 and G14) — DONE (v0.73)

**Why.** An Axon test can only assert a `Bool`, so "this call must raise `E_OVERFLOW`" cannot be
written. All 22 unit tests in `examples/semantics.axs` therefore only test in-range values, and all
22 also pass on v0.63, which had no overflow checks at all. The P0-2 proof "show the overflow tests
fail on the previous commit" was not met; overflow is covered only indirectly by difftest.

**How.**
- Syntax: surface `test name fails E_OVERFLOW: expr` (and the block form); core
  `(test name (fails E_OVERFLOW expr))`. Allowed codes: `E_OVERFLOW`, `E_REQUIRES`, `E_ENSURES`,
  `E_INVARIANT`, `E_DECREASES`, and `fail` (an `AxFail` from a function with `(effects fail)`).
- Interpreter: the test passes iff evaluating `expr` raises exactly that error code; otherwise report
  the actual outcome (a value, or a different code).
- Checker: `expr` is type-checked normally and may have any type.
- Rust: `#[test] #[should_panic(expected = "…")]`, with the expected text from **one** table that maps
  each code to its panic message (e.g. `E_OVERFLOW` → `"with overflow"`, `E_REQUIRES` →
  `"precondition of"`). Make sure contracts are active in test builds for `E_ENSURES`/`E_INVARIANT`.
  For `fail`, call the function and assert `is_err()`.
- Tests stay outside function hashes.

**Proof of done.**
- `examples/semantics.axs` gets an expected-failure test for every overflow case (≥ 12: `+ - *`,
  unary minus, `abs`, `shl`, `quot`/`div`/`rem`/`mod` of −2^63 by −1, `sum`, a `fold`); all pass in
  `axon.py test` and `cargo test`.
- **Negative control:** temporarily remove the `E_OVERFLOW` check for `+` in the interpreter; the
  `+` expected-failure test must fail (paste both runs).
- A test with a wrong expected code fails with a clear message (add one case to a must-not suite).

### R9 (P1) — Restore the work order and fix documentation drift — DONE (v0.74)

- **This file:** v0.63–v0.66 rewrote P0-1, P0-2 and P1-3 as "what was done" reports. The rewrite
  removed the modular-calls requirement and added two false statements ("a missing package yields
  unknown, never a crash"; "the hand-written provers may never be the only reason for proved").
  The reviewer restored and corrected those sections. From now on follow **G11**.
- **DESIGN.md §16** still says `Int` is mathematical integers and that Float proofs "assume non-NaN
  inputs"; since v0.64 Int operations carry i64 overflow obligations and non-NaN inputs are
  obligations. Update it, together with the z3 requirement (R3) and the behaviour without z3 (R4).
- **CHANGELOG v0.64** does not list 8 changed hashes in `examples/binsearch_recursive.ax`
  (`is-sorted-from` gained `requires (<= i (len xs))`; its 7 transitive callers changed too). Add a
  correction note (G5).

**Proof of done.** The corrected texts; a CHANGELOG correction entry.

### R10 (P2) — `prove` output that tells an LLM what to do next (extension) — DONE (v0.75)

**Why.** For `unknown` and `refuted`, `prove` reports a short reason string. An LLM needs to know
*which* obligation or `ensures` failed, *where*, and what usually fixes it.

**How.** For every non-proved result, add to the JSON: the failing obligation's description
(`what` from R1), its source location (surface line), the construct (e.g. `fdiv`, `loop invariant`,
`recursive call argument`), the counterexample if any, and a fix hint from a small table (division
→ "add `requires d != 0`"; `get` → "add `requires i < xs.len()`"; loop without invariant → "add an
`invariant`"; call to an unproved function → "prove `g` first").

**Proof of done.** For every case in `prove_soundness.axs`, the JSON names the failing obligation
and its line (a snapshot test committed with the gate); fix hints exist for every obligation kind.

### R11 (P2) — Reproducibility of the gate — DONE (v0.75)

**Why.** The gate needs a specific environment (a recent z3, `cargo`), takes 9–16 minutes, and the
committed baseline does not record the environment it came from.

**How.** `tools/check_all.py` records `python`, `z3`, `rustc`/`cargo` versions and the commit in its
JSON output and in `check_all.baseline.json`; it prints a clear message (not a crash) when an
optional tool is missing and skips only the steps that need it; document `--quick` (< 2 minutes)
for every commit and the full run for every version.

**Proof of done.** Gate output with the environment block; a run with `cargo` hidden from `PATH`
skips the Rust steps with a message and still checks everything else.

---

## Task 0 (P0, prerequisite) — a single regression gate script — Status: DONE (v0.59); R3/R11 extend it

**Why.** Every review so far re-created the same ad-hoc checks by hand. Without one gate, G3 is not
enforceable.

**What.** Add `tools/check_all.sh` (or `.py`) that runs, and summarizes as JSON:

1. `python3 axon.py test` on every `examples/*.ax` / `examples/*.axs`; save the full normalized JSON
   (drop timing fields). Files named `*buggy*` and `prove_soundness.axs` are *expected* to fail.
2. `python3 axon.py prove` on every example (summary per file).
3. `python3 axon.py hash` on every example.
4. `python3 tools/adversarial.py` (must report no violations).
5. `python3 tools/pyoracle.py` (must report 0 mismatches).
6. `python3 tools/difftest.py FILE N` for every example that transpiles (keep the list in the script),
   plus `cargo test` of each transpiled crate.
7. A `--baseline REV` option that runs steps 1–3 on a `git worktree` of `REV` and prints the diff.

**Proof of done.**
- The script runs green on the current `main` and its output is committed as `tools/check_all.baseline.json`.
- Negative control: break something on purpose (e.g. make `ax_fmin` use `f64::min`, or remove a
  `requires` from `examples/stdlib.axs`) and show the script fails and points at the cause.
- Running time is reported (make a `--quick` mode if the full run exceeds ~15 minutes).

---

## P0-1 — Proofs that can be trusted (SMT backend) — Status: DONE (v0.70): the backend, the fuzzer, and all five review findings R1–R5

**Why.** Contracts are Axon's main value for LLMs, and `prove` is how a contract becomes a guarantee.
The hand-written symbolic provers in `axon.py` (`symbolic_prove`, `inductive_prove`, `ordered_prove`,
Fourier–Motzkin in `_fm_unsat`, length abstraction in `_aff`/`_aff_len`) had already produced false
"proved" results five different ways (see CHANGELOG v0.51). A "proved" that is sometimes wrong is
worse than no prover.

**What was done (see `axon_smt.py`, DESIGN.md §16):**

1. **SMT backend** using the optional `z3-solver` package (required: a missing package yields
   `unknown`, never a crash — *reviewer: false since v0.64, see R3*). Each function becomes
   verification conditions: for every path, `requires ∧ path ∧ ¬ensures` must be UNSAT, and every
   partial-operation obligation must be implied (`proved` = total + contract).
   - `Int` mathematical integers; `U64` 64-bit bit-vectors (wrapping); `Float` IEEE-754 doubles
     (proofs assume non-NaN inputs — NaN breaks `==`-based contracts by construction; the -0.0/+0.0
     equality matches Python semantics); `Str` Z3 strings (code points); `List<Int>` Z3 sequences.
   - **Partial operations create obligations**: `get`/`xs[i]`, `slice`, `pop`, `quot`/`rem`
     (truncating) and `div`/`mod` (floor) with the exact Axon semantics, `fdiv` (`/`), `to_float`
     (exact overflow bound `|n| < 2^1024`), `to_int` (U64 → ≤ 2^63-1).
   - **Recursion:** self-calls may assume the function's contract only under a proved structural
     decrease — `len(xs) == 0` base with `slice(xs, 1, len(xs))` steps, or `n == 0` with `n - 1`
     (plus `n >= 1` termination proof); otherwise `unknown`. One self-call per step path.
   - **Loops:** `invariant`/`decreases` clauses — initiation, preservation, termination, exit; all
     checks are universal over an arbitrary iteration state. Loops without invariants can be
     refuted but not proved.
2. **Every `refuted` result carries a concrete counterexample that is replayed in the interpreter
   and must actually fail** (`E_ENSURES`/`E_REQUIRES`/`E_INVARIANT`/…). The solver model is
   replayed, blocked and re-solved (with a minimizing last resort) until a replayable
   counterexample is found; otherwise the result is honestly downgraded to `unknown`.
3. Per-obligation timeout (5 s) → `unknown`.
4. The bounded exhaustive prover (`domain`) is unchanged. The hand-written symbolic provers are
   kept only behind the SMT check: **they may never be the only reason for "proved"** (G6) —
   *reviewer: violated when z3 is missing, see R4*.
5. Design note: DESIGN.md §16 (trusted core, size, out of scope).
6. **Restored requirement (dropped in the v0.63 rewrite of this file): calls are modular.** At a call
   site, prove the callee's `requires`, then assume its `ensures` — see R5 for the exact rules.
7. **Reviewer's correction:** since v0.64 `Int` is *not* mathematical integers in the SMT backend —
   every Int operation carries an i64 overflow obligation, and non-NaN Float inputs are obligations,
   not assumptions. The bullet list above describes v0.63.

**Proof of done (all in the task-0 gate, `tools/check_all.py`):**

- **Must-not-prove suite** (`examples/prove_soundness.axs`, 42 wrong contracts — one per feature:
  every partial operation, recursion without termination, recursion with a wrong step, a wrong
  loop invariant, wrong loop postconditions, strings, lists, U64 wraparound, Float, generics,
  Option/sum-type `match`): `axon.py prove` reports **0 proved** (39 refuted, 3 honest `unknown`:
  the ADT `match`, a call to another function, and the non-terminating recursion), and `axon.py
  test` finds a counterexample for **every one** of the 42.
- **Contract-mutation audit** (`tools/prove_mutants.py`): **1,721 mutants, 388 refutable, 0 violations**.
- **Completeness suite** (`examples/prove_complete.axs`, 30 true contracts: the 11 from
  `examples/symbolic.axs`, plus strings, lists, U64, recursion with termination, loops, Float):
  **29 proved**, 1 unbounded (Option/sum-type `match`), every previously proved function still proved.
- **Counterexample replay** (`tools/replay_refutations.py`): **39/39 = 100%** of the refuted
  counterexamples fail when replayed in the interpreter.
- `tools/adversarial.py` stays green and now cross-checks the SMT proofs too (45 proofs, 0 violations).
- **Reviewer (v0.66):** these proofs hold, but the suites miss whole constructs — six wrong
  contracts outside them are "proved" (R1). P0-1 is done only when R1–R5 are.
- Total `prove` time over all examples: before (hand-written only) vs after (SMT) — see CHANGELOG v0.63.

---

## P0-2 — One semantics: the interpreter and compiled Rust must mean the same thing — Status: DONE (v0.73): v0.64 semantics; the R8 expected-failure tests close the proof gap

**Why.** Tests, contracts and property tests run in the interpreter; production code runs as Rust.
Every divergence means verified code can behave differently in production. Divergences found so
far: `show` of a concatenated string (v0.56), Float division by zero (v0.53), Float `min`/`max` with
NaN (v0.53), left shifts losing bits (v0.41) — all fixed. The **fundamental one is now closed too:**
`Int` is 64-bit signed in both backends, and overflow is `E_OVERFLOW` with the exact message compiled
Rust panics with.

**What was done.**

1. **One Int semantics: `Int` is i64 everywhere.** The interpreter checks every Int result and
   raises the new `E_OVERFLOW` with Rust's panic text: `+ - *` (each reduction step, like Rust's
   left fold), unary `-` and `abs` (`attempt to negate with overflow`), `shl` that loses bits
   (`attempt to shift left with overflow`), `quot`/`div` of −2^63 by −1 (`attempt to divide with
   overflow`), `rem`/`mod` of −2^63 by −1 (`attempt to calculate the remainder with overflow` —
   the outcome comparison found that Rust's `%` panics there while the old interpreter returned 0),
   and `sum`. Integer literals outside i64 are a load-time error in both backends (shared loaders),
   and the Rust emitter renders `i64::MIN` as `i64::MIN` (a `-9223372036854775808i64` literal is
   invalid Rust). `div`/`mod` are floor (Python) and `quot`/`rem`/surface `/`/`%` truncate, with no
   overflowing intermediate (Rust's old `ax_mod` = `a - b*ax_div(a,b)` overflowed for
   `a = i64::MIN, b = 3`; rewritten as a remainder adjustment). The SMT backend models all of this
   exactly (the MIN/−1 inputs are obligations).
2. **Builtin precondition failures coincide message-for-message:** `ax_oob`/`ax_slice`/`ax_range`
   dropped their extra `(index …, len …)` detail; string indexing (`s[i]`) and string `slice` now
   panic with the same `get`/`slice` text as the interpreter (the emitter had used
   `str-char`/`str-sub`).
3. **`tools/difftest.py` compares outcomes**, not only values: an interpreter error raised in a
   function *body* must equal the Rust panic text exactly (errors from contract evaluation are
   interpreter-only and skipped, since compiled code checks contracts in debug builds only). The
   `i64_overflow` special category is gone.
4. **Boundary values in the generators** (`gen` in `axon.py`): Int ±(2^63−1), −2^63, 0, −1; Float
   NaN, ±inf, −0.0, subnormals, ±1e308; U64 0, 2^63, 2^64−1; strings with `\r`, `\x1d`, `\u2028`.
   Every example whose function was partial on the boundary (overflow, `range` of a huge n,
   Newton diverging on `inf`) got an honest `requires` or `(domain ...)`; nothing was hidden.
5. **Semantics table in `SPEC.md` §4.5** — every builtin × {interpreter, Rust} → result or error.
   Also: `_domain_bounds` now *counts* a domain before materializing it (a `±10^9` domain used to
   allocate ~56 GB — the OOM that motivated this fix), and NaN/±inf float literals render as
   `f64::NAN`/`f64::INFINITY` in generated Rust.

**Proof of done.**

- **`examples/semantics.axs`**: one function per divergence class — the four historical ones plus an
  overflow case for every Int operation — with 22 unit tests (*reviewer: they only test in-range
  values and also pass on v0.63; the required "fail on the previous commit" proof needs R8*). Passes under **both** `axon.py test`
  (22/22, 18/18 property-tested) and `cargo test` of the transpiled crate (22/22). The overflow
  functions use `(domain ...)` rather than `requires`, so the property tester stays green while
  difftest's generator feeds ±2^63 straight into them.
- **`tools/difftest.py` on every transpilable example, 50 cases per function**: 0 mismatches,
  including error outcomes (e.g. semantics.axs alone compares 204 error outcomes). The run found and
  fixed three real divergences: `rem`/`mod` of −2^63 by −1, and the `get`/`slice` message text on
  strings.
- **All examples' `axon.py test` output**: unchanged except for the documented fallout — functions
  that are partial on the i64 boundary now declare it (requires/domain); see the v0.64 CHANGELOG
  list.

---

## P1-3 — Modules and imports — Status: DONE (v0.71): functions (v0.65) and imported types/constructors (R6)

**Why.** Every file is a single module and there is no import (`DESIGN.md`: "The prototype implements
it for single modules"). Real software cannot be rewritten in Axon, only isolated components.

**What.**
- `import mod` (surface) / `(import mod)` (core), resolved relative to the importing file;
  qualified names (`mod.f`) or explicit import lists — choose one and document it.
- Types and constructors are importable; optional visibility (`pub`) is welcome. — *Reviewer:
  not working in v0.65/v0.66, see R6.*
- Content hashing: a function's hash depends only on its content and its callees' hashes, **not on
  the module it lives in** — moving a function to another module must not change its hash.
- Errors: import cycle (`E_IMPORT_CYCLE`), missing module, name clash, private access.
- All commands work on a module graph: `check`, `test`, `prove`, `mutate`, `verify` (incremental by
  hash), `context`, `impact`, `hash`, `render`, `rust` (one crate, one Rust `mod` per Axon module).

**Proof of done.**
- Split `examples/stdlib.axs` into ≥ 3 modules (lists, strings, numbers) plus one module that imports
  them. All 24 unit tests pass; **every moved function keeps its hash** (show the empty hash diff).
- Negative suite `examples/modules_bad/` (one directory per case: cycle, missing module, name clash,
  private access) with a script that checks each produces the expected error code.
- `axon.py impact` on a function in module A lists its dependents in module B.
- The multi-module crate compiles, `cargo test` passes, `tools/difftest.py` reports 0 mismatches.

---

## P1-4 — Type system: generic sum types, function values, explicit constraints — Status: DONE (part 1 v0.72, part 2 v0.79, part 3 v0.80)

**Why.** Without these an LLM writes the same code several times — the exact friction recorded in
`INTROSPECTION.md`. Today sum types cannot take type parameters (only the built-in `Option`),
lambdas exist only as the last argument of `map filter fold any all count position` (the `HOF` table
in `axon.py`), there are no function values, and the "Comparable" constraint is inferred implicitly
and hard-coded to `Int`/`Float`/`U64`/`Str`. (Generic *functions* exist and were made sound in v0.58:
renaming apart, rigid type parameters, fixpoint inference of Comparable — do not regress these.)

**What.**
- Generic sum types: `type Tree<T> = Leaf | Node(left: Tree<T>, value: T, right: Tree<T>)`,
  `type Result<T, E> = Ok(value: T) | Err(error: E)`. Constructor type arguments are inferred;
  `match` exhaustiveness still enforced; type parameters hashed by position (as v0.58 does for
  functions); Rust: generic `enum`s. — **DONE (v0.66)**.
- **Remaining (v0.67+):** function types and values: `Fn(Int, Int) -> Int`, lambdas as values,
  named functions as values, closures capturing immutable values. Effects must be part of a
  function type (or effectful lambdas are rejected at first) so purity checking stays sound.
  Rust: `Rc<dyn Fn>` or monomorphization.
- **Remaining (v0.68+):** explicit constraints: `fn sort<T: Ord>(xs: List<T>)` (names are your
  choice: `Ord`, `Eq`, `Show`), mapped to Rust trait bounds. Keep the implicit inference only as
  a migration aid with a warning.

**Proof of done.**
- Rewrite `examples/stdlib.axs` using `Tree<T>`, `Result<T, E>` and function values; report how many
  duplicated functions/lines were removed. Its unit tests and property tests pass.
- **Must-not-check suite** (one small file per case, the expected error code in a header comment,
  and a script that verifies the codes): ≥ 30 ill-typed programs — wrong type argument, missing
  `match` arm on a generic sum type, lambda arity/type mismatch, effectful lambda passed where a pure
  function is required, constraint violation, a rigid type parameter used as a concrete type, occurs
  check, wrong number of type arguments.
- **Must-check suite:** ≥ 30 well-typed programs that are accepted.
- Renaming a type parameter of a generic sum type does not change any hash (test like v0.58's).
- All generic examples transpile, compile, pass `cargo test`, and `tools/difftest.py` reports 0
  mismatches.

---

## P2-5 — Performance and limits — Status: DONE (v0.81: self tail calls in both backends, `_flat`, `bench/perf.py`; v0.86: interpreter push/set/concat in place; v0.87: String mode in compiled Rust; v0.88: non-tail recursion up to 100,000 calls)

**Why.**
- The interpreter is slow: `tools/difftest.py examples/toolkit.axs 20` did not finish in 10 minutes
  (exponential `fib` on random inputs).
- Interpreter recursion is capped at depth 3000 (`Interp.MAX_DEPTH`). That forces loops even for
  simple tail-recursive functions.
- The interpreter's `set` copies the whole list, so heaps and hash maps are O(n²) in the interpreter.
- In compiled Rust, `ax_concat` copies on every string concatenation, so building a string in a loop
  is quadratic.
- Every LIB builtin call runs `_flat`, which copies nested lists even when they contain no ropes.

**What.**
- Self tail calls run in constant stack (trampoline or loop conversion), and non-tail recursion gets
  a much higher limit (e.g. an explicit evaluation stack).
- Interpreter lists get O(log n) or amortized O(1) `get`/`set`/`push`, for example a persistent vector
  or in-place updates when the list is provably unshared. Behaviour must not change.
- Rust: append in place when the string is uniquely owned (like `ax_push` already does with
  `Rc::make_mut`), so `s = s + x` in a loop is amortized O(n).
- `_flat` must not copy lists that contain no ropes.

**Proof of done.**
- A committed benchmark script `bench/perf.py` that measures each pattern at sizes n and 4n:
  - loop append in the interpreter;
  - loop append in compiled Rust;
  - `set` in a loop;
  - a tail recursion of depth 10^6;
  - building a list recursively.
  Linear patterns must show a time ratio ≤ 5 for 4× input. Paste the numbers and the command into
  the CHANGELOG.
- Behaviour is unchanged (G8): the full `axon.py test` JSON is identical and difftest reports 0
  mismatches.
- `tools/difftest.py examples/toolkit.axs 50` completes, and its time is reported.

---

## P2-6 — FFI that works in both backends — Status: DONE (v0.82)

**Why.** An `extern` can only run in compiled Rust (the interpreter raises `E_FFI`), so code that
uses one cannot be tested, property-tested or proved. Rewriting everything at once is unrealistic;
gradual migration needs calls into existing C/Rust libraries.

**What.** An extern names a C symbol and its library. The interpreter calls it via `ctypes`, or via a
registered Python reference implementation. Contracts on an extern are checked at the boundary. The
`ffi` effect stays explicit and is never inferred away.

**Proof of done.**
- An example calls zlib's `crc32` through an extern in both backends. Its results match the Axon
  implementation in `examples/checksum.axs` (difftest and property test: 0 mismatches).
- Negative tests: a wrong signature and a missing library each give a clear load-time error.

---

## P3-7 — Fluency for LLMs — Status: DONE (v0.83: no `__N` in output with the gate step `no_generated_names`, targeted `W_NAMED_REQUIRED` 109 → 1, `AXON_FOR_LLMS.md`, surface the only authoring syntax; v0.84: the benchmark from the cheat sheet alone, 1078/1078 hidden cases, BENCHMARK.md round 2d; v0.90: no `__N` in generated Rust either)

**Why.**
- An LLM knows Python and Rust from billions of examples, but Axon only from `SPEC.md`, read again
  every session. Anything that adds noise or ambiguity costs tokens and causes mistakes.
- There are two syntaxes (core S-expressions and surface).
- Generated suffixes leak into user-facing output. `render` shows names like `best__1`, and Rust
  shows names like `codes__0` (from `core_name()` in `axon_surface.py`, used when a user name collides
  with a builtin).
- `W_NAMED_REQUIRED` fires on most recursive helpers with two same-typed parameters (e.g. every
  `probe_*` function in `examples/stbds.axs`), so it is mostly noise.

**What.**
- Surface syntax is the only documented authoring syntax. Core stays a parseable intermediate form
  for tools.
- No `__N` suffix appears in any user-facing output. A collision with a builtin name is either an
  error with a clear fix, or handled by real namespacing.
- `AXON_FOR_LLMS.md`: a cheat sheet of at most 3000 tokens covering the complete surface syntax,
  builtins, contract and test idioms, the edit → `check` → `test` → `prove` loop, and the error codes
  with their fixes.
- `W_NAMED_REQUIRED` only warns when a swap is plausible. For example, warn when an argument is a
  variable named after a *different* parameter of the same type, not on every positional call.

**Proof of done.**
- Over the JSON output of `check`/`test`/`prove`/`render` for all examples, a regex for `__\d+\b`
  finds no matches.
- Warning counts across all examples are reported before and after, with a justification for each
  warning that remains.
- An LLM benchmark using the existing `benchmark/` harness (`harness.py`, `tasks.py`, `tasks2.py`,
  which score Axon and Rust solutions as compiled Rust): a fresh model given only
  `AXON_FOR_LLMS.md` solves the task set. Report its pass rate against the Rust baseline on the same
  harness, before and after.

---

## Already done (do not redo; do not regress)

- v0.51 prover soundness fixes; v0.52 `tools/adversarial.py` and `examples/prove_soundness.axs`.
- v0.57:
  - Rope fixes: builtin boundary, iterative flattening, lazy diagnostics (O(n) appends).
  - Float semantics: `ax_fdiv`, `ax_fmin`/`ax_fmax`, the float literal grammar, the `to_float` range.
  - Restored hashes for `-x` and `/`.
  - Generic functions transpile to Rust.
  - `tools/difftest.py`: per-call `catch_unwind` and line splitting.
  - `tools/pyoracle.py`.
- v0.58:
  - The `U64` type, with `checksum`/`stbds`/`stbds_hash` rewritten and transpiling.
  - Sound generic functions: renaming apart, rigid type parameters, fixpoint Comparable, positional
    type-parameter hashing.
  - Checked Int left shifts in Rust.
  - Rust/Python operator precedence.
- v0.59 (Task 0): the regression gate `tools/check_all.py` with `--baseline` and `--quick`.
- v0.60–v0.62: must-not-prove suite (42), completeness suite (30), contract-mutation audit
  (`tools/prove_mutants.py`), counterexample replay (`tools/replay_refutations.py`).
- v0.63 (P0-1, partial — see R1–R5): the SMT backend (`axon_smt.py`) — `prove` over unbounded
  inputs via z3 (Int/Bool/Str/List/U64/Float, obligations, structural induction, loops with
  invariant/decreases), replay-certified counterexamples, the hand-written provers demoted to
  cross-check.
- v0.64 (P0-2): one semantics — `Int` is i64 in both backends with `E_OVERFLOW` matching Rust's panic
  texts; `tools/difftest.py` compares outcomes (values and errors) with boundary generators;
  `examples/semantics.axs`; the SPEC.md §4.5 semantics table.
- v0.65 (P1-3, partial — see R6): `import`, qualified names, `pub` functions, module graphs in every
  command, one Rust `mod` per module; module-independent function hashes; `examples/stdlib/` split.
- v0.66 (P1-4 part 1 — see R7): generic sum types and records (`Tree<T>`, `Result<T, E>`,
  `Box<T>`) in the checker, interpreter, hasher and Rust backend; `examples/generic_types.axs`,
  `examples/generic_bad/`.

## Tool reference

```
python3 axon.py check|test|verify|prove|mutate|context|impact|run|hash|render|rust FILE ...
python3 tools/difftest.py FILE [CASES_PER_FN]   # interpreter vs compiled Rust
python3 tools/adversarial.py [FILE...]          # every symbolic "proved" cross-checked by property tests
python3 tools/pyoracle.py [--cases N] [ORACLE]  # examples vs Python stdlib (math_stats, huffman, regex, checksum)
python3 tools/equivtest.py ...                  # rewrite vs legacy reference
python3 tools/check_all.py [--quick] [--baseline REV] [--json]   # the regression gate (Task 0)
python3 tools/prove_mutants.py                  # contract-mutation audit of every "proved"
python3 tools/replay_refutations.py             # every "refuted" counterexample must fail on replay
python3 tools/check_modules_bad.py              # negative module suite
python3 tools/check_generic_bad.py              # negative generic-type suite + rename/hash check
```

---

## Status summary — what is implemented and what is not (updated after v0.78)

**Implemented** (each version ran the regression gate before its tag):

| What | Version | Key proof |
|---|---|---|
| Task 0 — the regression gate | v0.59 | `tools/check_all.py` with `--baseline`/`--quick`/`--json` |
| P0-1 — SMT backend | v0.63 | `prove` over unbounded inputs via z3, replay-certified counterexamples |
| R1 — six false proofs | v0.67 | obligation accounting with `unknown` on gap/no-term; reopened by R5 (R.1 F1), fixed v0.76 |
| R2 — prover fuzzer | v0.68 | `tools/prove_fuzz.py`: v0.68 ran 20,000 generated (8,193 checked) functions, but could not produce the F1 shape (R.1 F9); v0.76 templates find F1 in v0.75 (28 violations / 400) |
| R3/R4 — no crashes, no lone hand-provers | v0.69 | z3-version checks, `PROVE_SKIP`/`Z3_DISABLED`, hand-written provers are cross-check only; z3 ≥ 4.9.0 because older z3 deadlocks (R.1 F4); replay gate restored v0.76 (R.1 F2) |
| R5 — modular SMT calls | v0.70 | `prove_modular.axs` 18/18 proved; unsound until v0.76 (R.1 F1: guarded call assumptions), callees without `ensures` provable since v0.76 (R.1 F13) |
| R6 — imported types, ctor clash | v0.71 | `modules_types/` (both `a.Circle` and `b.Circle`); content-hashed ctors; `modules_bad` 8/8 |
| P0-2 — one semantics | v0.64 | i64 `Int` in both backends, `difftest` vs Rust |
| R8 — expected-failure tests | v0.73 | 12 `fails E_*` tests, 34/34 in the interpreter and `cargo test` |
| P1-3 — modules: functions | v0.65 | imports, qualified names, module graphs in every command |
| P1-4 part 1 — generic sum types | v0.66 | `Tree<T>`, `Result<T, E>`, `Box<T>` in checker/interpreter/hasher/Rust |
| P2-5 — performance and limits | v0.81–v0.88 | self tail calls; in-place push/set/concat (`list_push` 12.14 → 4.08); Rust String mode (`str_append` 23.13 → 3.81); depth 3,000 → 100,000 (`deep_recursion.axs`, both backends) |
| P3-7 — fluency for LLMs | v0.83–v0.84 | 0 `__N` in output (was 632; gate `no_generated_names`), warnings 116 → 8, `AXON_FOR_LLMS.md` 2,754 tokens; a fresh model with only the cheat sheet: 1078/1078 hidden cases, 3,842 impl. tokens, 11 runs (Rust 3,332 / 8) |
| P2-6 — FFI in both backends | v0.82 | C externs via ctypes / `#[link]`; zlib `crc32` vs `checksum.crc32`: property test 300 + 300 cases, difftest 200 cases, 0 mismatches; `ffi_bad/` 7 cases |
| P1-4 part 3 — explicit constraints | v0.80 | `T: Ord / Eq / Show`, `W_IMPLICIT_CONSTRAINT`, Rust bounds; `constraints.axs` 12/12 both backends, `constraint_bad/` 9 cases |
| P1-4 part 2 — function types and values | v0.79 | `Fn(A) -> B`, lambdas/closures/named functions as values in both backends; `fn_values.axs` (21/21 both backends), `fn_bad/` 22 must-not cases |
| R7 — `?` is one unknown type | v0.72 | dual-location `E_TYPE`; 5 accept-cases check + transpile + `cargo test` |
| R9 — work order, doc drift | v0.74 | CHANGELOG v0.64 G5 correction; DESIGN.md §16 current |
| R10 — `prove` output for an LLM | v0.75 | obligation/line/error/fix-hint, pinned by `tools/r10_snapshot.json` (per z3 version since v0.76, R.1 F5) |
| R11 — reproducible gate | v0.75 | environment block; without cargo the Rust steps are skipped, never failed; v0.76 adds `no_internal`, `modules_types/`, path keys (R.1 F6) |

Supporting harnesses, all committed: must-not-prove suite (42 → 47 cases), completeness suite (30),
contract-mutation audit (`prove_mutants.py`), counterexample replay, `adversarial.py`, `pyoracle.py`,
`difftest.py`, `check_modules_bad.py`, `check_generic_bad.py`, `equivtest.py`.

**Review tasks:** R12–R17 (section R.1) and the findings F15–F19 made while implementing them
(section R.2) are done in v0.78; F20–F21 (found by the P3-7 benchmark) in v0.84; F22–F24 (found by CI) in v0.85. CI (`.github/workflows/ci.yml`) runs the quick gate on z3 4.9.0,
4.13.4, 5.4.1 and without z3, the full gate, and a nightly fuzzer.

**Not implemented yet:** nothing from this work order. Every task (R1–R17, P0-1 to P3-7) and every
finding (F1–F27) is done; the status lines above give the version and the evidence. Remaining known
limits, documented where they apply:
- `cons` copies the list (an array), so building a list by `cons` in recursion is quadratic in both
  backends; building by `push` is linear (CHANGELOG v0.88).
- A property-test counterexample that ran out of time deep in recursion is not minimized, and
  shrinking stops after 10 s (SPEC §6.1).
- Compiled code recurses on the native stack: `cargo test` threads get 1 GiB, other threads need
  enough stack for deep recursion (RUST_BACKEND.md).