#!/usr/bin/env python3
"""The same program in one file and cut into random modules means the same (v0.101).

A program is cut into 2 to 6 modules that import only what they need, in a random order. Splitting must change nothing: the
program loads, every function keeps its content hash (SPEC 2.1), the same warnings appear, and every unit test and property test
has the same outcome. The two module bugs fixed in v0.99 lived for 34 versions because programs of several files were hardly tested.

usage: python3 tools/check_split.py [--rounds N] [--seed S] [--only NAME] [--keep DIR] [--cargo N] [--random N]
       --random N: also cut N random programs of check_programs. --cargo N: also compile N of the cut programs and run their tests in Rust       exit 0 iff everything holds
"""
import argparse, collections, concurrent.futures as cf, glob, json, os, random, re, shutil, subprocess, sys, tempfile, traceback

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A, axon_surface as S

TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|[A-Za-z_]\w*')


class Skip(Exception): pass


def items(src):
    """[(kind, name, text, names it declares)] of a program without imports, and the names that are also those of local variables."""
    S.reset_lines(); S.DECL.clear(); S.PARENT.clear(); S.PARENT[0] = None; S.ERRS.clear(); S.NOTES.clear()
    its = S.Parser(src).program()
    if S.ERRS: raise Skip("syntax errors")
    if any(it[0] not in ("fn", "type", "test", "module") for it in its): raise Skip("imports, externs or module-wide assumptions")
    its = [it for it in its if it[0] != "module"]
    lines = src.split("\n"); starts = [it[6] if it[0] == "fn" else it[3] for it in its]
    if starts != sorted(set(starts)): raise Skip("two definitions on one line")
    local = {k[1] for k in S.DECL} | {p for it in its if it[0] == "fn" for p, _ in it[2]}
    out = []
    for it, a, b in zip(its, starts, starts[1:] + [len(lines) + 1]):
        text = re.sub(r"^\s*module\s+\S+", "", "\n".join(lines[a - 1:b - 1]), flags=re.M).rstrip()
        out.append((it[0], it[1], text, {it[1]} | {c for c, _ in it[2]} if it[0] == "type" else {it[1]} if it[0] == "fn" else set()))
    names = [n for *_, ns in out for n in ns]
    if any(k == "test" and " replay " in t.split(":")[0] for k, _, t, _ in out): raise Skip("a test replays a recording")
    return out, set(names) & local  # which of the two a name means is for the checker to say, so its uses stay in one module (skipped until v0.102)


def references(text, names):
    """(start, name, called like a method) of every use of one of `names`."""
    for m in TOKEN.finditer(text):
        n = m.group(0)
        if n not in names: continue
        before, after = text[:m.start()].rstrip(), text[m.end():].lstrip()
        if re.search(r"\b(fn|type|test)$", before): continue  # the declaration itself
        if after.startswith(":"): continue  # a label
        dot = before.endswith(".") and not before.endswith("..")
        if dot and not after.startswith("("): continue  # a field
        yield m.start(), n, dot


def cut(its, both, rnd):
    """{module: source}; the module `main` has the tests, or some of them, and imports what they need."""
    owner = {n: i for i, (*_, ns) in enumerate(its) for n in ns}
    group = list(range(len(its)))

    def find(i):
        while group[i] != i: i = group[i]
        return i
    uses = [set() for _ in its]
    for i, (_, _, text, _) in enumerate(its):
        for _, n, dot in references(text, owner):
            uses[i].add(owner[n])
            if dot or n in both: group[find(i)] = find(owner[n])  # x.f(): only for functions of the same module
    while True:  # what depends on each other stays together
        deps = collections.defaultdict(set)
        for i, us in enumerate(uses): deps[find(i)] |= {find(u) for u in us} - {find(i)}
        order, state = [], {}

        def visit(g, path):
            if state.get(g) == 2: return None
            if g in path: return path[path.index(g):]
            for d in rnd.sample(sorted(deps[g]), len(deps[g])):
                c = visit(d, path + [g])
                if c: return c
            state[g] = 2; order.append(g); return None
        gs = sorted({find(i) for i in range(len(its))}); rnd.shuffle(gs)
        cycle = next((c for g in gs if (c := visit(g, []))), None)
        if not cycle: break
        for g in cycle[1:]: group[find(g)] = find(cycle[0])
    k = min(len(order), rnd.randint(2, 6))
    bounds = sorted(rnd.sample(range(1, len(order)), k - 1)) if len(order) > 1 else []
    mods = [order[a:b] for a, b in zip([0, *bounds], [*bounds, len(order)])]
    names = rnd.sample(["zeta", "alpha", "mid", "base", "util", "kappa", "beta"], len(mods)); names[-1] = "main"
    taken = {n for *_, ns in its for n in ns} | {n for n in S.DECL}
    names = [n + "_m" if n != "main" else n for n in names]
    where = {find_i: names[m] for m, gs in enumerate(mods) for find_i in gs}
    src = {}
    for m in names:
        mine, body, needs = [i for i in range(len(its)) if where[find(i)] == m], [], set()
        rnd.shuffle(mine)
        for i in mine:
            kind, _, text, _ = its[i]; new, at = [], 0
            for pos, n, _ in references(text, owner):
                other = where[find(owner[n])]
                if other != m: new.append(text[at:pos] + other + "."); at = pos; needs.add(other)
            text = "".join(new) + text[at:]
            body.append("pub " + text if kind in ("fn", "type") and not text.startswith("pub ") else text)
        imports = sorted(needs); rnd.shuffle(imports)
        src[m] = "\n".join([f"module {m}"] + [f"import {x}" for x in imports]) + "\n\n" + "\n\n".join(body) + "\n"
    return src


