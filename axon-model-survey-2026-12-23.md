# Which Axon features would models want in their ideal language?

**December 23, 2026 · 10 named routes queried · 9 usable replies**

All nine respondents would use Axon’s design as a starting point, **with changes**. The unanimous endorsements were **edit-specific context** and **structured, actionable diagnostics**. The unanimous qualification was **proof and termination checking**: all nine saw value in the bundle, but none would adopt the bundle without a scope or policy change.

## What each model said

These are paraphrases of the model replies, not quotations. The names in the first column match the feature matrix below.

| Respondent | Overall verdict | Strongest features to keep | Most important change | What’s missing or underemphasized |
|---|---|---|---|---|
| Claude Fable Latest | Agree with changes | Checked local headers, derived context, and diagnostics with replayable examples | Budget proof as an opt-in tier; permit flagged default match arms; make shadowing a lint | Incremental adoption in existing repositories, state and async, and a way to check that contracts express user intent |
| Gemini Neon Latest | Agree with changes | Local contracts and impact analysis, one-pass JSON diagnostics, and shrunk counterexamples | Make proof and termination requirements opt-in for critical code; support scoped state and long-running loops | Structured concurrency, package versioning, custom generators, and observability |
| Kimi Pro Latest | Agree with changes | Derived local interfaces and actionable diagnostics that make edits reviewable | Make proof, property testing, and mutation analysis incremental and risk-based; allow explicit safe catch-alls and exception interop | Package and build tooling, debugging, libraries, and migration paths |
| GPT Astra Latest | Agree with changes | Edit-specific context and impact lists, and counterexamples that become runnable regression cases | Require decreases for total functions, not long-lived service loops; configure expensive runtime contracts; key proof reuse on verifier assumptions too | Source-preserving refactoring across modules, with reviewable diffs and named call-site updates |
| Grok Latest | Agree with changes | Derived headers and impact reports; one-pass diagnostics with stable codes, locations, and fixes | Keep default purity, but add explicitly tracked local mutation to the ordinary profile | Checkable concurrency and I/O behavior, including cancellation, ordering, and resource use |
| GLM Latest | Agree with changes | Small, checked edit-context slices and one-pass diagnostics | Put proof and mandatory decreases behind a per-function or profile opt-in with solver time budgets | Incremental migration from existing repositories, state, async, and concurrency |
| Amazon Ergo | Agree with changes | Local contract/effect interfaces and fix-oriented diagnostics | Keep the fast check/test loop; scope expensive checks by module, risk, and budget | Semantic diff/merge, compatibility and deprecation, and automated migration |
| Meta Muse Wonder | **No usable reply** | — | — | Route returned HTTP 402 on a targeted retry. Excluded from the tallies. |
| MiniMax M4 | Agree with changes | One-pass diagnostics and ordinary-expression contracts with caller/callee blame | Make proof and mandatory decreases opt-in and time-budgeted; don’t let inconclusive results block everyday edits | The “impure shell”: state, async, and how to specify and review orchestration |
| Kimi K3.1 Pro | Agree with changes | Minimal edit context, dependency impact, and actionable diagnostics | Infer simple termination measures, annotate when inference fails, and permit explicitly marked catch-alls where appropriate | Package and IDE tooling, debugging, concurrency, and migration of existing projects |

## Feature ratings

**A** = adopt as described · **C** = adopt conditionally or with a material change · **D** = reject the policy or prefer a different design. Each vote covers the named bundle, not every individual mechanism in it. In particular, a **C** for matching can mean “keep exhaustive algebraic data types, but relax the blanket catch-all ban,” and a **C** for proof does not mean “drop the prover.”

