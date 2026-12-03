#!/usr/bin/env python3
"""Summarize a benchmark run: hidden-test scores + attempt logs + self-reported status.

usage: analyze.py WORKSPACE_ROOT SCORES.json HIDDEN.json > RESULTS.md
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib
T = importlib.import_module(os.environ.get("BENCH_TASKS", "tasks"))  # task set: tasks (round 1) or tasks2


def tokens(text):
    """Language-neutral size: identifiers/numbers/strings as one token each, plus punctuation."""
    text = re.sub(r";[^\n]*|//[^\n]*", "", text)  # comments
    return len(re.findall(r'"(?:\\.|[^"\\])*"|[A-Za-z_][\w\-]*|\d+|[^\s\w]', text))


def split_tests(lang, text):
    """(implementation, tests) parts of a solution file."""
    if lang == "axon-s":  # top-level items start in column 0
        items, cur = [], []
        for line in re.sub(r"//[^\n]*", "", text).split("\n"):
            if re.match(r"(fn|type|test|module)\b", line) and cur: items.append("\n".join(cur)); cur = []
            cur.append(line)
        if cur: items.append("\n".join(cur))
        return ("\n".join(i for i in items if not i.startswith("test")),
                "\n".join(i for i in items if i.startswith("test")))
    if lang == "axon":
        forms, depth, start, impl, tests = [], 0, None, [], []
        for i, ch in enumerate(re.sub(r";[^\n]*", "", text)):
            if ch == "(":
                if depth == 0: start = i
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0: forms.append(re.sub(r";[^\n]*", "", text)[start:i + 1])
        for f in forms: (tests if f.startswith("(test") else impl).append(f)
        return "\n".join(impl), "\n".join(tests)
    m = re.search(r"#\[cfg\(test\)\]", text)
    return (text[:m.start()], text[m.start():]) if m else (text, "")


def main():
    root, scores, hidden = sys.argv[1], json.load(open(sys.argv[2])), json.load(open(sys.argv[3]))
    names = [t["name"] for t in T.TASKS]
    rows, per_task = {}, {}
    for ws in sorted(scores):
        wsdir = os.path.join(root, ws)
        lang = "axon" if ws.startswith("axon") else "rust"
        attempts = [json.loads(l) for l in open(os.path.join(wsdir, "attempts.jsonl")) if l.strip()]
        try: status = json.load(open(os.path.join(wsdir, "status.json")))
        except (OSError, json.JSONDecodeError): status = {}
        full = passed = total = 0
        overconf = []
        impl_tok = test_tok = 0
        for n in names:
            r = scores[ws][n]
            p, tot = r.get("passed", 0), len(hidden[n])  # missing / non-compiling count as 0 passed
            passed += p; total += tot
            ok = r.get("status") == "ok" and p == tot
            full += ok
            st = status.get(n, {})
            conf = st.get("confidence")
            if conf is not None and conf >= 0.9 and not ok: overconf.append(n)
            surface = ws in ("axon-s", "axon-llm")
            path = os.path.join(wsdir, "solutions", n + (".axs" if surface else ".ax")) if lang == "axon" else \
                os.path.join(wsdir, "solutions", n, "src", "lib.rs")
            it = tt = 0
            if os.path.exists(path):
                impl, tests = split_tests("axon-s" if surface else lang, open(path).read())
                it, tt = tokens(impl), tokens(tests)
            impl_tok += it; test_tok += tt
            na = [a for a in attempts if a["task"] == n]
            per_task.setdefault(n, {})[ws] = dict(status=r.get("status"), passed=p, total=tot, attempts=len(na),
                                                  failed_attempts=sum(not a["ok"] for a in na), conf=conf,
                                                  impl_tokens=it, test_tokens=tt)
        ts = [a["ts"] for a in attempts]
        rows[ws] = dict(full=full, passed=passed, total=total, attempts=len(attempts),
                        failed_attempts=sum(not a["ok"] for a in attempts),
                        tool_secs=round(sum(a["secs"] for a in attempts)),
                        span_min=round((max(ts) - min(ts)) / 60, 1) if ts else 0,
                        overconfident=overconf, impl_tokens=impl_tok, test_tokens=test_tok,
                        kinds={k: sum(a["kind"] == k for a in attempts) for k in sorted({a["kind"] for a in attempts})})
    out = ["| Contender | Tasks fully correct | Hidden cases passed | Tool runs (failed) | Active time | "
           "Impl tokens | Test tokens | Overconfident (≥0.9, wrong) |", "|---|---|---|---|---|---|---|---|"]
    for ws, r in rows.items():
        out.append(f"| {ws} | {r['full']}/{len(names)} | {r['passed']}/{r['total']} ({r['passed'] / max(1, r['total']):.1%}) | "
                   f"{r['attempts']} ({r['failed_attempts']}) | {r['span_min']} min | {r['impl_tokens']} | "
                   f"{r['test_tokens']} | {', '.join(r['overconfident']) or 'none'} |")
    out += ["", "Tool runs by kind: " + "; ".join(f"{ws}: {r['kinds']}" for ws, r in rows.items()), "",
            "| Task | " + " | ".join(rows) + " |", "|---|" + "---|" * len(rows)]
    for n in names:
        cells = []
        for ws in rows:
            c = per_task[n][ws]
            res = f"{c['passed']}/{c['total']}" if c["status"] == "ok" else c["status"]
            cells.append(f"{res}, {c['attempts']} runs, conf {c['conf']}")
        out.append(f"| {n} | " + " | ".join(cells) + " |")
    print("\n".join(out))
    json.dump({"summary": rows, "per_task": per_task}, open(sys.argv[2].replace(".json", "_analysis.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