def plain(x, prefixes):
    """Without module prefixes, lines, files and times."""
    if isinstance(x, dict):  # a spelling hint compares whole names, so it depends on the modules
        return {k: plain(v, prefixes) for k, v in x.items() if k not in ("line", "file", "secs", "module") and not (k == "fix" and str(v).startswith("did you mean"))}
    if isinstance(x, list): return [plain(v, prefixes) for v in x]
    return re.sub(r"\bat line \d+", "at line N", re.sub(prefixes, "", x)) if isinstance(x, str) else x


def meaning(path, cases):
    """Everything about a program that must not depend on its modules."""
    mod = A.load_file(path)
    pre = r"\b(?:" + "|".join(sorted(map(re.escape, (m for m in mod.modules if m)), key=len, reverse=True) or ["\\0"]) + r")[.:]"
    ck = A.Checker(mod); good = ck.check(); hs = A.Hasher(mod)
    out = {"functions": {plain(f, pre): (hs.h(f) if f in good else "bad") for f in mod.fns},
           "errors": sorted(json.dumps(plain(e, pre), sort_keys=True, ensure_ascii=False) for e in ck.errors),
           "warnings": sorted(json.dumps(plain(w, pre), sort_keys=True, ensure_ascii=False) for w in ck.warnings)}
    if not ck.errors:
        out["tests"] = {plain(n, pre): plain(A.run_unit_test(mod, n, e, c), pre) for n, e, c in mod.tests}
        out["properties"] = {plain(f, pre): outcome(plain(A.prop_test(mod, mod.fns[f], cases, quiet=True), pre)) for f in mod.fns}
    return out


def outcome(p):
    """A counterexample is shrunk for a limited time, so how small it gets depends on the clock; where it fails does not."""
    if p.get("status") != "counterexample": return p
    return {"fn": p["fn"], "status": "counterexample", "code": p["error"].get("code"), "path": p["error"].get("path")}


def slow(p): return re.search(r"W_SLOW|ran out of time", json.dumps(p))  # depends on the clock


def compare(a, b):
    for part in a:
        if a[part] == b.get(part): continue
        if isinstance(a[part], dict):
            for k in sorted(set(a[part]) | set(b.get(part) or {})):
                x, y = a[part].get(k), (b.get(part) or {}).get(k)
                if x != y and not (slow(x) or slow(y)): return f"{part}: {k}: {json.dumps(x, ensure_ascii=False)[:300]} became {json.dumps(y, ensure_ascii=False)[:300]}"
        else: return f"{part}: {json.dumps(sorted(set(a[part]) ^ set(b.get(part) or [])), ensure_ascii=False)[:600]}"
    return None


