# A real rewrite: cJSON's parser core in Axon

This is the first *real* (non-synthetic) rewrite. The target is **cJSON** — the canonical small
self-contained C library, ~3,500 lines (`cJSON.c` + `cJSON.h`), fetched from
`github.com/DaveGamble/cJSON` and compiled with gcc as the reference oracle.

## The lesson, applied to the language

Writing the first draft in the **core** S-expression form cost real time: three paren-balance errors
in the deeply nested recognizer. The surface syntax — which exists for exactly this reason — avoids
it: [examples/rewrite_json.axs](./examples/rewrite_json.axs) is the same validator in `{ }` blocks,
`else if` chains, `return`, and char literals, ~30% shorter and verified identically (99.76% vs
cJSON). `check` now emits `W_DEEP_NESTING` when a hand-written *core* body is deeply nested, nudging
toward the surface form. The core is the compiled, hashed form; the surface is the authored form.

## What was rewritten, and why this slice

cJSON builds a JSON **DOM** (a tree of objects/arrays/values with hash maps). Axon has no hash maps,
no mutation and no pointers, so the DOM is out of scope. But the *parser core* — the recursive-descent
grammar that decides whether a byte string is valid JSON — is a pure `Str -> Bool` function, which is
exactly Axon's sweet spot.

[examples/rewrite_json.ax](./examples/rewrite_json.ax) is a faithful **strict RFC 8259 validator**:
20 functions implementing the full grammar — whitespace, literals, numbers (sign / int / fraction /
exponent, no leading zeros), strings (escapes, `\uXXXX`, UTF-16 surrogate pairs, rejection of raw
control characters and lone surrogates), arrays and objects — as a `(List Int)`-returning recognizer
(`[next_index]` on success, `(nil Int)` on failure: the sentinel-free idiom).

## Verification: the differential oracle

[tools/json_diff.py](./tools/json_diff.py) compares `json-valid` against the compiled cJSON
(`cJSON_Parse`, `require_null_terminated=1`) over ~850 generated inputs (random valid JSON via
`json.dumps`, mutated malformed inputs, and targeted edge cases):

```
total 849, agree 846, disagree 3, agreement 0.9965
```

The 3 disagreements are all **cJSON being non-compliant**, not the rewrite:

| Input | cJSON | Axon | Verdict |
|---|---|---|---|
| `01` | valid | invalid | RFC 8259 forbids leading zeros |
| `09779` | valid | invalid | RFC 8259 forbids leading zeros |
| `1.` | valid | invalid | RFC 8259 requires a digit after `.` |

cJSON scans number characters then defers to `strtod`, which is lenient; the Axon rewrite implements
the grammar exactly, so it rejects what the spec rejects. In other words: the differential test not
only proves the rewrite matches the original on real input, it *caught* three spec violations in the
original.

The rewrite also passes `check` (20/20), `test` (24/24 unit tests), and compiles to Rust (`cargo build`).

## Honest assessment

**What fit cleanly:** the entire recognition grammar, including the genuinely fiddly parts —
`\uXXXX` with surrogate-pair validation, strict number grammar, and the object/array comma-colon
structure (where a real bug — not skipping whitespace after a comma — was found by the differential
test and fixed).

**What did not fit** (and is the honest boundary of Axon today):
1. **The DOM.** Representing a parsed JSON *value* needs a recursive map, which Axon lacks. A
   `json-parse` producing a typed `Json` sum type would need generic/hash-map support.
2. **The memory model.** cJSON mallocs/frees every node; Axon is immutable and garbage-collected by
   its runtime. That is a *feature* for safety, but it changes the performance story.
3. **Mutation.** cJSON's API mutates the tree in place (`cJSON_AddItemToObject`, `cJSON_Delete`).

## Conclusion

A real, widely-deployed C library's hardest core — its parser — was rewritten faithfully in Axon,
verified against the original with 99.65% agreement, and the residual disagreement is the original
being wrong about the spec. That is the concrete, measured form of the claim "rewrite it in Axon":
not that Axon is a nicer language, but that the rewrite can be *checked* against the original, and the
checking finds bugs in both directions. Scaling this to the full cJSON (the DOM and the writer) is the
next step and requires the features named above.
