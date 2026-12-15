# Synthesis: everything known to make LLMs better at programming, in one language

Axon is not an agent framework, a prompting method, or a fine-tune. It is the **substrate**: the
programming language and toolchain that implement, in one coherent design, the conclusions of the
LLM-programming literature and practice. [DESIGN.md](./DESIGN.md) names each failure from the
designer's own experience; this file names the **external findings** that independently converge
on the same answer.

Every feature below has **two parents**: a programming-language idea
([INFLUENCES.md](./INFLUENCES.md) — where it came from in PL literature) and an LLM-research
finding (this file — why it makes an LLM author better). The filter was the same in both: *does
it save context, remove ambiguity, make errors actionable, or let tools check the work?*

| Finding | Source | In Axon | Proof in this repo |
|---|---|---|---|
| **Feedback loops beat one-shot generation**: models fix errors when the errors are reported back, repeatedly | Self-Debugging (Chen et al., ICLR 2024), Self-Refine (Madaan et al., NeurIPS 2023), Reflexion (Shinn et al., NeurIPS 2023); caveat: self-repair without a reliable oracle signal gains little (Olausson et al., ICLR 2024) — which is why the loop is backed by contracts, tests and proofs rather than free-form reflection | The edit → `check` → `test` → `prove` loop; every diagnostic carries `code`/`message`/`line`/`fix`, and the checker reports all errors in one pass | [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md) loop; [CASE_STUDY.md](./CASE_STUDY.md) |
| **Execution feedback is the signal**: run the code, show what happened, let the model react | AlphaCodium flow engineering (Ridnik et al., 2024), LEVER (Ni et al., ICML 2023), AlphaCode's test filtering (Li et al., Science 2022) | Property tests generate typed inputs for *every* function and return a **minimal counterexample**; a refuted proof is replayed with the exact failing input | `examples/buggy.ax` (6/6 planted bugs); [tools/replay_refutations.py](./tools/replay_refutations.py), [tools/adversarial.py](./tools/adversarial.py) |
| **A machine verifier is better than more sampling**: proof feedback outranks generation attempts | AlphaProof (IMO), Lean/Coq feedback practice, ProofWriter | `prove` (z3): each contract is `proved` / `refuted` / `unbounded` with a reason — and refuted names the failing obligation, its line and a fix hint | `examples/prove_modular.axs` (18 proved, modular calls); [tools/prove_fuzz.py](./tools/prove_fuzz.py); [tools/r10_snapshot.json](./tools/r10_snapshot.json) |
| **Long contexts degrade; locality wins**: models use the middle of long contexts badly | Lost-in-the-Middle (Liu et al., TACL 2023), repository-level retrieval (RepoBench, Aider's repo map) | A function header is a complete, checked interface (types, effects, contracts); `context` prints the minimal slice needed to edit one function; `impact` lists what an edit breaks | [DESIGN.md](./DESIGN.md) §1, §12; `axon.py context/impact` |
| **Models code best in languages they have seen** | pretraining distribution; surface-syntax migration practice | The surface syntax (`.axs`) is Rust/Swift/Kotlin/Python-shaped; S-expressions remain only as the canonical intermediate form; `render` produces the human view | [SURFACE.md](./SURFACE.md); [BENCHMARK.md](./BENCHMARK.md) |
| **Small, loadable specifications** | in-context learning; context-window economics | The whole language fits a ≤3,000-token cheat sheet; round 2d grades models given *only* that sheet | [AXON_FOR_LLMS.md](./AXON_FOR_LLMS.md); [BENCHMARK.md](./BENCHMARK.md) round 2d: 7/7 tasks, 1,078/1,078 hidden cases |
| **Structured, machine-readable output** | tool-use / function-calling conventions; Rust's `--error-format=json` | All tool output is JSON with stable error codes; `render`/`context` are the only prose | [SPEC.md](./SPEC.md) error format; gate's `api_transpile` step (663 functions) |
| **The bugs LLMs actually commit**: boundary/security vulnerabilities, and ergonomic slips — swapped arguments, shadowed names, missing `match` cases | Security: "Asleep at the Keyboard?" (Pearce et al., IEEE S&P 2022 — ~40% of generated programs vulnerable across CWE scenarios). The ergonomic classes come from PL design and the repo's own case studies, not that paper | Named arguments required *exactly* where a swap is invisible to the type checker; shadowing forbidden (`E_SHADOW`); no catch-all `match`; checked 64-bit arithmetic with proof obligations | [DESIGN.md](./DESIGN.md) §2, §10, §11; [INTROSPECTION.md](./INTROSPECTION.md); [CASE_STUDY_BINSEARCH.md](./CASE_STUDY_BINSEARCH.md) |
| **Tests as the interface between the LLM and the code** | TDD-for-agents practice (SWE-agent, Meta's TestGen-LLM), QuickCheck (Claessen & Hughes, 2000) | Contracts are the tests: property tests, expected-failure tests (`test name fails E_OVERFLOW: …`), and mutation testing measures *specification* strength, not just test strength | [tools/prove_mutants.py](./tools/prove_mutants.py); `examples/semantics.axs` (34/34 incl. 12 expected failures) |
| **Honest evaluation, graded like the literature** | HumanEval (Chen et al., 2021), SWE-bench (Jimenez et al., ICLR 2024): hidden tests | BENCHMARK.md grades the same models on Rust vs Rust + verification tools vs Axon: same correctness, **+9–15% tokens** | [BENCHMARK.md](./BENCHMARK.md) |
| **Provenance and reuse** | Unison's content addressing; code-deduplication practice | `hash(fn)` is the SHA-256 of the canonical form — renaming is free, duplicates are detectable, a verified function is reusable by content | `examples/dedup.ax`; the gate's hash-stability step (G5) |
| **Determinism** | prompt flakiness; reproducibility of agent runs | Same input → same result in the interpreter *and* compiled Rust: 65,647 differential cases, 0 mismatches (full gate, v0.90) | [tools/difftest.py](./tools/difftest.py); [RUST_BACKEND.md](./RUST_BACKEND.md) |

**What this synthesis deliberately does not include:** prompting strategies (self-consistency, tree
search), fine-tuning, agent orchestration, RAG/MCP tool plumbing, and planning. Those live *above*
the language and compose with it — a model cannot self-refine productively in a language whose
diagnostics are prose, nor verify itself in a language where the contract is a comment.