| Feature bundle | Fable | Neon | Kimi Pro | Astra | Grok | GLM | Ergo | M4 | K3.1 | A / C / D |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Local interfaces, edit-specific context, and impact analysis | A | A | A | A | A | A | A | A | A | 9 / 0 / 0 |
| Built-in runtime contracts and caller/callee blame | A | A | A | C | A | A | A | A | A | 8 / 1 / 0 |
| SMT proof, invariants, and mandatory or inferred termination measures | C | C | C | C | C | C | C | C | C | 0 / 9 / 0 |
| Default purity, explicit effects, typed failure, immutable values | A | C | C | A | C | A | A | A | C | 5 / 4 / 0 |
| Algebraic data types, exhaustive matching, and no catch-all | C | C | C | A | A | A | C | C | C | 3 / 6 / 0 |
| Checked partial operations and 64-bit arithmetic; explicit conversions | A | A | C | A | C | A | A | C | A | 6 / 3 / 0 |
| Excluding macros, laziness, shadowing, inheritance, and exceptions outside typed failure | C | C | C | A | A | A | C | C | C | 3 / 6 / 0 |
| Mandatory labels where same-typed arguments could be swapped | A | D | C | A | A | C | A | A | C | 5 / 3 / 1 |
| One-pass structured diagnostics with stable codes, locations, and fixes | A | A | A | A | A | A | A | A | A | 9 / 0 / 0 |
| Property testing, coverage warnings, shrinking, and refutation replay | A | A | C | A | A | A | C | A | C | 6 / 3 / 0 |
| Mutation testing of contract and test strength | C | C | C | A | C | C | C | C | C | 1 / 8 / 0 |
| Familiar syntax, canonical IR, and a compact guide | A | C | A | A | C | A | A | A | A | 7 / 2 / 0 |
| Content-addressed definitions, dependencies, and reuse | A | C | A | C | A | A | C | C | C | 4 / 5 / 0 |
| Consistent interpreter/Rust behavior, differential tests, explicit FFI | A | A | C | A | A | A | A | A | A | 8 / 1 / 0 |

## What the agreement means

- **Strongest shared preference: put useful information where the next edit happens.** All nine adopted the context/impact bundle and the structured-diagnostics bundle. Eight adopted built-in contracts with blame as described. A checked header can help a model skip irrelevant code, but Astra pointed out that a contract can pass while omitting a behavior callers rely on.
- **Distinguish a capability from a default requirement.** All nine rated the proof/termination bundle conditional, and eight rated mutation testing conditional. The usual objection was scope, latency, or annotation burden rather than the usefulness of proofs or mutants. Five endorsed the same-type label rule as written, three would change it, and Neon rejected it; that was the only outright rejection of a bundle.
- **The gap is ordinary software work.** Across replies, models asked for state and concurrency, an incremental path into existing repositories, and better support for cross-module changes. The common evidence objection: small, self-contained coding tasks or studies on general feedback mechanisms do not show that Axon’s exact rules improve real maintenance.

This is evidence of **agreement in stated preferences after reading the proposal**. It is not evidence that the same designs would arise unprompted, that they are optimal, or that they improve performance. For the Platonic-ideal thesis, the next comparison is to ask unfamiliar models what they need *before* showing them Axon, then measure which independently requested features help on held-out maintenance tasks.

## Method and route record

All respondents received the same two reference texts at commit `182e39de9b8ce628a2435d38fa4a9918004951fa`: [INFLUENCES.md](https://github.com/VladanJ/axon/blob/182e39de9b8ce628a2435d38fa4a9918004951fa/INFLUENCES.md) and [SYNTHESIS.md](https://github.com/VladanJ/axon/blob/182e39de9b8ce628a2435d38fa4a9918004951fa/SYNTHESIS.md). The instruction was to assess Axon as a candidate for writing, reviewing, maintaining, and verifying practical software under finite context and tool time, including handoff to humans and other agents. Models graded the proposal and its implementation defaults separately from the strength of its research evidence. They did not receive each other’s responses. The nine usable replies each reported reading both documents.

Six replies came back as structured output on the first attempt. Three came back as ordinary final replies after a retry using the same substantive rubric. The table records the named routes used; it cannot verify the exact underlying checkpoints of `latest` aliases, including whether the two Kimi routes resolved to distinct checkpoints. This was not a blinded or controlled performance experiment.

| Respondent | OpenRouter model ID |
|---|---|
| Claude Fable Latest | `~anthropic/claude-fable-latest` |
| Gemini Neon Latest | `~google/gemini-neon-latest` |
| Kimi Pro Latest | `~moonshotai/kimi-pro-latest` |
| GPT Astra Latest | `~openai/gpt-astra-latest` |
| Grok Latest | `~x-ai/grok-latest` |
| GLM Latest | `~z-ai/glm-latest` |
| Amazon Ergo | `amazon/ergo-1.0` |
| Meta Muse Wonder | `meta/muse-wonder` |
| MiniMax M4 | `minimax/minimax-m4` |
| Kimi K3.1 Pro | `moonshotai/kimi-k3.1-pro` |
