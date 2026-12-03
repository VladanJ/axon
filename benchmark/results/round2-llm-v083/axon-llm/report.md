# Contestant report (round 2d, Axon v0.83, given only AXON_FOR_LLMS.md)

Verbatim summary of the contestant's final message.

1. All 7 solutions pass `./check NAME test`. Runs per task: roman_strict 1, wrap_text 1, csv_fields 2,
   fifo_profit 2, date_add 2, semver_cmp 1, glob_match 2. Some second runs were tightening (fifo numeric
   bounds, date_add huge `days` handling, a comment fix in glob), not failures.
2. Unclear, missing or wrong in AXON_FOR_LLMS.md:
   - Loop termination: "measure inferred from `i < n` if omitted" is mentioned, but not that a
     `while !done` loop without `decreases` is a load error (`E_MISSING_DECREASES`, absent from the
     error table), nor when `decreases` is checked (setting a stop flag without decreasing the measure
     was accepted).
   - Records: no example of constructing a record value from `type Point {...}`; avoided them.
   - String semantics: how `Str <` orders, what `split` returns for `""`, what `parse_int` accepts
     (sign, leading zeros); parsed digits manually.
   - Guessed and worked: a `None => {}` match arm, the precedence in `0..m + 1`, returning `Option`.
   - `W_WEAK_COVERAGE` is not in the warning table.
3. "Writing Axon felt about like writing simple Rust or Python, and was easier than Rust. The only real
   friction was the loop-termination measures; the error messages and their `fix` hints were clear."

All items of point 2 are addressed in AXON_FOR_LLMS.md in v0.84 (still under 3,000 tokens).
