# Introspection: where authoring time goes, and how to make it cheaper

Written during the v0.28 pass. The question: writing Axon in Axon (and Axon itself) — where do I
spend tokens without producing output, and what is a *structural* fix rather than a discipline one?

## The findings, in order of cost

1. **`E_NAMED_REQUIRED` — the named-argument rule.** The single largest sink. Every internal
   helper with an accumulator pattern (`(bsearch-range m key lo hi)`, `(para-text lines i end)`,
   `(find-char s c i)`) has two same-typed parameters, so every call needed named arguments or an
   exemption. Each occurrence cost a fix → regenerate → re-check round-trip. The self-call
   exemption (v0.25) removed the recursive half; the cross-function half remained.
   **Fix: downgraded to `W_NAMED_REQUIRED` (v0.28).** The rule's own rationale — "the author may
   not have both ends in view" — is false inside one module, where the author wrote both the
   signature and every call site. And a genuine swap is now caught *better*: by a property-test
   counterexample showing the concrete wrong value.

2. **Double escaping in code generators.** `tools/gen_md4c_text.py` holds the Axon source as a
   Python triple-quoted string, so a newline is `\\n` and a quoted `"` is `\\"` — two escaping
   layers, both visible in every edit. This caused at least two real bugs (the `\"`-turned-`""`
   link bug). **Structural fix:** for any future generator, write Axon string literals through a
   helper `surf(python_str)` that does the escaping, so I never hand-write `\\n`.

3. **One-error-at-a-time fixing.** The checker reports errors as a list, but I habitually fixed
   one, re-ran, and discovered the next. **Structural fix:** read the full error list and fix all
   of them in a single pass; the named-arg downgrade removed most of the volume anyway.

4. **No one-shot rebuild.** The regenerate → `check` → `test` → differential sequence was retyped
   each time. **Fix:** `tools/rebuild_md4c.sh` (added) runs it in one command.

---

## Update (v0.31): the scale rewrite — what the *next* rewrite taught

`tools/gen_large.py` + `examples/stdlib.axs` instantiate 14 generic algorithm templates over 10
concrete types (84 functions). This is a *small* preview of the 10k-line rewrite, and it is already
enough to show why the 10k-line rewrite is blocked. Four concrete frictions, in order:

1. **No generics → every template × type is copy-paste.** `reverse`/`member`/`count`/`append`/
   `dedup`/`take`/`drop` are each written once *per element type* (Int, Str, Bool, List<Int>, …):
   9 templates × 8 types = ~72 near-duplicate functions where one `reverse<T>` would do. This is the
   single largest reason the 10k-line stdlib is unmaintainable as-is — it is *the* argument for type
   parameters (Tier 2).
2. **No list `cons`, only `push` (append).** Forward list construction is impossible without a
   `reverse`-wrapped helper: `append` and `dedup` each need a `_rev` helper and a final `reverse`,
   and `dedup` still ends up keeping the *last* occurrence rather than the first (a direct
   consequence of building backward). A `cons`/`++` builtin would delete this whole class of code.
3. **Comparison is not generic.** `is_sorted`/`max`/`min`/`clamp` need `>`/`<`, which only exist for
   Int and Str, so those templates can only be instantiated over 2 of the 10 types. A generics story
   needs an `Ord`-style constraint, not just type parameters.
4. **The SMT gap, now measured at scale.** `prove` on the stdlib reports **3 proved, 39 unbounded,
   42 skipped**. The 39 unbounded include `max2_str` — a trivially-correct function that cannot be
   *proved* because the symbolic prover (v0.30) handles only Int, and there is no Str/List theory.
   This is the remaining SMT backlog, made concrete rather than asserted.

**Conclusion:** the next 10k-line rewrite cannot be written as intended until generics (1, 3) and
list `cons`/`++` (2) exist; without them it degenerates into unmaintainable copy-paste. The order
of work is therefore forced: **generics + `cons` before the big rewrite**, and the SMT backend's
Str/List theories before `prove` can cover a stdlib.

**Resolution (v0.32):** friction #2 is now fixed — `cons` (prepend) and `cat` (list concat) are
builtins (checker, interpreter, Rust backend), so `append`/`dedup` are direct `cons`-recursions
with no `reverse`-wrapped helper, and `dedup` keeps the *first* occurrence.

**Resolution (v0.33):** friction #1 is now fixed — **generic functions** (`fn f<T>(xs: List<T>)`)
instantiate at call sites via unification, so the stdlib shrank from 84 to 20 functions (the 8
shape algorithms are one `T`-generic function each).

