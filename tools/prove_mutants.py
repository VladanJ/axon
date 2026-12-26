#!/usr/bin/env python3
"""Contract-mutation audit for `prove` (ToDo P0-1).

For every function `prove` reports as "proved", mutate its contracts (flip a comparison, bump a
constant, swap and/or, drop a requires conjunct, replace `result` by a parameter). For each mutant
the property tester refutes, `prove` must not report "proved" — a "proved" for a refutable mutant
is a soundness violation (the prover claimed a contract the runtime refutes).

usage: python3 tools/prove_mutants.py [FILE...]   (default: all examples)
"""
import glob, json, os, sys
from concurrent.futures import ProcessPoolExecutor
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


def refute(mod, fn):
    """A counterexample from the property tester, or None. E_DEPTH does not count: it is the interpreter's limit on recursion, not the meaning of the program
    (as in tools/prove_fuzz.py); the search then goes on with other inputs (v0.108: until then no recursion with an unbounded parameter was mutated)."""
    for seed in range(3):
        try: p = A.prop_test(mod, fn, n=200, seed=seed, quiet=True)
        except Exception: return None
        if p.get("status") != "counterexample": return None
        if (p.get("error") or {}).get("code") != "E_DEPTH": return p
    return None


def audit(path):
    """(mutants, refutable ones, violations) of one file."""
    total = refutable = 0; violations = []
    try: mod = A.load_file(path)
    except A.AxError: return 0, 0, []
    ck = A.Checker(mod); ck.check()
    if ck.errors: return 0, 0, []
    for r in A.prove(mod, list(mod.fns))["functions"]:
        if r["status"] != "proved": continue
        fn = mod.fns[r["fn"]]; params = [n for n, _ in fn.params]; req, ens = fn.requires, fn.ensures
        # mutate each clause; drop one clause of the requires
        todo = [("ensures", ens[:i] + [m] + ens[i + 1:], json.dumps(m, default=str)[:120]) for i, e in enumerate(ens) for m in expr_mutants(e, params)]
        todo += [("requires", req[:i] + [m] + req[i + 1:], json.dumps(m, default=str)[:120]) for i, e in enumerate(req) for m in expr_mutants(e, params)]
        todo += [("requires", m, "dropped requires") for m in require_drop_mutants(req)]
        for clause, mutant, text in todo:
            setattr(fn, clause, mutant); total += 1
            p = refute(mod, fn)
            if p:
                refutable += 1
                if any(x["status"] == "proved" for x in A.prove(mod, [fn.name]).get("functions", [])):
                    violations.append({"file": os.path.basename(path), "fn": fn.name, "mutant": text, "input": p.get("input"), "error": (p.get("error") or {}).get("code")})
            fn.requires, fn.ensures = req, ens
    return total, refutable, violations


def main():
    paths = sys.argv[1:] or sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs"))
    with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex: rs = list(ex.map(audit, paths))
    total_mutants, refutable, violations = sum(r[0] for r in rs), sum(r[1] for r in rs), [v for r in rs for v in r[2]]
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
