#!/usr/bin/env python3
"""Regression suite for `axon.py diff` and `axon.py mutate`.

1. Planted edits: small modules with one edit each and the report it must produce, including edits that
   must NOT be reported (a rename, a moved line, an equivalent rewrite).
2. Negative control: every example compared with itself reports no change.
3. Recall: mutants of example functions that a unit test kills are certainly behaviour changes; `diff`
   must find at least RECALL of them without seeing which test failed.
4. `mutate` runs on a module with unit tests (it ended in E_INTERNAL from v0.73 to v0.91).

usage: python3 tools/check_diff.py [--quick]      exit 0 iff everything holds
"""
import json, multiprocessing, os, signal, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import axon as A  # noqa: E402
import axon_diff as D  # noqa: E402

RECALL = 0.95
SHARDS = 5

BASE = '''type Shape = Circle(r: Int) | Rect(w: Int, h: Int)
fn qty(s: Str) -> Option<Int> {
    match parse_int(s) { Some(n) => if n >= 0 && n <= 100 { Some(n) } else { None }, None => None }
}
fn total(xs: List<Str>) -> Int
requires xs.len() <= 50
ensures result >= 0
{
    var t = 0
    for x in xs { t = t + unwrap_or(qty(x), 0) }
    t
}
fn clamp(x: Int, lo: Int, hi: Int) -> Int
requires lo <= hi
ensures result >= lo && result <= hi
domain x in -10..10
{ if x < lo { lo } else if x > hi { hi } else { x } }
fn area(s: Shape) -> Int { match s { Circle(r) => r, Rect(w, h) => w - h } }
fn first<T>(xs: List<T>) -> Option<T> { if xs.len() == 0 { None } else { Some(xs[0]) } }
fn hello(n: Int) -> Unit
effects io
{ print("n=" + show(n)) }
fn half(n: Int) -> Int
effects fail
{ if n % 2 != 0 { fail("odd") } n / 2 }
test q: qty("5") == Some(5)
test c: clamp(5, 1, 3) == 3
'''
CH, NO = "changed", "no_difference_found"
# name -> (old text, new text, {fn: status}, expected spec_review substrings)
EDITS = {
    "boundary in a parsed string": ("n <= 100", "n < 100", {"qty": CH, "total": CH}, []),
    "swapped branches": ("{ lo } else if x > hi { hi }", "{ hi } else if x > hi { lo }", {"clamp": CH}, []),
    "sum type case": ("w - h", "h - w", {"area": CH}, []),
    "generic function": ("Some(xs[0])", "Some(xs[xs.len() - 1])", {"first": CH}, []),
    "printed text": ('"n="', '"n: "', {"hello": CH}, []),
    "failure to value": ('fail("odd")', 'return 0', {"half": CH}, []),
    "equivalent rewrite": ("if x < lo { lo }", "if lo > x { lo }", {"clamp": NO}, []),
    "renamed local": ("for x in xs { t = t + unwrap_or(qty(x), 0) }", "for y in xs { t = t + unwrap_or(qty(y), 0) }", {}, []),
    "ensures dropped": ("ensures result >= lo && result <= hi", "ensures result >= lo", {"clamp": NO},
                        ["ensures of 'clamp': weakened"]),
    "ensures added": ("ensures result >= 0\n", "ensures result >= 0 && result <= 5000\n", {"total": NO}, []),
    "requires narrowed": ("xs.len() <= 50", "xs.len() <= 3", {"total": NO}, ["requires of 'total': narrowed"]),
    "requires dropped": ("requires xs.len() <= 50\n", "", {"total": NO}, []),
    "test removed": ("test c: clamp(5, 1, 3) == 3\n", "", {}, ["test 'c' removed"]),
    "expected value edited": ("clamp(5, 1, 3) == 3", "clamp(5, 1, 3) == 5", {}, ["test 'c' changed"]),
    "domain narrowed": ("domain x in -10..10", "domain x in 0..1", {}, ["domain of 'clamp' narrowed"]),
    "function renamed": ("fn area(", "fn surface(", {}, []),
    "field type changed": ("Circle(r: Int)", "Circle(r: Int, tag: Int)", None, []),
}


def planted():
    bad = []
    with tempfile.TemporaryDirectory() as d:
        old, new = os.path.join(d, "old.axs"), os.path.join(d, "new.axs")
        with open(old, "w") as fh: fh.write(BASE)
        for name, (a, b, want, spec) in EDITS.items():
            assert BASE.count(a) == 1, name
            text = BASE.replace(a, b)
            if name == "field type changed": text = text.replace("Circle(r) =>", "Circle(r, tag) =>")
            with open(new, "w") as fh: fh.write(text)
            r = D.diff(old, new)
            got = {f["fn"]: f["status"] for f in r.get("functions", [])}
            review = r.get("spec_review", [])
            if name == "field type changed":
                ok = got == {"area": "not_compared"}
            else:
                ok = got == want and len(review) == len(spec) and all(
                    any(x.startswith(s) for x in review) for s in spec)
            if name == "function renamed": ok = ok and r.get("renamed") == [{"old": "area", "new": "surface"}]
            if name == "boundary in a parsed string":
                q = r["functions"][0]
                ok = ok and q["input"] == {"s": '"100"'} and q["old"] == "(Some 100)" and q["new"] == "(None)"
            if spec:  # the gate form must fail exactly on the edits that need a review
                ok = ok and not D.diff(old, new, spec_gate=True)["ok"]
            if not ok: bad.append({"edit": name, "functions": got, "spec_review": review})
    return bad


