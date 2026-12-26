# Trial, 2026-12-25: does the setup work with real models?

40 attempts for $0.63: 2 models, 5 requests (`bulk-at-ten`, `net-sales`, `note`, `transfer`, `credit-limit`), Axon and Rust, tools off and on, one attempt each, with the
harness of v0.97. Table: `python3 maintenance/bench.py report maintenance/results/2026-12-25-trial` (from `attempts.jsonl`).

| Model | Axon off | Axon on | Rust off | Rust on |
|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash-1214 | 4/5 | 4/5 | 5/5 | 4/5 |
| z-ai/glm-5.3-flash | 4/5 | 4/5 | 5/5 | 5/5 |

**All five failures come from the benchmark, not from wrong programs:**

- Three (DeepSeek, `credit-limit`): the request said that a bad amount is refused "as elsewhere". The tests want `bad price`, the model wrote
  `bad amount`. With that word accepted, all 60 sessions of all three are right.
- Two (GLM, Axon): it used up the limit of 8,000 tokens per reply before writing anything, probably by thinking, turn after turn. All 89 replies
  without an action were empty; 69 of them were in Axon. Whether it would have solved the two requests is unknown.

What follows from it:

- **Nothing about Axon against Rust, or tools on against off.** Five attempts per cell, one of each, and no failure that says something about either.
- **These requests are too easy** to separate the conditions, even for two of the cheapest models. No attempt broke old behaviour, so the
  behavioural diff (25 runs) had nothing to catch.
- **Axon cost GLM more:** 14 turns against 7 to 8, and 65,000 to 70,000 output tokens against 19,000 to 26,000. Most of that is the empty replies. For DeepSeek
  there is no clear difference.

Changed afterwards (v0.98): precise error texts in `credit-limit` and `pay`; 32,000 tokens per reply; a reply that is cut off is reported to the agent
and counted; the prompt says which of the guide's commands exist (agents had tried `axon.py test` and similar 28 times).
