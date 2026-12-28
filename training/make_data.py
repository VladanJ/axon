#!/usr/bin/env python3
"""Training and evaluation files from public datasets, for training/train.py and training/evaluate.py.

  make_data.py select DATA > python.jsonl          plain Python functions with tests from OpenCodeInstruct (needs pandas)
  make_data.py tasks DATA > tasks.jsonl            evaluation: every HumanEval and MBPP (sanitized, test) problem whose values have a type in Axon (needs pandas)
  make_data.py translate python.jsonl axon.jsonl   with py2axon.py (Linux; all cores but a few)
  make_data.py train axon.jsonl tasks.jsonl OUT    prompts and answers, without anything that looks like an evaluation task
  make_data.py python axon.jsonl OUT OUT2          the control: the same tasks, answered in Python

Sources: nvidia/OpenCodeInstruct (CC BY 4.0), google-research-datasets/mbpp (CC BY 4.0), openai/openai_humaneval (MIT). The tasks and
Python solutions of OpenCodeInstruct were written by language models (its dataset card says so). The Axon programs are a mechanical translation of those
solutions, and only those that pass the same tests are kept.
"""
import ast, collections, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import py2axon as X

ASK = "Write a function in Axon.\n\n{text}\n\nSignature: {head}"


def dump(rows): [print(json.dumps(r, ensure_ascii=False)) for r in rows]


def select(data):
    import glob, pandas as pd
    for f in sorted(glob.glob(os.path.join(data, "OpenCodeInstruct", "data", "*.parquet"))):
        for r in pd.read_parquet(f).itertuples():
            m = re.search(r"```python\n(.*?)```", r.output, re.S)
            if not m or re.search(r"^\s*(import|from|class|async|global|try|with|yield|del) ?\b|\bdict\(|\bset\(|input\(|open\(", m[1], re.M): continue
            yield {"id": "oci:" + r.id, "text": r.input, "code": m[1], "tests": json.loads(r.unit_tests)}


def axon_name(n): return X.Prog.fn_name(None, n)


def task(id, text, name, tests):
    """An evaluation task, if its values have types in Axon and there are at least two tests."""
    if len(tests) < 2 or len({len(a) for a, _ in tests}) != 1: return None
    ts, r = ["?"] * len(tests[0][0]), "?"
    try:
        for a, w in tests: ts, r = [X.join(t, X.typ(v)) for t, v in zip(ts, a)], X.join(r, X.typ(w))
        n = axon_name(name)
        return {"id": id, "text": text, "name": n, "py_name": name, "params": ts, "ret": r, "tests": tests, "types": [X.show_type(t) for t in ts], "ret_type": X.show_type(r)}
    except X.No: return None


def tasks(data):
    import glob, pandas as pd
    read = lambda p: pd.read_parquet(glob.glob(os.path.join(data, p))[0])
    for r in read("openai_humaneval/openai_humaneval/test*.parquet").itertuples():
        tests, tree = [], ast.parse(r.test)
        for n in ast.walk(tree):
            if isinstance(n, ast.Assert):
                t = X.read_test(ast.unparse(ast.Assert(test=n.test, msg=None)), "candidate")
                if t: tests.append((t[1], t[2]))
        head = re.search(r"def %s\((.*?)\)" % r.entry_point, r.prompt, re.S)
        doc = ast.get_docstring(next(n for n in ast.parse(r.prompt + "    pass").body if isinstance(n, ast.FunctionDef) and n.name == r.entry_point)) or ""
        t = task(r.task_id, doc, r.entry_point, tests)
        if t:
            t["args"] = [re.split(r"[:=]", a)[0].strip() for a in re.split(r",(?![^\[]*\])", head[1])]; yield t
    for r in read("mbpp/sanitized/test*.parquet").itertuples():
        got = [t for t in (X.read_test(s, None) for s in r.test_list) if t]
        if len({t[0] for t in got}) != 1: continue
        t = task(f"MBPP/{r.task_id}", r.prompt, got[0][0], [(a, w) for _, a, w in got])
        node = next((n for n in ast.parse(r.code).body if isinstance(n, ast.FunctionDef) and got and n.name == got[0][0]), None)
        if t and node and len(node.args.args) == len(t["params"]): t["args"] = [a.arg for a in node.args.args]; yield t


