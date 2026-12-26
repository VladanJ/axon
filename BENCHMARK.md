# Benchmark: Rust vs Rust + tools vs Axon, as written by an LLM

This is the experiment recommended in the "is Axon worth it?" discussion: the same model solves the same tasks in
three setups, graded by **hidden** tests written independently from a reference implementation.

## Method

| Contender | Language | Verification available |
|---|---|---|
| `rust` | Rust (std only) | `cargo test` |
| `rust-tools` | Rust (std only) | `cargo test` + **proptest** + **clippy** (incl. `wildcard_enum_match_arm`) + **cargo-mutants** |
| `axon` | Axon v0.4 | contracts, `test` (unit + property tests), `mutate`, `context` |

- **Contestants:** three independent agents running the **same default model**, launched in parallel with identical
  instructions apart from the language/tool section. Verus and Kani were not available on the machine, so the
  "Rust + tools" setup has no formal verifier.
- **No Axon training:** the Axon contestant had never seen Axon. It learned the language from `SPEC.md` and four
  example files in its workspace. This is the strong few-shot condition, not the "trained on synthetic Axon data"
  condition, so its cost includes learning a new language.
- **Tasks:** `benchmark/tasks.py` (round 1) and `benchmark/tasks2.py` (round 2). Each task has a natural-language
  specification, a signature per language and 4 public examples. Contestants saw only a rendered `task.md`.
- **Hidden tests:** generated from independent Python reference implementations by edge-case-heavy generators
  with a fixed seed; stored outside all workspaces during the run. Generators were checked so that no single
  answer dominates (a degenerate generator was found and fixed before the run; see below).
- **Same grading for both languages:** solutions are compiled to Rust (Axon via `axon_rust`) in a harness with
  `debug-assertions` and `overflow-checks` on, so Rust `debug_assert!`s and Axon contracts are both active. Each
  case runs under `catch_unwind`, and hangs and crashes are isolated per case. A contract violation on a hidden
  input counts as a failure.
- **Measured, not self-reported:** every compile/test run goes through a `./check` wrapper that logs it
  (`attempts.jsonl`). Each contestant also reported its confidence per task (`status.json`).
- **Reproduce:** `setup_workspaces.py ROOT` → run contestants → `harness.py hidden H.json` →
  `harness.py score ROOT H.json S.json` → `analyze.py ROOT S.json H.json`.

## Round 1: 12 classic logic tasks (1,698 hidden cases)

Tasks: `balanced`, `rpn_eval`, `merge_intervals`, `int_to_roman`, `lis_length`, `edit_distance`, `rle_encode`,
`next_permutation`, `spiral_order`, `parse_int_strict`, `topo_order`, `ledger`.

| Contender | Tasks fully correct | Hidden cases | Wall time | Tool runs (failed) | Impl. tokens | Test tokens | Overconfident |
|---|---|---|---|---|---|---|---|
| rust | 12/12 | 1698/1698 | **70 s** | **12 (0)** | 2,363 | 2,059 | none |
| rust-tools | 12/12 | 1698/1698 | 447 s | 40 (4: mutants timeouts) | **2,266** | 5,885 | none |
| axon | 12/12 | 1698/1698 | 888 s | 47 (4) | 5,228 | 2,651 | none |

Raw data: [results/round1/](./benchmark/results/round1).

### What round 1 shows

1. **Ceiling effect: correctness could not discriminate.** Every contender solved every task, and plain Rust got
   all 12 right on its first `cargo test`. These well-specified classics are within the model's
   reliable competence. Verification can't reduce bugs that aren't made. This is a real finding: **for
   well-known, well-specified algorithmic tasks, extra verification is pure overhead.**
2. **Cost: Axon was the most expensive.** About 12× the wall time of plain Rust and 2.2× the implementation tokens.
   This includes learning a language it had never seen. Rust + tools cost about 6× the wall time, mostly
   running cargo-mutants.
3. **Confidence was calibrated everywhere** (0.92–0.99 claimed, all correct). There was no false "done".
4. **The Axon contestant used the language idiomatically** after one read of the spec: loop invariants in 10/12
   solutions, contracts, `forall`, named arguments, 6–24 tests per task, and `mutate` on every task.

### Qualitative feedback from the Axon contestant

Asked afterwards for honest feedback, it reported (summarized):

