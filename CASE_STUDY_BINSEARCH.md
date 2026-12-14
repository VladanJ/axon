# Case study: binary search + insertion sort, C vs Axon

Files: [binsearch.c](./examples/binsearch.c) (reference), [binsearch.ax](./examples/binsearch.ax) (port using verified loops), [binsearch_recursive.ax](./examples/binsearch_recursive.ax) (first port, recursion only), [binsearch_buggy.ax](./examples/binsearch_buggy.ax) (the C bugs planted in Axon).

Binary search was chosen because it is *the* textbook example of code that looks correct but isn't. Off-by-one bounds, reads past the end, infinite loops and the famous `(lo+hi)/2` overflow have appeared in published, peer-reviewed code for decades.

## Results

### The two planted C bugs

| Bug | C behavior | Axon behavior |
|---|---|---|
| Inclusive `hi` with `hi = n` → reads `a[n]` (plus `(lo+hi)/2` overflow) | **Silently returns `5`** for a key that is not in the array (undefined behavior, no diagnostic) | `axon.py test` finds the minimal counterexample `xs=(list -3), key=-2` → `E_REQUIRES: precondition of builtin 'get' violated`, with the exact AST path of the failing `get` |
| `lo = mid` instead of `mid + 1` | Hangs forever | **Loop version:** `E_DECREASES: loop measure (- hi lo) did not decrease (1 -> 1)` at **iteration 2**, with `state` = `previous_state` = `{lo: 0, hi: 1}`. *Recursive version:* `E_DEPTH` after 3,000 calls |
| Overflow of `lo + hi` | Real bug in C/Java | Cannot stay silent: `Int` is a checked 64-bit integer in both backends (v0.64), so `lo + hi` raises `E_OVERFLOW` with Rust's exact panic text, and `prove` treats "fits in i64" as a proof obligation |

The overflow row is partly a *language-level* fix, not a verification win. Checked 64-bit arithmetic has no extra runtime cost in compiled Rust (release keeps the checks) — the bsearch midpoint in Axon uses `(lo + (hi - lo) / 2)`, the overflow-safe idiom.

### The correct port

`axon.py test examples/binsearch.ax`: 8 unit tests (including a 200,000-iteration loop and negative tests for the spec helpers) and 10 functions property-tested on 300 inputs each. All contracts and loop invariants hold, with no coverage warnings, in about 3.9 s.

Stack depth: the recursive `sum` fails with `E_DEPTH` on `(range 5000)`; the loop-based `big-sum` handles 200,000 elements in constant stack.

The `bsearch` contract is the **complete** functional specification of binary search. Since v0.2 it returns a `Found` value instead of the C-style `-1`:

```lisp
(type Found (At (index Int)) (Missing))

(requires (is-sorted xs))
(ensures (match result
           (case (At i) (and (and (>= i 0) (< i (len xs)))   ; index is in bounds
                             (= (get xs i) key)))              ; and actually points at key
           (case (Missing) (not (contains xs key)))))          ; "not found" is never a lie
```

A caller can no longer forget the "not found" case: any `match` on the result must handle `Missing`.

`sort` is specified as `(is-sorted result)` + `(is-permutation result xs)`, which together are exactly what "sorting" means.

### Size (measured in lexemes: identifiers, literals, operators, parentheses)

| | Lexemes |
|---|---|
| C implementation (`insertion_sort` + `bsearch_int`) | 122 |
| Axon, recursive (6 functions) | 450, of which **131 are contracts** |
| Axon, loops (3 functions) | 546, with more invariants than the recursive version |
| Axon specification helpers (`is-sorted`, `count`, `is-permutation`, ...), either version | 393 |

**Axon is about 3.7–4.5× larger** for the implementation alone. The honest breakdown of why:

1. **Contracts (≈30%)** are the intended cost. In C this information doesn't exist at all.
2. **Loops are explicit, not short:** I expected verified loops to shrink the code. They halved the number of functions but *grew* the lexeme count, because every loop carries a mandatory `decreases` and invariants are cheap to add, so I added more. Loops pay for themselves in stack safety and termination checking, not in tokens.
3. **No standard library:** `is-sorted`, `count`, `contains` and `is-permutation` were written by hand. In a real Axon these would be verified stdlib functions written once, so the 393 lexemes of helpers would almost disappear.
4. **Parentheses:** roughly a third of all lexemes. They are cheap for me to produce, but they are not free.

## What this means for me as the author, honestly

**Real benefits I observed while writing this:**
- **I didn't have to reason about whether it was correct; I got told.** In C, I would "mentally execute" the loop for edge cases (empty array, one element, key below/above everything) and hope. Here, the generator tried exactly those cases (`(nil Int)`, `(list -3)`, lists of equal elements) and the contracts judged the result.
- **Errors were immediately actionable.** Each failure came with a minimal input, the AST path of the failing node, and (after the improvement made during this case study) the actual looping function plus its repeating state. That is a one-step fix, not a debugging session.
- **The interface is self-contained.** To use `bsearch` I need its 5-line header, not its body. In C, `int bsearch_int(const int*, int, int)` says nothing about sortedness, bounds or the meaning of `-1`.
- **Undefined behavior doesn't exist.** The C out-of-bounds bug produced a *plausible-looking* wrong answer. That is the worst kind of bug for an LLM, because nothing signals that anything went wrong.

**Real costs:**
- About 4× more tokens to write. A stdlib would remove most of the helper code, but contracts, measures and invariants stay; they are the point.
- Property testing found every bug here, but it is not proof. Random sorted lists are rare, which is why a `search-any` harness that sorts first was needed; an SMT backend would make this unnecessary.
- No ecosystem and no performance story yet (a tree-walking interpreter, persistent lists with O(n) `push`).

## Improvements made because of this case study

1. **Verified loops** (`loop` with `vars / invariant / decreases / until / with / next / result`). Motivation: recursion limits input size to the stack depth, and non-termination was only detected after 3,000 calls. Now a hang is reported at the first iteration that fails to make progress.
2. **`with` clause in loops.** Writing binary search without it meant repeating `mid` and `xs[mid]` in three `next` expressions: wasted tokens and a chance for the copies to drift apart.
3. **Truncated values in diagnostics.** The first deep-recursion error contained three copies of a 5,000-element list. Diagnostics now print at most 8 elements per list.
4. **Better blame for deep recursion.** The first run blamed non-termination on `is-sorted-from`, the function that happened to hit the depth limit, which was misleading. The interpreter now blames the function that **dominates the call stack** and returns its last three argument sets (`recent_calls`). That turned a confusing diagnostic into a self-explanatory one. 
This kind of feedback loop between "what confused the LLM" and "what the tool reports" is what the language is meant to optimize.

## Second round (v0.2): mutation testing, coverage, named arguments, sum types, context

### Mutation testing: how strong are these contracts?

`axon.py mutate examples/binsearch.ax` generated 107 single-point mutants of the function bodies on the first run. **Score 0.95**, with 5 survivors:

| Survivor | Verdict | Action |
|---|---|---|
| `is-permutation`: `and → or` | **Real gap.** The spec helper was never tested on inputs it should *reject*: the tests only ever fed it real permutations | Added 3 negative tests → all 11 `is-permutation` mutants killed |
| `insert`: `< → <=` | Equivalent: equal integers can't be told apart | none |
| `bsearch`: `div 2 → div 3` | Equivalent **for correctness**: a 1/3 split is still a correct search, just slower. The contracts say nothing about complexity | Noted as a spec limitation |
| `bsearch`: `< → <=`, `> → >=` | Equivalent: when `v = key`, `found` is set and the loop ends anyway | none |

