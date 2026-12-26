# The maintenance benchmark

[BENCHMARK.md](../BENCHMARK.md) ended with: Axon doesn't help with small new functions, and its remaining case is
**changing code the model did not write**. This benchmark measures that. Results so far, with two cheap models:

- [2026-12-26](results/2026-12-26-hard/README.md): 120 attempts at the 10 harder requests, 118 solved. No difference between languages or tools in what gets solved. Axon
  uses about twice the input tokens; its extra tools make attempts longer and did not help. The runs did expose several bugs in Axon.
- [2026-12-25](results/2026-12-25-trial/README.md): a trial with 40 attempts at 5 of the easier requests.

- **The program:** a warehouse with a text command line (products, stock per location, customers, coupons, orders, reports), written
  twice with the same modules: [axon/](axon/) (about 670 lines, 9 modules) and [rust/](rust/) (about 850 lines, ordinary Rust without
  dependencies). Smaller than the 2–5k lines the plan asked for, so it says little about programs that don't fit in a context window.
- **30 change requests** ([tasks.py](tasks.py)): 20 easier ones (new commands, changed rules, three bug reports, changes across the data model)
  and 10 harder ones (`tasks.HARD`), where an obvious change quietly breaks something elsewhere: tax rates that must not touch old orders, renames,
  undo, partial shipping, backorders.
- **A second version of both programs** ([rules.py](rules.py), v0.109, not run by a model yet), for 8 of the requests. It behaves the same but stores what the first one computes: free units per product, the
  sum of an order, current prices in drafts. Each stored fact has a rule, which the requests don't mention and a change can break. The rules are written as comments (`axon-notes`, `rust-notes`), as invariants of the
  types (`axon-rules`), or as a check that runs after every command in debug builds (`rust-rules`).
- **Hidden tests:** 60 random sessions per request (40 for `any-case`), 1,780 in all, with the output of a Python reference
  ([reference.py](reference.py)). In `change` sessions the request must show; in `keep` sessions nothing may change. A request is
  solved only if every session is right.
- **Four conditions:** Axon or Rust, with tools `off` or `on`. `off` can read, edit, try commands, compile and test. `on` adds a
  **behavioural diff** against the original program *in both languages*, and for Axon also `context`, `impact` and `evidence`.

The comparison that decides the project's direction: if `on` helps Rust as much as Axon, the value is in the tools and not in the language.

## Use

```sh
python3 maintenance/bench.py selftest                       # no model: about 2 minutes
python3 maintenance/bench.py run x --provider scripted --out /tmp/m --tasks pay,note     # the whole loop, with the known solutions
python3 maintenance/bench.py run MODEL --out DIR --repeat 3 --spend                      # OpenRouter: costs money
python3 maintenance/bench.py run MODEL --out DIR --langs axon-notes,axon-rules,rust-notes,rust-rules --tools off --spend   # do rules in the code help?
python3 maintenance/bench.py run qwen2.5-coder:14b --provider ollama --jobs 1 --out DIR  # a local model
python3 maintenance/bench.py run google/gemma-4-12b-qat --provider lmstudio --context 32000 --max-tokens 6000 --jobs 1 --out DIR   # LM Studio
python3 maintenance/bench.py report DIR
python3 maintenance/effort.py DIR                                                        # turns, tokens and time, compared in pairs
```

With `--repeat 3` a model gets 360 attempts, 90 per condition. The report gives a 95% interval (Wilson) for each. With 90 attempts it is up to
about 20 points wide, so only large differences between conditions mean anything. API errors are counted apart, not as failures.

## Why the hidden tests can be trusted

`selftest` checks for all 92 pairs of program and request that

1. the unchanged program prints exactly what the reference prints, on every session;
2. it fails every `change` session and passes every `keep` session, so each session tests what it says;
3. a known solution ([gold.py](gold.py)) passes all of them, so the request can be solved as it is worded;
4. in the versions with stored facts, a solution that ignores the rules fails, and `axon-rules` and `rust-rules` say which rule it broke (tested for `remove`, and in Rust also for `reopen` and `split`).

## Limits

- One program, written by the same author (an LLM) as its reference, its solutions and its requests. The requests are precise; ambiguity is not tested.
- Models know Rust from training and get Axon from the 200-line guide in the prompt. That is the real situation of a new language, but it also
  means that a difference between the languages is not only about their design.
- In four requests (`half-up`, `any-case`, `one-location`, `pay`) visible tests state the old behaviour and fail after a correct change, in both languages.
- `check` takes about 20 s for Axon (it also tests every contract on random inputs) and about 1 s for Rust.
- In `axon-rules` and `rust-rules` a broken rule ends the program, so an attempt can fail for a rule that would not have shown in the output. In the versions with comments it would pass.
- `check` takes about 55 s for `axon-rules` (about 15 s for the other Axon versions), because valid random states are harder to find.
- Agents write files only inside their own workspace, but the Rust program and its tests run on your machine without a sandbox.
