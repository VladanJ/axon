#!/usr/bin/env python3
"""Plants every small mistake in the program of examples/station.axs, one at a time, and records who notices it, and what would happen if nobody did.

    python3 tools/station_mistakes.py [--jobs 8] [--only ask,cancel] [--out FILE.json]

A mistake is one change at one place of the functions that set signals and points: what `mutate` plants (other operators and numbers, negated and swapped
conditions), and two kinds that people make: another value of the same type (`West` for `East`, `In` for `Out`), and one condition of an `&&` or `||` left out.
Types, contracts and models are the judges and stay as they are.

For each one:
  noticed   by `check`, by the five tests that a programmer would write (alone: without contracts and type invariants), by `prove`, by the models
  happens   what the trains do if contracts and invariants are not there to stop it: the shortest way to a collision, a derailment or a jam
A mistake that nobody notices is compared with the program on every valid station and every argument: it is `harmless` only if there is no difference.
"""
import argparse, itertools, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A
import axon_model as M

FILE = os.path.join(ROOT, "examples", "station.axs")
PROGRAM = ["allowed", "ask", "cancel", "passed", "arrived", "left", "claims", "coming"]
PROVED = ["ask", "cancel", "passed", "arrived", "left", "quiet"]


def siblings(c):
    """The other values of its type that take no fields either."""
    return [x for x, fs in A.TYPES[A.CTORS[c]].items() if not fs and x != c]


def others(e, p):
    """(path, description, new tree) of the mistakes that `mutate` does not plant."""
    if not isinstance(e, list) or not e: return
    h = e[0]
    if isinstance(h, A.Sym) and h in A.CTORS and len(e) == 1:
        for x in siblings(h): yield p, f"{h} -> {x}", [A.Sym(x)]
        return
    if h in ("and", "or"):
        for i in range(1, len(e)):
            rest = e[:i] + e[i + 1:]
            yield p, f"without `{A.snip(e[i], 90)}`", rest if len(rest) > 2 else rest[1]
    for i in range(1, len(e)):
        if h == "match" and i > 1:  # (pattern body): only the body
            for sp, d, r in others(e[i][-1], f"{p}/{i}"): yield sp, d, e[:i] + [e[i][:-1] + [r]] + e[i + 1:]
            continue
        for sp, d, r in others(e[i], f"{p}/{i}"): yield sp, d, e[:i] + [r] + e[i + 1:]


def plan(names):
    mod = A.load_file(FILE)
    out = []
    for n in names:
        body, seen = mod.fns[n].body, {A.show(mod.fns[n].body)}
        for sp, d, new in itertools.chain(A.mutants(body, f"fn:{n}/body"), others(body, f"fn:{n}/body")):
            if A.show(new) in seen: continue
            seen.add(A.show(new)); out.append((n, sp, d, new))
    return mod, out


def with_body(mod, name, body): return A.copy_module(mod, {**mod.fns, name: A.Fn(**{**mod.fns[name].__dict__, "body": body})})


def bare(mod):
    """Without contracts; the caller takes the invariants away too."""
    return A.copy_module(mod, {n: A.Fn(**{**f.__dict__, "requires": [], "ensures": []}) for n, f in mod.fns.items()})


def plain(v):
    if isinstance(v, A.Con): return [str(v.ctor), *map(plain, v.fields)] if v.fields else str(v.ctor)
    if isinstance(v, A.Rope): v = v._flatten()
    return [plain(x) for x in v] if isinstance(v, (list, tuple)) else v


def run_model(mod, name, only=None):
    e = next(t[1] for t in mod.tests if t[0] == name)
    if only is not None: e = [x for k in range(1, len(e), 2) if str(e[k]) != ":always" or str(e[k + 1]) in only for x in e[k:k + 2]]; e = [A.Sym("model"), *e]
    show, shown = A.vshow, M.SHOWN
    A.vshow, M.SHOWN = lambda v, n=0: json.dumps(plain(v)), 10_000
    try: return M.run_model(mod, name, e)
    finally: A.vshow, M.SHOWN = show, shown


def way(r):
    """[[who, state], ...]"""
    return [[w, json.loads(s)] for w, s in (x.split(": ", 1) for x in r.get("trace", []))]


def last(r):
    w = way(r)
    return w[-1][1] if w else None


