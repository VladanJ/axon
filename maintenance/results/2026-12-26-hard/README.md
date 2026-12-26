# Ten harder requests, 2026-12-26

120 attempts: the 10 requests of `tasks.HARD`, Axon and Rust, tools off and on, with `deepseek/deepseek-v4.1-flash-1214` (two attempts per cell) and
`z-ai/glm-5.3-flash` (one). Axon and harness of v0.100. Tables: `python3 maintenance/bench.py report DIR` and `python3 maintenance/effort.py DIR`.

## Solved: almost everything, again

| | Axon off | Axon on | Rust off | Rust on |
|---|---|---|---|---|
| DeepSeek | 20/20 | 20/20 | 20/20 | 20/20 |
| GLM | 9/10 | 10/10 | 10/10 | 9/10 |

Both failures are real mistakes in the same request (`tax-change`): one Axon and one Rust program change what a cancelled order shows, which the request rules out.
So the harder requests are still too easy to compare languages or tools by what gets solved.

## Effort: Axon costs more, and its extra tools do not pay off here

Ratios between attempts at the same request by the same model, with 95% intervals from resampling the ten requests:

| Ratio of | turns | input tokens | output tokens | seconds |
|---|---|---|---|---|
| Axon to Rust, tools off | 1.13 (0.95 to 1.34) | 1.91 (1.43 to 2.44) | 1.20 (0.75 to 1.73) | 1.80 (1.16 to 2.66) |
| Axon to Rust, tools on | 1.68 (1.43 to 1.98) | 3.36 (2.58 to 4.29) | 1.74 (1.14 to 2.44) | 3.87 (2.81 to 5.10) |
| tools on to off, Axon | 1.34 (1.16 to 1.56) | 1.49 (1.15 to 1.89) | 1.11 (0.71 to 1.53) | 1.79 (1.30 to 2.35) |
| tools on to off, Rust | 0.90 (0.75 to 1.04) | 0.85 (0.65 to 1.08) | 0.77 (0.56 to 0.96) | 0.83 (0.59 to 1.07) |

- **Without extra tools** an Axon attempt takes about as many turns as a Rust one. The input is larger, in part because the language guide (about 11,000
  characters) is sent with every turn, and Axon's `check` is slower.
- **With them** (`diff`, `context`, `impact`, `evidence`) Axon attempts get longer and nothing gets better. In Rust, where `on` adds only `diff`, there is no clear effect.
- **The behavioural diff never led to a change of the program.** It reported a difference 18 times, and each time it was the intended one. In the two failures it could
  not help: it compares sessions of *existing* commands, and both mistakes need the new one.

## What the first run found: bugs in Axon and in the benchmark

The same 120 attempts were made before, with v0.99 in progress ([before-fixes/](before-fixes/attempts.jsonl)). 118 were solved then too. Neither failure was the model's fault, and Axon
took 1.68 times the turns of Rust (tools off) instead of 1.13:

- Correct programs were refused as "defined twice", depending on the order of two import lines (v0.99). Three of DeepSeek's four Axon attempts at `backorder` ran into it, one failed.
- `check` never finished when the program's state contained a list of earlier states (v0.100).
- The harness dropped actions that did not start a line, over a hundred times for GLM in Axon and hardly ever in Rust (v0.100). One attempt failed because of it.

## Limits

- Ten requests on one small program that fits into one prompt, and two models of the same class. The intervals say nothing about other programs.
- Axon was fixed with the help of the first run and measured again on the same requests. The fixes are of general bugs, but the second run is not an independent test.
- The seconds depend on the provider and on what else the machine was doing.
- An attempt to imitate a larger program by showing the agent at most 10,000 or 18,000 characters of results at a time was given up after 12 attempts: DeepSeek read the
  same files in a circle until its turns ran out, in both languages (2 of 12 solved). That measured how the agent handles forgetting, not the language. The option was removed.
- Three bugs with names in imported modules (v0.101) were still there in both runs. No attempt is known to have met them, but that was not checked.