def job(args):
    path, rounds, seed, keep, cases = args
    name, res = os.path.relpath(path, HERE), {"cuts": 0, "bad": [], "skipped": None, "modules": 0}
    try:
        src = open(path).read(); its, both = items(src)
        if len(its) < 3: raise Skip("too small")
        with tempfile.TemporaryDirectory() as d:
            one = os.path.join(d, "main.axs"); open(one, "w").write(src); whole = meaning(one, cases)
        for r in range(rounds):
            files = cut(its, both, random.Random(f"{seed} {name} {r}")); d = os.path.join(keep, name.replace("/", "_")[:-4] + f"-{r}")
            os.makedirs(d, exist_ok=True)
            for m, s in files.items(): open(os.path.join(d, m + ".axs"), "w").write(s)
            res["cuts"] += 1; res["modules"] += len(files)
            unused = set(files) - {"main"}  # modules that main does not reach are not loaded: import them there
            text = files["main"]; missing = [m for m in unused if not re.search(rf"^import {m}$", text, re.M)]
            random.Random(r).shuffle(missing)
            open(os.path.join(d, "main.axs"), "w").write(text.replace("module main\n", "module main\n" + "".join(f"import {m}\n" for m in missing), 1))
            try: diff = compare(whole, meaning(os.path.join(d, "main.axs"), cases))
            except A.AxError as e: diff = f"does not load: {e.d.get('code')}: {e.d.get('message')}"
            except Exception: diff = "crash: " + traceback.format_exc()[-500:]  # noqa: BLE001
            if diff: res["bad"].append({"case": f"{name} round {r}", "dir": d, "got": diff})
    except Skip as e: res["skipped"] = str(e)
    except A.AxError as e: res["skipped"] = f"does not load in one file: {e.d.get('code')}"
    return name, res


def cargo(args):
    """The compiled program passes its tests, if the uncut one does. None: nothing to say."""
    path, d = args
    for f in (path, os.path.join(d, "main.axs")):
        with tempfile.TemporaryDirectory() as t:
            p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "rust", f, os.path.join(t, "c")], capture_output=True, text=True, timeout=120)
            ok, said = p.returncode == 0, p.stdout + p.stderr
            if ok:
                p = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=os.path.join(t, "c"), capture_output=True, text=True, timeout=300)
                ok, said = p.returncode == 0, p.stdout + p.stderr
        if not ok: return None if f == path else {"case": f"cargo test: {os.path.relpath(path, HERE)}", "dir": d, "got": said[-900:]}
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=6); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--only"); ap.add_argument("--keep")
    ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--cases", type=int, default=30); ap.add_argument("--cargo", type=int, default=0); ap.add_argument("--random", type=int, default=0)
    a = ap.parse_args(); keep = a.keep or tempfile.mkdtemp(prefix="axon-split-"); os.makedirs(keep, exist_ok=True)
    fs = sorted(f for f in glob.glob(os.path.join(HERE, "examples/**/*.axs"), recursive=True) if not a.only or a.only in f)
    fs = [f for f in fs if os.path.getsize(f) < 40000 and "prove_soundness" not in f]  # the largest one, and one full of endless recursion, take minutes
    if a.random:  # v0.105: programs of check_programs, which mix everything
        import check_programs as P
        for i in range(a.random):
            fs.append(os.path.join(keep, f"r{i}.axs")); fns, tests = P.program(a.seed * 1000 + i)
            with open(fs[-1], "w") as fh: fh.write(f"module r{i}\n\n{P.HEAD}\n{fns}\n{tests}\n")
    with cf.ProcessPoolExecutor(a.jobs) as ex: res = dict(ex.map(job, [(f, a.rounds, a.seed, keep, a.cases) for f in fs]))
    compiled = []
    if a.cargo and shutil.which("cargo"):
        pick = [(os.path.join(HERE, n), os.path.join(keep, n.replace("/", "_")[:-4] + "-0")) for n, r in res.items() if r["cuts"] and not r["bad"]]
        random.Random(a.seed).shuffle(pick)
        with cf.ThreadPoolExecutor(a.jobs) as ex: compiled = [c for c in ex.map(cargo, pick[:a.cargo]) if c]
    bad = [b for r in res.values() for b in r["bad"]] + [c for c in compiled if c is not True]; done = [n for n, r in res.items() if r["cuts"]]
    skipped = collections.Counter(r["skipped"] for r in res.values() if r["skipped"])
    if not a.keep and not bad: shutil.rmtree(keep, ignore_errors=True)  # after a failure they stay, to look at
    print(json.dumps({"summary": (f"FAIL: {len(bad)} of " if bad else "OK: ") + f"{sum(r['cuts'] for r in res.values())} cuts of {len(done)} programs into modules"
                      + (" changed something" if bad else " keep every hash, warning and test outcome") + (f"; {len(compiled)} compiled" if compiled else ""), "ok": not bad and bool(done), "failures": bad[:40],
                      "skipped": dict(skipped)}, indent=1, ensure_ascii=False))
    return 0 if not bad and done else 1


if __name__ == "__main__":
    sys.exit(main())
