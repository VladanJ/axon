# Reproducers from the review of v0.59–v0.66

These files reproduce the open findings in [ToDo.md](../../ToDo.md) section **R**. They live in a
subdirectory on purpose: the regression gate (`tools/check_all.py`) only globs `examples/*.ax[s]`,
and these files currently fail. When a finding is fixed, move its cases into the regular suites
(`examples/prove_soundness.axs`, `examples/modules_bad/`, `examples/generic_bad/`) so the gate
guards them from then on, and delete them here.

| File | Finding | Expected after the fix |
|---|---|---|
| `smt_false_proofs.axs` | R1: six false "proved" results in the SMT backend | `prove`: 0 proved |
| `modules_types/ut.axs` (imports `t1.axs`) | R6: a module that declares a type cannot be imported | `check` OK |
| `modules_types/main.axs` (imports `a.axs`, `b.axs`) | R6: two modules both declare a `Circle` constructor | `check` OK, `test` 1/1 |
| `generic_unconstrained.axs` | R7: the unknown type `?` acts as a wildcard; `rust` crashes | `check`: `E_TYPE` |
| `semantics_probe.axs` | R.0 evidence (passes): Int/U64 edge cases, interpreter vs Rust | difftest: 0 mismatches (move into `semantics.axs`) |

Commands (run from the repository root):

```
python3 axon.py prove examples/review_v066/smt_false_proofs.axs
python3 axon.py test  examples/review_v066/smt_false_proofs.axs      # a counterexample for every function
python3 tools/adversarial.py examples/review_v066/smt_false_proofs.axs
python3 axon.py check examples/review_v066/modules_types/ut.axs
python3 axon.py test  examples/review_v066/modules_types/main.axs
python3 axon.py check examples/review_v066/generic_unconstrained.axs
python3 axon.py rust  examples/review_v066/generic_unconstrained.axs /tmp/out
python3 tools/difftest.py examples/review_v066/semantics_probe.axs 60
```
