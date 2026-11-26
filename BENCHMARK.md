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
