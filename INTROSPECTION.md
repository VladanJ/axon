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

## What this says about the language's ergonomics

The named-arg rule is the instructive case. It was added to prevent a real class of bug (swapped
same-typed arguments), but its *severity* (error vs. warning) was set assuming a human author who
can't hold the whole module in view. For an LLM author, the opposite holds: the whole module is in
view, so the right severity is a warning whose `fix` is the named rewrite — information, not a
blocker. The principle generalizes: **a diagnostic's severity should be keyed to whether the
author can see both ends of the code in question.** Enforce at module boundaries; warn within.