- **Bugs Axon found for it:**
  - Mutation testing exposed test gaps in `int-to-roman` (no repeated `C`), `ledger` (no amount of 1) and
    `edit-distance` (no deletion in the middle).
  - Property testing found a division by zero in a helper.
  - The strict `str-to-int` made the i64-range rules of `parse_int_strict` "trivially correct".
- **Friction:**
  - A real bug: `test` ran unit tests that called a function which had failed type checking, crashing the
    interpreter with a Python traceback.
  - Named arguments were required even in tests full of literal arguments.
  - Property testing gave no progress output and no per-case time limit, so a slow O(n²) property hung for
    2+ minutes with no explanation.
  - Missing `pop`/`slice`/`last`, multi-binding `let`, `cond`, multiple loop results, and character literals;
    no truncating division.
  - Mutation reports used numeric paths (`body/3/5/4/1`) instead of source snippets.
- **Its top 5 requests:**
  1. static arity checks and no tracebacks;
  2. controllable property testing (domains, time limits, progress);
  3. `let` with several bindings, `cond`, tuples;
  4. list/string builtins and character codes;
  5. actionable tool output (snippets, compact summaries, a named-argument exemption for literals in tests).

These requests drive Axon v0.6 (see CHANGELOG.md).

### Fix made to the benchmark before the run

A validation run with deliberately weak solutions showed that a "solution" which only parsed the whole input as a
number passed 134/159 `rpn_eval` cases: 78% of the generated expressions were invalid, so `[]` was usually right.
Generators were rebalanced (most expressions valid, balanced brackets more common, fewer empty inputs) and the
answer distribution of every task was checked before the real run.

## Round 2: 7 specification-dense tasks (1,078 hidden cases)

Designed to be harder: novel combinations of many interacting rules, where LLMs typically slip on edge cases.
Tasks: `date_add` (proleptic Gregorian, leap rules, range limits), `csv_fields` (quoting, doubled quotes,
validity), `semver_cmp` (full SemVer 2.0.0 validation and precedence), `glob_match` (`?`, `*`, sets with negation,
ranges, literal `]`/`-`, escapes, invalid patterns), `fifo_profit` (FIFO lots, partial consumption, strict command
parsing), `roman_strict` (only canonical numerals), `wrap_text` (greedy wrapping with splitting of long words).
Reference implementations were cross-checked against Python's `csv` module and `fnmatch` (0 mismatches). The Axon
contestant used Axon v0.6, which includes the round-1 feedback.

| Contender | Tasks fully correct | Hidden cases | Tool runs (failed) | Span of tool runs | Impl. tokens | Test tokens | Overconfident |
|---|---|---|---|---|---|---|---|
| rust | 7/7 | 1078/1078 | **8 (1)** | **0.1 min** (78 s total) | 3,332 | 1,322 | none |
| rust-tools | 7/7 | 1078/1078 | 18 (2) | 0.5 min | 3,411 | 4,365 | n/a* |
| axon | 7/7 | 1078/1078 | 21 (5) | 2.6 min | 6,301 | 1,775 | none |

\* The rust-tools contestant was interrupted by a session restart after it had implemented, tested and
clippy-checked all 7 solutions, but before it ran cargo-mutants or wrote `status.json`. Its solutions were scored
as they stood.

The only failed run of plain Rust was a wrong expectation in its own test (ASCII order of `a` vs `1`), not a code
bug. Raw data: [results/round2/](./benchmark/results/round2).

### Are the hidden tests strong enough? (`benchmark/test_strength.py`)

Two rounds of 100% raise the obvious question. To check, single-point mutations (`<`↔`<=`, `==`↔`!=`, `+ 1`→`+ 2`,
`&&`↔`||`, ...) were applied to the plain-Rust round-2 solutions and each compiling mutant was scored on the hidden
tests: **34 of 37 were rejected (92%)**. The 3 survivors are in `glob_match` and `roman_strict`, where several
changes are equivalent; for example the canonical re-encoding check in `roman_strict` makes some parser branches
redundant. So the hidden tests do catch realistic bugs; the contestants simply didn't make any.

## Round 2b: the same tasks in the surface syntax (Axon v0.8)

After the conclusion that Axon was the most expensive to write, v0.8 added a familiar surface syntax
(SURFACE.md). A new contestant, which again had never seen Axon and was given only SURFACE.md and two example
files, solved the round-2 tasks in `.axs` files, graded on the same 1,078 hidden cases.