def what_happens(r):
    """In words, for a model that failed without the contracts."""
    if "stuck" in r["why"]: return "stuck"
    return "derails" if last(r)[5] else "collides"


OPS = {"+": "+", "-": "-", "*": "*", "<": "<", "<=": "<=", ">": ">", ">=": ">=", "=": "==", "!=": "!=", "and": "&&", "or": "||"}


def text(e, inner=False):
    """An expression in the notation of the source."""
    if isinstance(e, bool): return "true" if e else "false"
    if not isinstance(e, list): return str(e)
    h, a = e[0], e[1:]
    if h == "=" and len(a) == 2 and a[1] is False: return "!" + text(a[0], True)
    if h in OPS and len(a) > 1: t = f" {OPS[h]} ".join(text(x, True) for x in a); return f"({t})" if inner else t
    if h == "not": return "!" + text(a[0], True) if not (isinstance(a[0], list) and a[0][0] == "=") else (f"({t})" if inner else t) if (t := f"{text(a[0][1], True)} != {text(a[0][2], True)}") else ""
    if h == "field": return f"{text(a[0], True)}.{a[1]}"
    if h == "if": return f"if {text(a[0])} {{ {text(a[1])} }} else {{ {text(a[2])} }}"
    if h == "let": return f"let {a[0]} = {text(a[1])}; ..."
    if h == "match": return f"match {text(a[0])} {{ ... }}"
    if not a: return str(h)
    if any(A.is_kw(x) for x in a): return f"{h}(" + ", ".join(f"{str(a[i])[1:]}: {text(a[i + 1])}" for i in range(0, len(a), 2)) + ")"
    return f"{h}(" + ", ".join(map(text, a)) + ")"


def change(old, new):
    """[before, after]: the smallest expression around the change that still says what it is about."""
    here = [(old, new)]
    while True:
        a, b = here[-1]
        if not (isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and A.show(a[0]) == A.show(b[0]) if a else False): break
        d = [i for i in range(len(a)) if A.show(a[i]) != A.show(b[i])]
        if len(d) != 1 or not isinstance(a[d[0]], (list, str, int)): break
        here.append((a[d[0]], b[d[0]]))
    out = here.pop()
    while here and max(map(len, map(text, out))) < 18:
        up = here.pop()
        if isinstance(up[0], list) and up[0] and (up[0][0] in ("let", "match") or not isinstance(up[0][0], str) or isinstance(up[0][0], str) and not up[0][0][:1].isalpha() and up[0][0] not in OPS): break
        if max(map(len, map(text, up))) > 110: break
        out = up
    return [text(x) for x in out]


def example_tests(mod):
    failed = []
    for n, e, code in mod.tests:
        if M.is_model(e): continue
        try: ok = A.run_test_expr(mod, e, n)
        except (A.AxError, A.AxFail): ok = False
        if not ok: failed.append(n)
    return failed


def every_station():
    ends = [A.Con("End", [A.Con(r, []), g, A.Con(p, []), A.Con(l, [])]) for r in ("Idle", "Enter", "In", "Out") for g in (False, True) for p in ("North", "South") for l in ("Clear", "Inbound", "Outbound")]
    platforms = [A.Con("Empty", []), A.Con("Heading", [A.Con("West", [])]), A.Con("Heading", [A.Con("East", [])])]
    return [A.Con("Station", [w, e, n, s]) for w in ends for e in ends for n in platforms for s in platforms]


def differs(mod, changed, invs):
    """How a mistake that nobody noticed differs from the program: on every valid station, and with every argument that `requires` allows."""
    c = lambda x, *f: A.Con(x, list(f))
    sides = [c("West"), c("East")]
    wishes = [c("CallIn"), *(c(k, c(t)) for k in ("ToPlatform", "Depart") for t in ("North", "South"))]
    calls = {"allowed": [(a, b) for a in sides for b in wishes], "ask": [(a, b) for a in sides for b in wishes], **{n: [(a,) for a in sides] for n in ("cancel", "passed", "arrived", "left")}}
    A.INVS.clear(); A.INVS.update(invs)
    it = A.Interp(mod)
    ok = lambda s: all(it.ev(r, {f: x for (f, _), x in zip(A.TYPES[A.CTORS[k.ctor]][k.ctor], k.fields)}, "") for k in (*s.fields[:2], s) for r in invs.get(k.ctor, ()))
    valid = [s for s in every_station() if ok(s)]
    A.INVS.clear()
    old, new, n = A.Interp(bare(mod)), A.Interp(bare(changed)), 0
    for f, args in calls.items():
        fn = mod.fns[f]
        for s in valid:
            for a in args:
                if not all(old.ev(r, dict(zip([str(p) for p, _ in fn.params], [s, *a])), "") for r in fn.requires): continue
                n += 1
                x = plain(old.call(f, [s, *a]))
                try: y = plain(new.call(f, [s, *a]))
                except (A.AxError, A.AxFail) as e: y = str(e)
                if x != y: return {"fn": f, "args": [plain(s), *map(plain, a)], "was": x, "is": y}, n, len(valid)
    return None, n, len(valid)


