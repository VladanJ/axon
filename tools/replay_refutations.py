#!/usr/bin/env python3
"""Counterexample replay (ToDo P0-1): every `prove` "refuted" in the soundness and completeness
suites must actually fail when replayed in the interpreter. A "refuted" whose counterexample does
not fail is a prover bug (a counterexample that is not a counterexample).

usage: python3 tools/replay_refutations.py
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A

SUITES = ["examples/prove_soundness.axs", "examples/prove_complete.axs"]


def to_val(s, t):
    if t == "Int": return int(s)
    if t == "U64": return int(s)
    if t == "Float": return float(s)
    if t == "Bool": return s == "true"
    if t == "Str": return s
    return None  # List/Option/ADT counters are not produced by the symbolic prover


def main():
    total = 0
    failed = []
    for path in SUITES:
        mod = A.load(open(path).read(), surface=path.endswith(".axs"))
        A.Checker(mod).check()
        res = A.prove(mod, list(mod.fns))
        for r in res["functions"]:
            if r["status"] != "refuted":
                continue
            fn = mod.fns[r["fn"]]
            args = [to_val(r.get(p), t) for (p, t) in fn.params]
            if any(a is None for a in args):
                continue  # cannot replay a structured counterexample here
            total += 1
            it = A.Interp(mod)
            env = {p: v for (p, _), v in zip(fn.params, args)}
            ok = all(it.ev(req, env, "") for req in fn.requires)
            try:
                it.call(fn.name, args)
                failed.append({"file": os.path.basename(path), "fn": fn.name,
                               "args": {p: v for (p, _), v in zip(fn.params, args)},
                               "why": "did not fail on replay"})
            except A.AxError as e:
                pass  # replayed failure, as expected
    print(json.dumps({
        "ok": not failed,
        "refuted": total,
        "replayed_failures": total - len(failed),
        "replay_rate": (total - len(failed)) / total if total else 1.0,
        "failures": failed,
        "summary": (f"FAIL: {len(failed)} refuted counterexample(s) did not fail on replay"
                    if failed else f"OK: {total}/{total} refuted counterexamples failed on replay"),
    }, indent=2, default=str))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