| Contender | Hidden cases | Impl. tokens | Test tokens | Tool runs (failed) | Wall time |
|---|---|---|---|---|---|
| rust (round 2) | 1078/1078 | **3,332** | 1,322 | **8 (1)** | **78 s** |
| axon core (round 2) | 1078/1078 | 6,301 | 1,775 | 21 (5) | n/a |
| **axon surface (v0.8)** | **1078/1078** | 3,628 | 1,412 | 24 (14) | 186 s |

- **Writing cost:** 42% fewer implementation tokens than core Axon, within 9% of Rust.
- **Failed runs:**
  - 7 of the 14 were `mutate` crashing: a renderer bug on inferred loop-variable types, fixed in v0.9.
  - Of the 7 failed `test` runs, 3 were wrong expectations in the contestant's own tests.
  - The other 4 were language rules: core-reserved names like `rem`; no-shadowing applied to sibling scopes
    because the translator copied code into branches; a property-test counterexample on an internal helper.
- Its feedback: "about as hard as Rust, a bit harder than Python; the algorithmic code was almost line-for-line
  what I'd write in Rust". It asked for: no reserved names, sibling-scope reuse, `break`/`continue`/nested
  `return`, precise string docs, quieter property tests, and failing tests that show the actual value.
  All of these are implemented in v0.9.

Raw data: [results/round2-surface/](./benchmark/results/round2-surface).

### Round 2c: after the v0.9 fixes

A fresh contestant (no memory of previous runs) repeated round 2 with Axon v0.9:

| Contender | Hidden cases | Impl. tokens | Tool runs (failed) | Wall time |
|---|---|---|---|---|
| rust | 1078/1078 | **3,332** | **8 (1)** | **78 s** |
| rust-tools | 1078/1078 | 3,411 | 18 (2) | n/a |
| axon surface v0.8 | 1078/1078 | 3,628 | 24 (14) | 186 s |
| **axon surface v0.9** | **1078/1078** | 3,638 | 14 (2) | 164 s |

- Failed runs dropped from 14 to 2. One was a wrong expected value in the contestant's own test (Rust's single
  failure was the same kind). The other was a call mixing named and positional arguments, which is allowed since
  v0.10.
- Axon is now **within 9% of Rust on tokens and needs fewer tool runs than Rust + tools**, as a language the model
  had never seen, learned from a 9 KB guide. Plain Rust is still ahead: about half the tool runs and wall time.
  Part of that is that the Axon contestant used its verification tools (property tests, mutation testing)
  and the plain-Rust contestant had none to use.
- Raw data: [results/round2-surface-v09/](./benchmark/results/round2-surface-v09).

### Round 2d: from the cheat sheet alone (Axon v0.83, ToDo P3-7)

A fresh contestant (a general-purpose subagent with no memory of earlier runs) got only
[AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md): 2,412 tokens, with no SURFACE.md and no example files. It solved the same
7 tasks through the same `./check` wrapper. The workspace variant `axon-llm` in
`benchmark/setup_workspaces.py` copies only `axon.py`, `axon_surface.py`, `axon_smt.py` and the cheat sheet.
Being limited to the cheat sheet was an instruction, not a sandbox.

| Contender | Hidden cases | Impl. tokens | Test tokens | Tool runs (failed) | Span of tool runs |
|---|---|---|---|---|---|
| rust (round 2) | 1078/1078 | **3,332** | 1,322 | **8 (1)** | 78 s |
| axon surface v0.9 (9 KB guide + 2 examples) | 1078/1078 | 3,638 | n/a | 14 (2) | 164 s |
| **axon surface v0.83 (cheat sheet only)** | **1078/1078** | 3,842 | 1,206 | 11 (1) | 140 s |

- **Pass rate is unchanged at 100%**: 7/7 tasks and 1,078/1,078 hidden cases, with less documentation
  than v0.9. Implementation tokens are 15% above Rust (v0.9: 9%). Tool runs fell to 11, which is fewer
  than v0.9 and 3 more than plain Rust. Total time for the agent, reading included, was 173 s.
- The one failed run was `E_MISSING_DECREASES` on a `while !done` loop. The cheat sheet did not list that
  code. Its other gaps were constructing a record, the ordering of `Str <`, `split("")` and what
  `parse_int` accepts. All of them are fixed in v0.84, which brings the sheet to 2,754 tokens.