def judge(job):
    name, at, what, body = job
    mod = A.load_file(FILE); invs = dict(A.INVS)
    m = with_body(mod, name, body)
    out = {"fn": name, "line": A.node_line(mod, at), "at": at, "what": what, "change": change(mod.fns[name].body, body), "noticed": [], "happens": None}
    ck = A.Checker(m); ck.check()
    if ck.errors: out["noticed"] = ["check"]; out["happens"] = "does not compile"; return out
    # with everything
    r = A.prove(m, PROVED)
    bad = [f["fn"] for f in r.get("functions", []) if f["status"] == "refuted"]
    open_ = [f["fn"] for f in r.get("functions", []) if f["status"] not in ("proved", "refuted")]
    if bad: out["noticed"].append("prove"); out["refuted"] = bad
    if open_: out["not_decided"] = open_
    c = run_model(m, "no_crash")
    if c["status"] == "passed": c = run_model(m, "no_jam")
    if c["status"] in ("failed", "error"): out["noticed"].append("model"); out["model"] = {"name": c["test"], "why": c.get("why"), "error": c.get("error", {}).get("code"), "steps": len(c.get("trace", [])) - 1}
    elif c["status"] != "passed": out["model"] = {"name": c["test"], "why": c.get("why")}
    # with nothing: as in a language that has neither contracts nor invariants
    A.INVS.clear(); b = bare(m)
    try:
        if example_tests(b): out["noticed"].insert(0, "tests")
        r = run_model(b, "no_crash", only=["safe"])
        if r["status"] == "failed" and r.get("trace"):
            out["happens"] = what_happens(r); out["way"] = way(r)
        elif r["status"] in ("error", "incomplete"): out["happens"] = r["status"]
        else:
            r = run_model(b, "no_jam", only=["safe"])
            if r["status"] == "failed" and r.get("trace"): out["happens"] = what_happens(r); out["way"] = way(r)
            elif r["status"] in ("error", "incomplete"): out["happens"] = r["status"]
            else: out["happens"] = "nothing in the models"
    finally: A.INVS.update(invs)
    if out["noticed"] in ([], ["tests"]) or out["happens"] == "nothing in the models":
        d, n, k = differs(mod, m, invs)
        out["compared"] = {"stations": k, "calls": n}
        if d: out["differs"] = d
        else: out["happens"] = "harmless"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--only"); ap.add_argument("--out"); ap.add_argument("--first", type=int)
    a = ap.parse_args(argv); t = time.time()
    _, jobs = plan(a.only.split(",") if a.only else PROGRAM)
    if a.first: jobs = jobs[::max(1, len(jobs) // a.first)]
    with ProcessPoolExecutor(a.jobs) as ex: rows = list(ex.map(judge, jobs))
    count = lambda k: {v: sum(r[k] == v for r in rows) for v in sorted({r[k] for r in rows})}
    real = [r for r in rows if r["happens"] != "harmless"]
    by = {w: sum(w in r["noticed"] for r in real) for w in ("check", "tests", "prove", "model")}
    missed = [r for r in real if not r["noticed"]]
    out = {"mistakes": len(rows), "harmless": len(rows) - len(real), "happens": count("happens"), "noticed_by": by,
           "noticed": len(real) - len(missed), "missed": missed, "false_alarms": [r for r in rows if r["happens"] == "harmless" and set(r["noticed"]) & {"tests", "prove", "model"}], "rows": rows}
    if a.out:
        with open(a.out, "w") as f: json.dump(out, f, indent=1); f.write("\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1)[:6000]); print(f"{time.time() - t:.0f} s", file=sys.stderr)
    return 0 if not missed else 1


if __name__ == "__main__": sys.exit(main())