After the fix: **0.96 (97/101)**, and the 4 remaining survivors are all equivalent. (The mutant count changed because `bsearch` now returns `Found`.) The run takes about 38 s.

The same tool on `basics.ax` found that `fizz` scored **0.33**: it had no `ensures` and only one test (`fizz 15`). Four unit tests raised it to 1.0. `abs` stays at 0.75 because its two survivors (`x < 0 → x <= 0`, and `0 → 1` in that comparison) are equivalent at `x = 0`.

**What this means for me:** this was the most valuable tool so far. Every earlier check asks "does the code satisfy the spec?"; this one asks "would the spec notice if the code were wrong?" I had no way to know that `is-permutation` was effectively unchecked.

### Coverage warning

On the recursive port, `test` now warns `W_WEAK_COVERAGE` for `bsearch-range`: random lists almost never satisfy `(is-sorted xs)` plus the bounds preconditions, so very few cases actually ran. In the first round I only noticed this by luck and wrote the `search-any` harness by hand. Now the tool says so.

### Named arguments

Turning on the rule flagged 23 call sites across the examples where same-typed arguments could be swapped silently, e.g. `(bsearch-range xs key lo hi)` (three `Int`s) and `(is-permutation result xs)` (two lists). Each fix was copy-paste from the diagnostic. The recursive port pays the most, because of its many index/accumulator parameters; the loop port only needed one change.

### `context`

| Target | Context | Whole file | Ratio |
|---|---|---|---|
| `sort` | 257 lexemes | 1,327 | 5.2× smaller |
| `bsearch` | 470 lexemes | 1,327 | 2.8× smaller |

`bsearch` saves less because its spec helpers (`is-sorted`, `contains`, `is-at`) have no `ensures`, so their bodies must be included as their specification. Stronger `ensures` mean smaller contexts.

## Third round (v0.3.1): an in-place sort, and mutation testing catching my own refactor

Compiled to Rust, the original sort was 10× slower than C, because Axon's `insert` rebuilt the list on every insertion. I added a `set` builtin and rewrote `sort` as the same shifting insertion sort as the C code (two nested loops, with `decreases j` on the inner shift). The Rust backend then needed "Vec mode" to match C (see RUST_BACKEND.md); the generated sort now runs on par with C and hand-written Rust.

The rewrite removed `insert`, and with it the only positive use of `contains` (`insert` ensured `(contains result x)`). **Every test still passed.** Mutation testing did not: the score fell from 0.96 to 0.91, and the survivors pointed exactly at the damage:

- `contains`: `(> (count xs x) 0)` could become `(< ... 0)` (always false) unnoticed.
- `is-sorted`: stepping by 2 instead of 1 went unnoticed, because the only negative test, `(list 2 1)`, has its bad pair at index 0.
- `is-sorted-prefix`, the new invariant helper, had no tests at all. Since `sort` is correct, a weakened invariant never fires.

Seven small tests restored the score to 0.96 (114/119); the remaining 5 survivors are equivalent mutants (`sort` starting at `i = 0` adds a no-op iteration, `<=` vs `<` when shifting equal integers, plus the three `bsearch` ones from round 2).

This is the clearest evidence so far for the thesis: a refactor that keeps every test green can still silently weaken the specification, and only a tool that attacks the spec itself notices.

## Suggested next features, from this experiment

1. ~~Verified loops~~, ~~mutation testing~~, ~~sum types~~, ~~named arguments~~, ~~context~~ (done). Next: `(decreases ...)` for recursive functions too.
2. A verified standard library of specification predicates (`sorted`, `permutation`, `count`, `forall-index`).
3. Bounded quantifiers in contracts: `(forall i 0 (len xs) (<= (get xs i) (get xs (+ i 1))))` instead of hand-written recursive helpers.
4. SMT verification, so `bsearch` is *proved* and not just tested.
5. Complexity contracts (e.g. `(cost (log (len xs)))`), so that `div 2 → div 3`-style survivors become detectable.
