#!/usr/bin/env python3
"""Equivalence oracle: differential-test an Axon rewrite against a reference implementation
(the legacy code). For each pure Axon function, a Python function `ref_NAME(*args)` in the
reference module is called on the same inputs and the results are compared. Sum-type values are
passed to/from the reference as `(Ctor, [field, ...])` tuples.

usage: python3 tools/equivtest.py FILE.ax REFERENCE.py [CASES_PER_FN]
"""
import os, random, sys, importlib.util, json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A


def pyshow(v):
    """A Python reference value in Axon's canonical notation (mirrors A.vshow)."""
    if v is None: return "unit"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, str): return A.ax_quote(v)
    if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], list):
        return "(" + v[0] + "".join(" " + pyshow(f) for f in v[1]) + ")"
    if isinstance(v, list):
        if not v: return "(nil ?)"
        return "(list " + " ".join(pyshow(x) for x in v) + ")"
    return str(v)


def to_py(v):
    """An Axon runtime value as a plain Python value for the reference (Con -> (Ctor, [fields]))."""
    if isinstance(v, A.Con): return (v.ctor, [to_py(f) for f in v.fields])
    if isinstance(v, list): return [to_py(x) for x in v]
    return v


def load_ref(path):
    spec = importlib.util.spec_from_file_location("reference", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    path, refpath = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    mod = A.load(open(path).read(), surface=path.endswith(".axs"))
    ck = A.Checker(mod); good = ck.check()
    if ck.errors:
        print(json.dumps({"ok": False, "errors": ck.errors})); return 1
    ref = load_ref(refpath)
    rnd, mism, per_fn = random.Random(1), [], {}
    for fn in mod.fns.values():
        if fn.effects or fn.name not in good: continue  # pure functions only
        rf = getattr(ref, "ref_" + fn.name, None)
        if rf is None:
            rf = getattr(ref, "ref_" + fn.name.replace("-", "_"), None)  # Axon hyphenated names
        if rf is None: continue
        tries = 0
        while per_fn.get(fn.name, 0) < n and tries < n * 50:
            tries += 1
            args = [A.gen_param(p, t, fn, rnd) for p, t in fn.params]
            it = A.Interp(mod)
            env = {p: v for (p, _), v in zip(fn.params, args)}
            try:
                if not all(it.ev(r, env, "") for r in fn.requires): continue
                got = A.vshow(it.call(fn.name, args))
            except (A.AxError, A.AxFail):
                continue
            try:
                want = pyshow(rf(*[to_py(a) for a in args]))
            except Exception as e:
                mism.append({"fn": fn.name, "args": [A.vshow(a) for a in args],
                             "reference_error": f"{type(e).__name__}: {e}"})
                continue
            per_fn[fn.name] = per_fn.get(fn.name, 0) + 1
            if got != want:
                mism.append({"fn": fn.name, "args": [A.vshow(a) for a in args],
                             "axon": got, "reference": want})
    seen, dedup = set(), []
    for m in mism:
        k = (m["fn"], str(m.get("args", m.get("reference_error"))))
        if k not in seen:
            seen.add(k); dedup.append(m)
    print(json.dumps({"ok": not mism, "cases": sum(per_fn.values()), "per_function": per_fn,
                      "bugs_caught": len({m["fn"] for m in mism}),
                      "mismatch_cases": len(mism),
                      "mismatches": dedup[:20]}, indent=2))
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())