- Scoring found a backend bug (R.2 F20). Before v0.84, `axon_rust.transpile` on a module from
  `axon.load()`, the Python API this harness uses, emitted no functions. Every Axon solution therefore
  failed to compile in the harness, which had been true since v0.65. The CLI was not affected.
- Raw data: [results/round2-llm-v083/](./benchmark/results/round2-llm-v083), including the contestant's report.

## Round 3 (local): Qwen2.5-Coder-14B on a 16 GB consumer GPU

The conclusions below asked for **weaker or cheaper models** — this round is the first answer.
Setup: `qwen2.5-coder:14b-instruct-q6_K` (~12.6 GB) under Ollama + ROCm on an RX 7800 XT
(gfx1101), ~42 tok/s, temperature 0.2. Runner: [benchmark/local_runner.py](./benchmark/local_runner.py)
— one task per prompt, the same cheat sheet and task specs as round 2d, graded by the same
harness against the same 1,078 hidden cases. This protocol is **weaker** than rounds 1–2 (no
self-driven tool loop): the model gets at most N checker-feedback passes, each containing the
previous attempt's error JSON.

| Variant | Protocol | Compiles | Hidden score (best / worst) |
|---|---|---|---|
| 3a | cheat sheet, 1 feedback pass | 0/7 | — |
| 3b | cheat sheet, 4 feedback passes | 2/7 | 154/160 (`csv_fields`), 33/144 (`wrap_text`) |
| 3c | cheat sheet + 1 worked example (`examples/surface.axs`), 4 passes | 4/7 | 154/160 (`csv_fields`), 35/162 (`date_add`) |

- **Every 3a failure was a Rust-ism in Axon syntax** (`let mut`, tuples, `0..4` ranges, `_`
  catch-alls, `format!`). The surface parser reports one syntax error at a time, so each feedback
  pass fixed one and revealed the next; five shots did not converge.
- **One worked example roughly doubles the compile rate** (2/7 → 4/7) but does not fix logic:
  the compiling solutions are far from correct on the hidden cases, against 1,078/1,078 for the
  frontier model in round 2d on the same sheet.
- **The feedback loop did its job where it could run:** every attempt got real checker JSON (the
  model never had to guess what was wrong) — the bottleneck was the model's own priors, not the
  feedback quality.
- Raw data: [results/round3-local/](./benchmark/results/round3-local),
  [results/round3-local-fb4/](./benchmark/results/round3-local-fb4),
  [results/round3-local-ex/](./benchmark/results/round3-local-ex).

**Takeaway:** a small model's training priors are much stronger than a 3,000-token cheat sheet;
an LLM-first language is currently frontier-model-first. The honest directions are few-shot
prompting with real examples (3c shows the direction) or fine-tuning a small model on Axon — both
are exactly what the open benchmark challenge below invites.

## Round 4 (local, larger + CPU offload): Qwen3-Coder-30B-A3B

Same protocol as 3c (cheat sheet + one worked example, 4 feedback passes), same hardware.
`qwen3-coder:30b` is a 30B-parameter MoE with 3B active (Q4_K_M, ~17 GB): ~15 GB in VRAM, the
rest CPU-resident, and generation ran at **48.8 tok/s — faster than the 14B dense model** (42).

| Task | 14B (round 3c) | 30B-A3B (round 4) |
|---|---|---|
| date_add | 35/162 | compile_error |
| csv_fields | **154/160** | 56/160 |
| semver_cmp | compile_error | compile_error |
| glob_match | compile_error | **134/167** |
| fifo_profit | **117/143** | compile_error |
| roman_strict | compile_error | compile_error |
| wrap_text | 127/144 | **144/144** |

- **First fully-correct task by a local model** (`wrap_text` 144/144), and `glob_match` compiles
  where the 14B never did.
- **Not uniformly better:** the 14B beat the 30B on `csv_fields` (154 vs 56) and `fifo_profit`
  (117 vs compile error). Scale helps some tasks and doesn't help others; variance across one run
  is real (temperature 0.2).
- Both remain far from the frontier model's 7/7 (1,078/1,078) on the same sheet.
- Raw data: [results/round4-local30-ex/](./benchmark/results/round4-local30-ex).

**Takeaway (updated):** a larger local model closes part of the gap — the small-model ceiling is
real but moveable — and the verification loop works identically for both (every attempt again got
real checker JSON). The remaining gap to frontier models is model capacity, not tooling.

## Rounds 5–8: a model sweep under the fixed weak protocol