def same():
    bad = []
    for p in sorted(os.listdir("examples")):
        if not p.endswith((".ax", ".axs")): continue
        r = D.diff("examples/" + p, "examples/" + p)
        if not r["summary"].removeprefix("FAIL: ").removeprefix("OK: ").startswith("no semantic change"): bad.append({"file": p, "summary": r["summary"]})
    return bad


def recall(files, per_fn):
    """Up to `per_fn` mutants of every function, as independent tasks on up to 12 cores."""
    tasks = [(p, n, per_fn // SHARDS, k) for p in files for n in A.load_file(p).fns for k in range(SHARDS)]
    with multiprocessing.get_context("fork").Pool(min(12, os.cpu_count() or 1)) as pool:
        parts = pool.starmap(recall_fn, tasks, chunksize=1)
    return sum(p[0] for p in parts), sum(p[1] for p in parts), [m for p in parts for m in p[2]]


def recall_fn(path, only, per_fn, shard):
    found = total = 0
    missed = []
    old_handler = signal.signal(signal.SIGALRM, A._alarm)
    try:
        w0 = D.World(path)
        tests = [(n, e, c) for n, e, c in w0.mod.tests]
        name, fn = only, w0.mod.fns[only]
        if name not in w0.good or fn.effects & {"io", "ffi"}: return 0, 0, []
        w0.use()
        n = 0
        for i, (_, desc, body) in enumerate(A.mutants(fn.body, f"fn:{name}/body")):
            if n >= per_fn: break
            if i % SHARDS != shard: continue
            edit = lambda m, name=name, body=body: A.copy_module(
                m, {**m.fns, name: A.Fn(**{**m.fns[name].__dict__, "body": body})})
            # the mutant shares the old version's module: same tables, another function table
            w1 = object.__new__(D.World)
            w1.mod, w1.tables = edit(w0.mod), w0.tables
            ck = A.Checker(w1.mod); w1.good, w1.errors = ck.check(), ck.errors
            w1.deep, w1.flat = A.Hasher(w1.mod), D.ByName(w1.mod)
            if ck.errors or not killed(w1.mod, tests, name): continue
            n += 1; total += 1
            r = D.compare(name, name, w0, w1, {name}, 300, 10.0)
            if r["status"] == "changed": found += 1
            else: missed.append(f"{path}:{name}: {desc}")
    finally:
        A.disarm(); signal.signal(signal.SIGALRM, old_handler)
    return found, total, missed


def killed(mod, tests, name):
    """Does a test that calls `name` directly fail on the mutant (so the change is observable there)?"""
    for _, e, code in tests:
        if ("fn", name) not in A.refs(e, set()): continue
        A.arm(2.0)
        try:
            v = A.Interp(mod).ev(e, {}, "")
            if code is not None or not v: return True
        except A.AxError as err:
            if err.d["code"] != code: return True
        except A.AxFail:
            if code != "fail": return True
        except (A._Slow, RecursionError): return True
        finally: A.disarm()
    return False


def main(argv):
    quick = "--quick" in argv
    bad, control = planted(), same()
    files = ["examples/basics.ax", "examples/binsearch.ax", "examples/csv.axs", "examples/control_flow.axs"]
    if not quick: files += ["examples/utf8.axs", "examples/base64.axs", "examples/generic_types.axs", "examples/strings.ax"]
    found, total, missed = recall(files, 5 if quick else 20)
    p = subprocess.run([sys.executable, "axon.py", "mutate", "examples/basics.ax"], capture_output=True, text=True)
    mut = json.loads(p.stdout)
    mut_ok = mut.get("mutants", 0) > 0 and "E_INTERNAL" not in p.stdout
    rate = found / max(1, total)
    ok = not bad and not control and mut_ok and total >= 30 and rate >= RECALL
    print(json.dumps({"ok": ok, "planted_failures": bad, "self_diff_failures": control, "mutate_ok": mut_ok,
                      "recall": round(rate, 3), "test_killed_mutants": total, "missed": missed[:20],
                      "summary": f"{'OK' if ok else 'FAIL'}: {len(EDITS) - len(bad)}/{len(EDITS)} planted edits, "
                                 f"{len(control)} false alarms on unchanged files, {found}/{total} test-killed mutants "
                                 f"found, mutate {'runs' if mut_ok else 'is broken'}"}, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
