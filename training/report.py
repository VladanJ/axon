#!/usr/bin/env python3
"""The tables of training/README.md, from the judged answers in training/results/.

  report.py                            solved tasks per condition, paired comparisons, reasons for failures
  report.py --train AXON PYTHON        also: how many solved answers are a training program with other function names (files of make_data.py)
"""
import argparse, ast, collections, json, math, os, re

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
NAMES = ["base-axon", "base-axon-guide", "ft-axon", "base-python", "ft-python", "base-rust"]
PAIRS = [("ft-axon", "base-axon"), ("ft-axon", "base-rust"), ("ft-axon", "base-python"), ("ft-python", "base-python"), ("ft-axon", "ft-python")]


def wilson(k, n, z=1.96):
    p, d = k / n, 1 + z * z / n; m, h = (p + z * z / 2 / n) / d, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return f"{m - h:.0%}-{m + h:.0%}"


def mcnemar(b, c):
    """Exact two-sided p for: which of the two solves a task that only one of them solves is a coin toss."""
    return min(1, 2 * sum(math.comb(b + c, i) for i in range(min(b, c) + 1)) / 2 ** (b + c)) if b + c else 1


def shape(answer):
    """The program without its fence, with its functions called f0, f1, ... and white space made equal."""
    m = re.search(r"```\w*\n(.*?)```", answer, re.S); s = re.sub(r"\s+", " ", m[1] if m else answer).strip()
    for i, n in enumerate(dict.fromkeys(re.findall(r"\b(?:fn|def) (\w+)", s))): s = re.sub(rf"\b{n}\b", f"f{i}", s)
    return s


def collects(answer):
    """Does this Python program use a map or a set?"""
    m = re.search(r"```\w*\n(.*?)```", answer, re.S)
    try: tree = ast.parse(m[1] if m else answer)
    except SyntaxError: return False
    return any(isinstance(n, (ast.Dict, ast.DictComp, ast.Set, ast.SetComp)) or isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id in ("dict", "Counter", "defaultdict", "set", "frozenset") for n in ast.walk(tree))


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--train", nargs=2); a = ap.parse_args()
S = {n: json.load(open(f"{R}/{n}.score.json")) for n in NAMES}; ids = set(S[NAMES[0]])
assert all(set(s) == ids for s in S.values())
n = len(ids); print(f"{n} tasks\n\n| condition | solved | share | 95% interval | HumanEval | MBPP |\n|---|---|---|---|---|---|")
for c, s in S.items():
    k = [i for i in ids if s[i][0]]; h = sum(i.startswith("HumanEval") for i in k); print(f"| {c} | {len(k)} | {len(k) / n:.1%} | {wilson(len(k), n)} | {h} | {len(k) - h} |")
print("\n| A | B | both | only A | only B | p |\n|---|---|---|---|---|---|")
for x, y in PAIRS:
    both, b, c = (sum((S[x][i][0], S[y][i][0]) == w for i in ids) for w in ((True, True), (True, False), (False, True))); p = mcnemar(b, c)
    print(f"| {x} | {y} | {both} | {b} | {c} | {'< 0.001' if p < 0.001 else f'{p:.3f}'} |")
print()
for c, s in S.items(): print(f"{c}: failures", dict(collections.Counter(w for ok, w in s.values() if not ok).most_common()))
A = {c: {r["id"]: r["answer"] for r in map(json.loads, open(f"{R}/{c}.jsonl", encoding="utf-8"))} for c in ("ft-axon", "ft-python", "base-python")}
g = [i for i in ids if collects(A["base-python"][i])]; ax, py = S["ft-axon"], S["ft-python"]
print(f"\nthe untrained model uses a map or a set in {len(g)} of its Python answers; of these tasks, only the Python control solves", sum(py[i][0] and not ax[i][0] for i in g), "and only the Axon model", sum(ax[i][0] and not py[i][0] for i in g))
for c, path in zip(("ft-axon", "ft-python"), a.train or ()):
    known = {shape(json.loads(l)["answer"]) for l in open(path, encoding="utf-8")}
    same = [i for i in ids if S[c][i][0] and shape(A[c][i]) in known]; k = sum(ok for ok, _ in S[c].values())
    print(f"{c}: {len(same)} of {k} solved answers are a training program apart from function names; without these tasks {(k - len(same)) / (n - len(same)):.1%}")