**Resolution (v0.34):** friction #3 is now fixed — an **implicit `Comparable` constraint**: the
checker records which type parameters are compared, and a call site binding one to a non-Int/Str
type is rejected. The stdlib is now **14 generic functions** (down from 84).

**Resolution (v0.36):** friction #4 is *partially* addressed — **list-length abstraction**: `prove`
represents a `List<Int>` parameter by its length and proves length properties (`double_len`,
`append_len`, `cons_len`) for all inputs.

**Resolution (v0.37):** friction #4 is addressed further — **structural induction** over list
length proves recursive length properties (`append_len_rec`), and a latent `==` soundness bug in
the symbolic prover was found and fixed.

**Resolution (v0.38):** friction #4's *length* fragment is now closed — **string-length
abstraction** proves `concat_len` (and the list/string length fragment generally). What remains is
string *content* (comparison, substrings, membership): a full string *theory*, which is a real SMT
solver's job — the one piece of friction #4 that a bounded increment cannot honestly provide.

**Resolution (v0.63):** friction #4 is now closed — the **SMT backend** (`z3-solver`, optional)
proves the Int/Bool/Str/List/U64/Float fragment, recursion with proved termination, and loops with
`invariant`/`decreases`; every "refuted" is certified by an interpreter replay, and the
hand-written provers may never be the only reason for "proved" (ToDo P0-1, DESIGN.md §16). The
completeness suite proves 29 of its 30 true contracts; the must-not-prove suite stays at 0 proved
over 42 wrong contracts.

## Update (v0.41–v0.45): the bitwise/crypto rewrites — a second round of findings

Rewriting stb_ds's hash map, then CRC-32/Adler-32/FNV-1a, SHA-256, and base64 surfaced a fresh
batch of frictions, all in the *primitive operators* rather than the type system:

1. **No bitwise operators.** `stbds_hash_string` (FNV rotate + Thomas Wang mix) cannot be written
   at all without `& | ^ ~ shl shr`. **Fix (v0.41):** added across checker, interpreter, surface,
   and Rust backend. `>>` collides with `List<List<Str>>` in the surface lexer (the C++
   tokenization problem), so the surface spells shifts `shl`/`shr`.
2. **Hex literals.** A checksum/crypto module is wall-to-wall bit masks; decimal masks are
   unreadable and error-prone. **Fix (v0.42):** `0x…`/`0X…` in both lexers.
3. **`+` doesn't concatenate lists.** I reached for `xs + ys` twice — SHA-256's padding and
   base64's decode loop — and hit `E_TYPE: expected Int, got (List Int)` both times, because the
   runtime already allowed it but the *checker* didn't. **Fix (v0.45):** `+` is polymorphic
   (Int / Str / List), matching Python.
4. **The Rust backend had a gap the interpreter didn't.** It handled `& | ^ << >>` but not the
   surface names `shl`/`shr`, so transpiling any bitwise module crashed; and negative shift counts
   leaked Python's `ValueError` out of the interpreter. **Fix (v0.45):** `shl`/`shr` emitted,
   shifts guarded with `E_REQUIRES (0 <= shift < 64)`.
5. **Not fixed (deliberate):** the Rust backend maps `Int` → `i64`, so 64-bit *unsigned* constants
   (FNV-1a's `0xcbf29ce484222325`) are rejected with `E_RUST_RANGE`. The checksum rewrite is
   interpreter-only for that one hash. This is the documented boundary in `RUST_BACKEND.md`, not a
   bug — unbounded `Int` in Rust needs `i128`/bignum, a larger design decision.

The pattern is the same as v0.28/v0.31: **real code surfaces missing primitives faster than any
introspection can.** Two rewrites found the same list-concat gap; three modules hand-roll the same
`codes` (Str → code-point list) helper, which is a candidate for a future `codes`/`text` builtin.

## What this says about the language's ergonomics

The named-arg rule is the instructive case. It was added to prevent a real class of bug (swapped
same-typed arguments), but its *severity* (error vs. warning) was set assuming a human author who
can't hold the whole module in view. For an LLM author, the opposite holds: the whole module is in
view, so the right severity is a warning whose `fix` is the named rewrite — information, not a
blocker. The principle generalizes: **a diagnostic's severity should be keyed to whether the
author can see both ends of the code in question.** Enforce at module boundaries; warn within.
