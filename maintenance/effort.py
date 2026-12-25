"""Paired comparison of effort: the same model, request and repeat in two conditions. usage: effort.py DIR (with attempts.jsonl)"""
import json, math, random, sys
rows = {(r["model"], r["task"], r["repeat"], r["lang"], r["tools"]): r for r in map(json.loads, open(sys.argv[1] + "/attempts.jsonl")) if "error" not in r}
keys = sorted({k[:3] for k in rows}); tasks = sorted({k[1] for k in keys})
WHAT = {"turns": lambda r: r["turns"], "input tokens": lambda r: r["tokens"]["prompt_tokens"], "output tokens": lambda r: r["tokens"]["completion_tokens"], "seconds": lambda r: r["secs"]}


def ratio(pairs, f):
    """The geometric mean of the ratios, with a 95% interval from resampling whole requests (attempts at one request are alike)."""
    by = {t: [math.log(f(rows[a]) / f(rows[b])) for a, b in pairs if a[1] == t and a in rows and b in rows] for t in tasks}
    mean = lambda ts: math.exp(sum(sum(by[t]) for t in ts) / max(1, sum(len(by[t]) for t in ts)))
    rnd = random.Random(1); bs = sorted(mean([rnd.choice(tasks) for _ in tasks]) for _ in range(4000))
    return f"{mean(tasks):.2f} ({bs[100]:.2f} to {bs[3899]:.2f})"


print("| Ratio of | " + " | ".join(WHAT) + " |\n|---|" + "---|" * len(WHAT))
for name, pairs in [("Axon to Rust, tools off", [((*k, "axon", "off"), (*k, "rust", "off")) for k in keys]), ("Axon to Rust, tools on", [((*k, "axon", "on"), (*k, "rust", "on")) for k in keys]),
                    ("tools on to off, Axon", [((*k, "axon", "on"), (*k, "axon", "off")) for k in keys]), ("tools on to off, Rust", [((*k, "rust", "on"), (*k, "rust", "off")) for k in keys])]:
    print(f"| {name} | " + " | ".join(ratio(pairs, f) for f in WHAT.values()) + " |")