Rounds 6–8 used the **same weak protocol** (cheat sheet + one worked example, at most 4
checker-feedback passes, no self-driven tool loop) through OpenRouter (`benchmark/local_runner.py`
--provider openrouter), to separate model capacity from protocol. Round 5 is the local 32B dense
(running on the same rig, 3.6 tok/s). All rounds: temperature 0.2, same 1,078 hidden cases.

| Round | Model | Compiles | Hidden scores (best first) |
|---|---|---|---|
| 3c | Qwen2.5-**Coder**-14B (local) | **4/7** | 154/160, 127/144, 117/143, 35/162 |
| 4 | Qwen3-**Coder**-30B-A3B (local) | 3/7 | **144/144**, 134/167, 56/160 |
| 5 | Qwen2.5-**Coder**-32B (local, dense) | 1/7 + crash* | 122/160 (`csv_fields`) |
| 6 | Qwen2.5-72B-Instruct (API) | **0/7** | — |
| 7 | Llama-3.3-70B-Instruct (API) | 3/7 | **144/144**, 140/167, 107/153 |
| 8 | DeepSeek-V3 (API, frontier) | 2/7 | **144/144**, 55/160 |

- **The protocol dominates the model.** DeepSeek-V3 — a frontier model — gets 2/7 under the weak
  protocol, while the same class of model got **7/7 (1,078/1,078)** in round 2d under the agent
  loop (self-driven edit → check → test → prove). The agent loop is the decisive factor, not
  model size.
- **The coder fine-tune beats scale within a family.** Qwen2.5-Coder-14B compiles 4/7; the
  5× larger Qwen2.5-72B-Instruct generalist compiles 0/7.
- **The failure mode is uniform.** Every model, every task, failed the same way: Rust idioms
  leaking into Axon — `match` on Int literals, tuples, `_` catch-alls, `let mut`, `s[0..4]`
  ranges, `format!`. The surface parser reports one syntax error at a time, so five shots rarely
  converge.
- **Action taken:** [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md) now carries a "Rust habits that are
  errors in Axon" section listing exactly those six idioms (added after round 8). Round 9 tests it.
- **Round 9 (the cheat-sheet fix):** re-running the two API models with the fixed sheet —
  DeepSeek-V3's `csv_fields` jumped **55 → 143/160** and `wrap_text` reached 144/144 on attempt 1
  (was 4); Qwen2.5-72B went **0/7 → 1/7** (`wrap_text` 87/144). The fix improves the quality of
  what compiles, but not the compile rate: the bottleneck is now the parser reporting one syntax
  error per run — every additional Rust-ism costs a whole round trip.
- Raw data: [results/round6-or-72b-ex/](./benchmark/results/round6-or-72b-ex),
  [results/round7-or-llama70-ex/](./benchmark/results/round7-or-llama70-ex),
  [results/round8-or-dsv3-ex/](./benchmark/results/round8-or-dsv3-ex),
  [results/round9-or-72b-newsheet/](./benchmark/results/round9-or-72b-newsheet),
  [results/round9-or-dsv3-newsheet/](./benchmark/results/round9-or-dsv3-newsheet),
  [results/round5-local32-ex/](./benchmark/results/round5-local32-ex).

\* Round 5 crashed after 13 attempts (ollama server 500 — 32B dense + 8k context on 32 GB RAM);
the partial data is kept as-is.

## Rounds 10–11: the agent loop restores the protocol (v0.91)

Round 9's residue — one syntax error per run — was fixed in v0.91 (the surface parser now
reports every syntax error in one pass). Then [benchmark/agent_runner.py](./benchmark/agent_runner.py)
gives any model the round-2d loop: each iteration shows the model **its own file** plus the full
check/test output, the model returns the corrected file, until green or 6 iterations.

| Round | Model | Protocol | Compiles | Hidden cases |
|---|---|---|---|---|
| 8 | DeepSeek-V3 | weak (one-shot + appended errors) | 2/7 | 199/1,078 |
| 10 | DeepSeek-V3 | agent loop + multi-error parser | 3/7 | 468/1,078 |
| 11 | **Claude Sonnet 4.5** | agent loop + multi-error parser | **7/7** | **1,047/1,078 (97%)** |

Round 11 per task: date_add 162/162, csv_fields 143/160, semver_cmp 137/149, glob_match
165/167, fifo_profit 143/143, roman_strict 153/153, wrap_text 144/144.