def add_head(t):
    names = [re.sub(r"^_+", "", a).lower() or "x" for a in t["args"]]
    names = [n + "_" if n in X.RESERVED else n for n in names]
    t["head"] = f"pub fn {t['name']}({', '.join(f'{n}: {y}' for n, y in zip(names, t['types']))}) -> {t['ret_type']}"
    return t


def words(s): return re.findall(r"[a-z0-9_]+", s.lower())


def clean(text):
    """The problem without the parts that only make sense for Python."""
    text = re.sub(r"```(python|text|plaintext)?", "```", text).replace("Python function", "function").replace("in Python", "").replace("Python", "")
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"  +", " ", text)).strip()


def train(rows, evals, seed=1):
    names = {n.lower() for t in evals for n in (t["py_name"], t["name"])}
    grams = lambda s: {tuple(w[i:i + 8]) for w in [words(s)] for i in range(len(w) - 7)}
    known, seen, left = set().union(*(grams(t["text"]) for t in evals)), set(), collections.Counter()
    random.Random(seed).shuffle(rows)
    for r in rows:
        key = re.sub(r"\s+", " ", r["axon"])
        if {r["py_name"].lower(), r["name"].lower()} & names: left["same name as a task"] += 1; continue
        if grams(r["text"]) & known: left["shares 8 words in a row with a task"] += 1; continue
        if key in seen: left["same program"] += 1; continue
        if len(r["axon"]) > 2600 or len(r["text"]) > 3500: left["long"] += 1; continue
        seen.add(key); left["kept"] += 1
        yield {"id": r["id"], "prompt": ASK.format(text=clean(r["text"]), head=r["head"]), "answer": r["axon"].strip()}
    print(dict(left), file=sys.stderr)


def python(rows, chosen):
    """The control: the tasks of `chosen` in the same order, answered with the Python programs that the Axon ones were translated from."""
    import ast, evaluate as E
    rows = {r["id"]: r for r in rows}
    for c in chosen:
        r = rows[c["id"]]; f = [x for x in ast.parse(r["python"]).body if isinstance(x, ast.FunctionDef) and x.name == r["py_name"]][-1]
        yield {"id": r["id"], "prompt": E.prompt({**r, "args": [a.arg for a in f.args.args]}, "python", ""), "answer": r["python"].strip()}


def one(r):
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    try: return {"id": r["id"], "text": r["text"], **X.translate(r["code"], r["tests"])}
    except X.No as e: return re.sub(r"\(.*", "", str(e))[:60]
    except (TimeoutError, MemoryError, RecursionError) as e: return type(e).__name__
    except Exception as e: return "error in the translator: " + type(e).__name__


if __name__ == "__main__":
    a, read = sys.argv, lambda p: [json.loads(l) for l in open(p, encoding="utf-8")]
    if sys.platform == "win32": sys.stdout.reconfigure(encoding="utf-8")
    if a[1] == "select": dump(select(a[2]))
    elif a[1] == "tasks": dump(add_head(t) for t in tasks(a[2]))
    elif a[1] == "translate":
        import multiprocessing as mp
        why = collections.Counter()
        with mp.Pool(max(1, os.cpu_count() - 6), maxtasksperchild=100) as pool, open(a[3], "w", encoding="utf-8") as f:
            for r in pool.imap_unordered(one, read(a[2]), chunksize=10):
                why["translated" if isinstance(r, dict) else r] += 1
                if isinstance(r, dict): f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for k, n in why.most_common(40): print(f"{n:6} {k}")
    elif a[1] == "train": open(a[4], "w", encoding="utf-8").writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in train(read(a[2]), read(a[3])))
    elif a[1] == "python": open(a[4], "w", encoding="utf-8").writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in python(read(a[2]), read(a[3])))
