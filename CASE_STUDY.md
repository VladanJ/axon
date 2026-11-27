# Case study: a legacy "date/text" module rewritten in Axon

This is the proof-of-concept for the claim in the design discussion: *an LLM should prefer Axon for a
rewrite when the dominant risk is silent behavioral drift.* It is small on purpose — the goal is to
show the full workflow (check → test → prove → mutate → equivalence oracle) on a module with realistic
legacy bugs, and to be honest about what scaling it to thousands of lines would take.

Files: [examples/case.ax](./examples/case.ax) (the Axon rewrite), [examples/case_legacy.py](./examples/case_legacy.py)
(the "legacy" implementation with planted bugs).

## The module

A tiny date/text library — exactly the kind of code that litters legacy systems and hides bugs at
boundaries:

| Function | Spec | Legacy bug |
|---|---|---|
| `is-leap(year)` | divisible by 4, but centuries only by 400 | `year % 4 == 0` (accepts 1900, 2100) |
| `parse-int(s)` | `Some(n)` / `None`, never a sentinel | returns `Some(0)` for the empty string |
| `valid-day(m, d)` | `1 ≤ m ≤ 12`, `1 ≤ d ≤ 31` | rejects day 31 |

## The workflow, in order

### 1. `check` — static tier (instant)

```
OK: 0 errors, 0 warnings, 3/3 functions check
```

### 2. `test` — unit + property tests

```
OK: 0 errors, 11/11 unit tests passed, 3/3 functions property-tested
```

### 3. `prove` — bounded exhaustive verification over the declared `(domain ...)`

```
OK: 2 proved, 0 refuted, 0 unbounded, 1 skipped
    is-leap   proved (401 cases)   # every year 1800..2200
    valid-day proved (462 cases)   # every (month, day) in 0..13 × 0..32
    parse-int skipped              # Str parameter: unbounded, tested instead
```

### 4. `mutate` — are the contracts strong enough?

```
mutation score 0.9 (36/40 killed); survivors in valid-day (4)
    (<= month 12) -> (< month 12)
    (<= month 12) -> (<= month 11)
    (>= day 1)    -> (> day 1)
    (>= day 1)    -> (>= day 2)
```

**The important finding is here.** Mutation testing uses *random* property testing, whose generator
biases toward the domain endpoints (`month=0`, `month=13`), so it under-samples the interior boundary
`month=12, day=1` and leaves 4 survivors. These are not equivalent mutants — they are real bugs that
random sampling missed. `prove` catches every one, exactly at the boundary:

```
$ sed 's/(body (and (>= month 1) (<= month 12)/(body (and (>= month 1) (< month 12)/' case.ax | axon.py prove - valid-day
FAIL: 0 proved, 1 refuted, ... refuted: valid-day
  input: { month: "12", day: "1" }   ← the single boundary value random sampling missed
```

This is the concrete argument for the **proof tier**: sampling gives confidence, exhaustion gives
knowledge, and the gap between them shows up precisely at boundaries.

### 5. `equivtest` — the equivalence oracle (new ≡ old?)

```
$ python3 tools/equivtest.py examples/case.ax examples/case_legacy.py 300
ok=false cases=900
  is-leap   ['1800']  axon=false  ref=true    # century bug
  is-leap   ['2200']  axon=false  ref=true    # century bug
  parse-int ['""']    axon=(None) ref=(Some 0) # sentinel bug
  valid-day ['5','31'] axon=true  ref=false   # day-31 bug
```

Every planted legacy bug is reported as an exact divergence between the rewrite and the legacy
reference. That is the answer to "did the rewrite preserve behavior?" — no, and here is exactly where
it (correctly) changed.

## Honest assessment

**What this demonstrates:** the complete rewrite workflow — static check, property tests, exhaustive
proof over declared domains, mutation testing of specs, and an equivalence oracle against the legacy
reference — all runnable, deterministic, and each catching a class of bug the previous tier couldn't.

**What it does not demonstrate (and what a 5,000-line study would need):**

1. **Scale.** Three functions is a demo. The thesis is about *locality under context pressure*, which
   only bites when there are dozens of interdependent functions. The `context`/`impact`/`verify`
   commands are designed for that, but they need a large module to show their value.
2. **Real ecosystem use.** The FFI mechanism exists (`examples/ffi.ax`), but the case study does not
   call a real crates.io dependency.
3. **The proof gap that matters most.** `prove` is bounded-exhaustive (bounded model checking), not
   SMT. For functions with unbounded domains — `parse-int` over strings, any list of arbitrary length —
   it falls back to sampling, which is exactly where the remaining uncertainty lives. A real Z3-backed
   `verify` is still the deciding investment.
4. **A reference for the whole module.** `equivtest` compares function-by-function. A true rewrite
   needs a *system-level* oracle (golden files, end-to-end invariants), not just per-function.

**Size cost:** the Axon rewrite is ~4× the line count of the equivalent Python, almost all of it
contracts and domain declarations. That is the price of turning "probably correct" into "proved (over
the domain)", and it only pays off when correctness is the scarce resource — which is exactly the
legacy-rewrite scenario.

## Conclusion

The case for "rewrite it in Axon" is not that Axon is a nicer language than Rust or Python. It is that
Axon turns the rewrite's dominant risk — silent behavioral drift — into something checkable: contracts
for the spec, exhaustive proof over the domain, mutation testing for the spec's strength, and an
equivalence oracle against the old code. The remaining gap is the leap from bounded-exhaustive to
SMT, and from a 3-function demo to a 5,000-line module where the locality tools earn their keep.