- **The tooling loop is the product.** The same frontier class scores 199 hidden cases under the
  weak protocol and 1,047 under the agent loop. The weak protocol was a diagnostic, not a
  protocol: it measured exactly where the tooling failed (one error per run, no file visibility).
- **Model priors set the floor.** DeepSeek-V3 stays stuck on 4 tasks even in the loop — its final
  files still contain Rust tuple patterns (`match (a, b, c) { (Some(x), ...) => }`) after six
  rounds of seeing the checker's errors. Claude's weaker Rust prior lets the same loop converge
  in 1–3 iterations per task.
- **What the 31 remaining misses are:** edge cases in 4 tasks under the 6-iteration budget; round
  2d's self-driven contestant closed them with an unbounded loop. More iterations would close
  some; the self-driven loop (tool use by the model itself) remains the last protocol gap.
- Raw data: [results/round10-or-dsv3-agent/](./benchmark/results/round10-or-dsv3-agent),
  [results/round11-or-claude-agent/](./benchmark/results/round11-or-claude-agent).

**Takeaway (final):** an LLM-first language is usable by models that follow instructions, and
the two things that made it usable were tooling, not model scale: one-pass error reporting
(v0.91) and an agent loop that shows the model its file and the full tool output
(`agent_runner.py`). The open problems are the models' priors (fine-tuning is the honest fix)
and the last protocol gap (self-driven tool use).

## Conclusions

1. **On well-specified, self-contained tasks, this model makes essentially no bugs in any of the three setups.**
   19 tasks and 2,776 hidden cases gave 100% for every contender, and the tests are strong enough to catch
   realistic bugs (92% mutant kill rate). Plain Rust needed one `cargo test` per task in most cases. On such tasks,
   **verification, whether Axon or Rust tooling, cannot reduce bugs, because there are none to reduce.** It is
   pure cost.
2. **Axon cost the most:** about 2× the implementation tokens of Rust in both rounds in the core S-expression
   syntax, and the most tool runs. With the surface syntax (rounds 2b–2d) the token gap fell to 9–15% and the tool
   runs to 11–14 (Rust: 8).
   Part of this is learning a language never seen before, which the "trained on Axon" scenario would remove. Part
   is inherent: contracts, invariants, measures, and the lack of a standard library. Round 2 was cheaper for Axon
   than round 1 (2.6 min of tool activity and 21 runs, vs 47 runs), which suggests the learning cost shrinks fast.
3. **Self-assessed confidence was calibrated and identical across setups** (0.88–0.98, never wrong). Axon's tools
   didn't make the model more confident, and didn't need to.
4. **What the experiment does *not* show:** the conditions where the Axon thesis would matter were absent. There
   were no large codebases, so no context pressure; no ambiguous or evolving requirements; no refactoring of
   existing code; and no long multi-step changes. Earlier in this project, mutation testing caught a real
   regression only during a **refactor** (CASE_STUDY_BINSEARCH.md, round 3), the kind of situation this benchmark
   doesn't contain.
5. **Honest answer to "is it worth investing time?":** for writing *new, small, well-specified* functions, **no**:
   plain Rust is faster and was just as correct. The remaining case for Axon is about **maintenance at scale**:
   editing code the model didn't just write, under limited context, with specs that must survive refactors. That
   needs a different benchmark (see below) before further investment in the language itself.

### What a decisive next benchmark would need

(Built in v0.97: [maintenance/](./maintenance/README.md). In [120 attempts](./maintenance/results/2026-12-26-hard/README.md) with two cheap models nearly
everything was solved in both languages, Axon used about twice the input tokens, and its extra tools made attempts longer without a visible benefit.)

- **Maintenance tasks:** modify an existing 2–5k-line codebase (add a feature, fix a bug report, refactor), with
  hidden regression tests, so context, existing contracts and refactoring safety come into play.
- **Ambiguity:** specs with deliberate gaps, scored on whether the model's assumptions are surfaced (contracts
  make assumptions explicit).
- **Weaker or cheaper models:** a ceiling for this model may not be a ceiling for smaller ones, where verification
  feedback could matter more. (Round 3 answers this: a 14B local model cannot switch languages from the sheet
  alone — 0/7 compile with one feedback pass, 4/7 with a worked example and four passes.)
- **Repeated runs** (temperature > 0) to measure variance; here each contender ran once per round.
