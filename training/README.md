# Does Axon stay hard for a model that has practised it?

Models have read a lot of Rust and Python and no Axon. This experiment asks how much of Axon's handicap is only that. A small open model gets one
short training run on Axon programs, and then solves the same small tasks as before. (December 2026, v0.110)

**Result: practice removes most of the handicap, but not all of it.** After 92 minutes of training the model solves 55.9% of the tasks in Axon instead of
6.4%. The same training with Python solutions gives 66.4% in Python. Nothing here shows that Axon is better than Python or Rust.

| Model | Language | Solved of 345 | Share | 95% interval | HumanEval (148) | MBPP (197) |
|---|---|---|---|---|---|---|
| untrained | Axon | 22 | 6.4% | 4%-9% | 7 | 15 |
| untrained, with [the guide](../AXON_FOR_LLMS.md) of v0.109 in the prompt | Axon | 28 | 8.1% | 6%-11% | 7 | 21 |
| **trained on Axon** | Axon | **193** | **55.9%** | 51%-61% | 82 | 111 |
| untrained | Python | 217 | 62.9% | 58%-68% | 100 | 117 |
| **trained on Python** (control) | Python | **229** | **66.4%** | 61%-71% | 98 | 131 |
| untrained | Rust | 138 | 40.0% | 35%-45% | 60 | 78 |

The same tasks compared in pairs (exact McNemar test; a small p means that chance alone would rarely give such a difference):

| A | B | both | only A | only B | p |
|---|---|---|---|---|---|
| trained on Axon | untrained, Axon | 19 | 174 | 3 | < 0.001 |
| trained on Axon | untrained, Rust | 112 | 81 | 26 | < 0.001 |
| trained on Axon | untrained, Python | 159 | 34 | 58 | 0.016 |
| trained on Python | untrained, Python | 188 | 41 | 29 | 0.188 |
| **trained on Axon** | **trained on Python** | 170 | 23 | 59 | < 0.001 |

## How to read it

- **Axon against the Python control** is the fairest comparison here: same model, same 30,378 tasks in the same order, same settings. Axon stays about
  10 points behind. The Python control still has the advantage of all the Python that the base model read before.
- **Axon against Rust is not a fair comparison.** The Axon model practised tasks of this kind and the Rust model did not. There is no Rust control.
- **The guide helped little** (22 to 28), at least for a model of this size.
- **Practice on Python changed little in Python** (217 to 229, p = 0.188). So most of the jump in Axon comes from learning the language, not from learning this kind of task.

## Where the trained model still fails

Of its 152 failures, 41 do not pass `check` (21 `E_TYPE`, 12 `E_SYNTAX`, 5 `E_UNBOUND`, 2 `E_ARITY`, 1 `E_SHADOW`) and 111 give a wrong value or stop with
an error at run time. The refused programs show what the model expects and Axon does not have: `abs` of a `Float`, `min` and `max` of three values, `<<` and `>>`,
sorting lists of tuples, assigning to a parameter.

Axon has no maps and no sets. That looked like the reason for the remaining gap, and it mostly is not: the untrained model uses a map or a set in 25 of its Python answers,
and on these 25 tasks the control solves 7 that the Axon model does not. The gap has 59 such tasks. But tasks whose own inputs or results are maps
were left out from the start, so these numbers say nothing about them.

## Limits

- One model with 1.5 billion parameters, one run per language, one answer per task. How much the result changes from run to run was not measured; the intervals only cover the choice of tasks.
- Short, single functions. Nothing about large programs, changes to existing code, contracts or `prove`, which are the reasons for Axon.
- Only tasks whose values have a type in Axon: 345 of the 421 in the two sets. Problems about maps, for example, are missing.
- The Axon and Rust prompts give the types of the function, the Python prompt does not.
- The base model may have seen HumanEval and MBPP before, in Python. That would favour Python.
- Some answers are remembered: 22 of the 193 solved Axon answers, and 23 of the 229 in Python, are a training program with other function names. These are mostly short standard functions.
  Without these tasks the shares are 52.9% and 64.0%.
- The training programs are a translation from Python. They show Python's habits in Axon's syntax, not how one would design a program in Axon.

## The data

The tasks and Python solutions come from OpenCodeInstruct, where language models wrote both. [py2axon.py](py2axon.py) translates a solution mechanically and keeps the result only if
it passes the tests of the original in Axon. Of 190,083 functions, 86,756 made it. What has no direct counterpart is refused, not imitated;
[results/translation.txt](results/translation.txt) counts the reasons of the first pass, which translated 82,662 (a second pass, after a fix in the translator, added 4,094). Maps are the first reason by far.

From these, 30,378 were used. Left out were 9,018 with the name of an evaluation task, 21,404 that share eight words in a row with one, 25,955 with a program that was already there, and one that was too long.

| What | Source | Licence |
|---|---|---|
| base model | `Qwen/Qwen2.5-Coder-1.5B-Instruct` | Apache-2.0 |
| training tasks | `nvidia/OpenCodeInstruct` | CC BY 4.0 |
| evaluation | `openai/openai_humaneval` | MIT |
| evaluation | `google-research-datasets/mbpp` (sanitized, test) | CC BY 4.0 |

## Do it again

`DATA` holds the three datasets, each in a folder with its name, and `BASE` the model. Training needs a GPU with about 9 GB of free memory; this run used a Radeon RX 7800 XT with PyTorch 2.9.1, transformers 5.27.1 and peft 0.22.0.
Translating and scoring run on Linux. They execute programs from the dataset and from the model, with limits but without a real sandbox.

```sh
python3 training/make_data.py select DATA > python.jsonl
python3 training/make_data.py tasks DATA > tasks.jsonl
python3 training/make_data.py translate python.jsonl axon.jsonl
python3 training/make_data.py train axon.jsonl tasks.jsonl train-axon.jsonl
python3 training/make_data.py python axon.jsonl train-axon.jsonl train-python.jsonl

python3 training/train.py BASE train-axon.jsonl lora-axon --epochs 1 --checkpoint --tokens 6000
python3 training/train.py BASE train-python.jsonl lora-python --epochs 1 --checkpoint --tokens 6000 --fence python

python3 training/evaluate.py generate BASE tasks.jsonl ft-axon.jsonl --lang axon --adapter lora-axon --batch 64
python3 training/evaluate.py generate BASE tasks.jsonl base-axon-guide.jsonl --lang axon --guide AXON_FOR_LLMS.md
python3 training/evaluate.py score tasks.jsonl ft-axon.jsonl base-axon-guide.jsonl

python3 training/report.py                                          # the tables above, from results/
python3 training/report.py --train train-axon.jsonl train-python.jsonl   # and the remembered answers
```

[results/](results/) holds the verdict for every task and condition, and the answers of both trained models and of the untrained one in Python. The trained weights (152 MB each) are not in the repository.
