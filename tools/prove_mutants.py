#!/usr/bin/env python3
"""Contract-mutation audit for `prove` (ToDo P0-1).

For every function `prove` reports as "proved", mutate its contracts (flip a comparison, bump a
constant, swap and/or, drop a requires conjunct, replace `result` by a parameter). For each mutant
the property tester refutes, `prove` must not report "proved" — a "proved" for a refutable mutant
is a soundness violation (the prover claimed a contract the runtime refutes).

usage: python3 tools/prove_mutants.py [FILE...]   (default: all examples)
"""
import glob, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A

CMP_FLIP = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}


def replace_result(e, param):
    if isinstance(e, A.Sym) and str(e) == "result":
        return A.Sym(param)
    if isinstance(e, list):
        return [replace_result(x, param) for x in e]
    return e


def expr_mutants(e, params):
    """Yield single-point mutations of a contract expression (the node itself + each child)."""
    if isinstance(e, list) and e:
        h = e[0]
        if h in CMP_FLIP:
            yield [CMP_FLIP[h]] + e[1:]
        if h in ("and", "or"):
            yield ([("or" if h == "and" else "and")] + e[1:])
            for x in e[1:]:  # drop one conjunct / disjunct
                yield x
    if isinstance(e, int):
        yield e + 1
        yield e - 1
    if isinstance(e, list):
        for i in range(len(e)):
            for m in expr_mutants(e[i], params):
                yield e[:i] + [m] + e[i + 1:]
    for p in params:  # replace `result` by a parameter
        yield replace_result(e, p)


def require_drop_mutants(requires):
    """Yield versions of the requires list with one clause dropped."""
    for i in range(len(requires)):
        yield requires[:i] + requires[i + 1:]


def main():
    paths = sys.argv[1:] or sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs"))
    total_mutants = refutable = 0
    violations = []
    for path in paths:
        try:
            mod = A.load(open(path).read(), surface=path.endswith(".axs"))
        except A.AxError:
            continue
        ck = A.Checker(mod); ck.check()
        if ck.errors:
            continue
        res = A.prove(mod, list(mod.fns))
        for r in res["functions"]:
            if r["status"] != "proved":
                continue
            fn = mod.fns[r["fn"]]
            params = [n for n, _ in fn.params]
            orig_req, orig_ens = fn.requires, fn.ensures
            # mutate each ensures clause
            for en_i, en in enumerate(orig_ens):
                for mutant in expr_mutants(en, params):
                    fn.ensures = orig_ens[:en_i] + [mutant] + orig_ens[en_i + 1:]
                    total_mutants += 1
                    try: p = A.prop_test(mod, fn, n=200, quiet=True)
                    except Exception: fn.ensures = orig_ens; continue
                    if p.get("status") == "counterexample":
                        refutable += 1
                        pr = A.prove(mod, [fn.name])
                        if any(x["status"] == "proved" for x in pr.get("functions", [])):
                            violations.append({"file": os.path.basename(path), "fn": fn.name,
                                               "mutant": json.dumps(mutant, default=str)[:120]})
                    fn.ensures = orig_ens
            # mutate requires: mutate each clause, and drop one clause
            for rq_i, rq in enumerate(orig_req):
                for mutant in expr_mutants(rq, params):
                    fn.requires = orig_req[:rq_i] + [mutant] + orig_req[rq_i + 1:]
                    total_mutants += 1
                    try: p = A.prop_test(mod, fn, n=200, quiet=True)
                    except Exception: fn.requires = orig_req; continue
                    if p.get("status") == "counterexample":
                        refutable += 1
                        pr = A.prove(mod, [fn.name])
                        if any(x["status"] == "proved" for x in pr.get("functions", [])):
                            violations.append({"file": os.path.basename(path), "fn": fn.name,
                                               "mutant": json.dumps(mutant, default=str)[:120]})
                    fn.requires = orig_req
            for mutant in require_drop_mutants(orig_req):
                fn.requires = mutant
                total_mutants += 1
                try: p = A.prop_test(mod, fn, n=200, quiet=True)
                except Exception: fn.requires = orig_req; continue
                if p.get("status") == "counterexample":
                    refutable += 1
                    pr = A.prove(mod, [fn.name])
                    if any(x["status"] == "proved" for x in pr.get("functions", [])):
                        violations.append({"file": os.path.basename(path), "fn": fn.name,
                                           "mutant": "dropped requires"})
                fn.requires = orig_req
    print(json.dumps({
        "ok": not violations,
        "mutants": total_mutants,
        "refutable": refutable,
        "violations": len(violations),
        "violation_details": violations[:10],
        "summary": (f"FAIL: {len(violations)} soundness violation(s) out of {total_mutants} mutants"
                    if violations else
                    f"OK: 0 violations over {total_mutants} mutants ({refutable} refutable)"),
    }, indent=2))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
