#!/usr/bin/env python3
"""Adversarial soundness check for `prove`.

A verifier has two duties: *completeness* (prove what is true) and *soundness* (never prove what is
false). This tool audits the second — the one that was broken in v0.51, when the symbolic, inductive
and ordered provers reported "proved" for contracts that are actually false.

For every function that a *symbolic* prover (`symbolic` / `inductive` / `ordered`) reports as
"proved" — i.e. claims to hold for *all* inputs without ever running them — this tool independently
hunts for a concrete counterexample with the property tester (a separate code path). "proved" plus a
found counterexample is a soundness violation.

The bounded/exhaustive prover (functions whose `(domain ...)` covers every parameter) is skipped: it
runs every input through the interpreter, which enforces `requires`/`ensures`, so it is sound by
construction.

A file whose *name* contains "soundness" or "adversarial" is treated as a must-not-prove suite: it is
required to have zero "proved" functions.

usage: python3 tools/adversarial.py [--seeds N] [--cases N] [FILE...]   (default: all examples)
"""
import sys, os, glob, json, argparse, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A

SYMBOLIC_HOW = ("symbolic", "inductive", "ordered", "smt")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3, help="property-test seeds per proved function")
    ap.add_argument("--cases", type=int, default=400, help="property-test cases per seed")
    ap.add_argument("files", nargs="*", help="example files (default: examples/*.ax examples/*.axs)")
    a = ap.parse_args(argv)

    paths = a.files or sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs"))
    violations, checked = [], 0
    for path in paths:
        try:
            mod = A.load_file(path)
        except A.AxError:
            continue
        ck = A.Checker(mod)
        ck.check()
        if ck.errors:
            continue  # type/effect errors: `prove` cannot run
        res = A.prove(mod, list(mod.fns))
        base = os.path.basename(path)
        adversarial = "soundness" in base or "adversarial" in base
        for r in res["functions"]:
            if r["status"] != "proved":
                continue
            helpers = set()
            with open(path) as fh:
                m = re.search(r"// proved helpers[^:]*: (.*)", fh.read())
                helpers = set(m.group(1).split()) if m else set()
            if adversarial and r["fn"] not in helpers:
                violations.append({"file": base, "fn": r["fn"],
                                   "reason": "must-not-prove file proved a function"})
                continue
            how = next((k for k in SYMBOLIC_HOW if r.get(k)), None)
            if how is None:
                continue  # bounded/exhaustive prover: sound by construction
            checked += 1
            fn = mod.fns[r["fn"]]
            for seed in range(a.seeds):
                p = A.prop_test(mod, fn, n=a.cases, seed=seed, quiet=True)
                if p.get("status") == "counterexample":
                    violations.append({"file": base, "fn": r["fn"], "how": how, "seed": seed,
                                       "counterexample": p.get("input"), "error": p.get("error")})
                    break
    print(json.dumps({
        "ok": not violations,
        "checked": checked,
        "violations": violations,
        "summary": (f"FAIL: {len(violations)} soundness violation(s)"
                    if violations else
                    f"OK: no soundness violations ({checked} symbolic proof(s) cross-checked)"),
    }, indent=2))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
