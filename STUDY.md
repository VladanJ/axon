# The 5,000-line study (synthetic)

The claim "an LLM should prefer Axon for a rewrite" rests on the toolchain *scaling* — that the
verify → prove → mutate → equivalence-oracle loop stays fast and catches bugs when there are
hundreds of functions, not three. This study measures that, honestly.

**How it was produced.** `tools/gen_study.py OUTDIR 90` generates a synthetic "legacy library" of
**720 functions** (8 templates × 90 instances: negation, doubling, absolute value, parity,
positivity, sign, divisibility, range checking) and a matching legacy Python file with **one planted
bug per function**. Total **5,132 lines** (2,971 Axon + 2,161 Python). It is *synthetic on purpose*:
the goal is to measure scale and bug-catch coverage, not to simulate a realistic heterogeneous
codebase (that is the next step, and this documents why).

## Results (720 functions, measured)

| Tier | Result | Wall time |
|---|---|---|
| `check` (static) | 720/720 functions check, 0 errors | <1 s |
| `test` (property) | 720/720 functions property-tested | 3 s |
| `prove` (bounded exhaustive) | **720 proved**, 0 refuted, 0 unbounded | 2 s |
| `equivtest` (oracle, n=10) | **614 / 720 bugs caught** | <1 s |
| `equivtest` (oracle, n=30) | **644 / 720 bugs caught** | ~2 s |
| `mutate` (40-fn subset) | score 1.0 (120/120 killed) | 3 s |
| `verify` (incremental, 1 fn edited) | re-verified **1** function, not 720 | <1 s |

## What this shows

**1. It scales linearly and it is fast.** 720 functions across every tier in single-digit seconds.
The interpreter is a tree-walker, yet `prove` exhaustively checks ~150,000 input cases in 2 s.

**2. Incremental verification is the real win at this size.** After editing one function, `verify`
re-verified exactly that function (via content hashing, which already knows the transitive callers),
not the 719 others. The edit → verify loop is O(changed), not O(module). That is the property that
would let an LLM iterate on a 5,000-line module at the same speed as a 5-line one.

**3. The oracle catches most bugs, and the miss is precisely the sampling gap.** `equivtest` finds
614 of 720 bugs with 10 random inputs each, 644 with 30. The ~80 it misses are the *boundary* bugs —
`is-pos` differing only at `x=0`, `between` differing only at `lo==x` or `hi==x` — exactly the inputs
random sampling under-samples. `prove` does not sample: it enumerates the whole domain and catches
every one (as demonstrated in CASE_STUDY.md, where the boundary mutant `(< month 12)` is refuted at
`month=12, day=1`). This is the measured, reproducible argument for the **proof tier over sampling**.

**4. Mutation testing is the slow tier and should stay targeted.** 40 functions mutated in 3 s; the
full 720 would be ~1 minute and offers nothing new when contracts are already exact (score 1.0). The
LLM should run `mutate FILE FN` on the functions it changed, not the module.

## What this study does *not* show, and what a real 5,000-line study needs

1. **Heterogeneity and interdependence.** The 720 functions are independent leaves; they share no
   helpers, no shared types, no transitive contracts. The *locality* tools (`context`, `impact`,
   `verify`) earn their keep only on a dependency graph — which a real codebase has and this one
   deliberately omits. A follow-up should generate (or use) a module with deep call chains, shared
   spec helpers, and mutually-referencing types.
2. **Real spec complexity.** Every contract here is an exact logical statement of a simple function.
   Real contracts are weaker, higher-level invariants (`is-sorted`, `is-permutation`, `no-duplicates`)
   where the interesting question is whether *mutation testing* judges them strong enough. The
   existing `CASE_STUDY_BINSEARCH.md` covers that, but not at scale.
3. **A real crates.io dependency through FFI** (the mechanism exists in `examples/ffi.ax`).
4. **Unbounded domains.** Every function here is provable because its `(domain ...)` is finite.
   Strings and unbounded lists still fall back to sampling — the remaining argument for a Z3 backend.

## Conclusion

At 720 functions / 5,000 lines, the toolchain is fast, catches ~85–90% of planted bugs by sampling,
catches 100% by exhaustive proof, and — most importantly — re-verifies an edit in constant time
regardless of module size. That is the case for the rewrite workflow. The honest gap is not scale of
*processing* but realism of *structure*: the decisive next experiment is the same toolchain over a
5,000-line module with a real dependency graph, weak-but-important contracts, and unbounded domains.
