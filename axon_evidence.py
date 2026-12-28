"""How well is each contract established? (`axon.py evidence FILE [FN...]`)

"OK" hides the difference between a proof, 300 random cases and nothing at all. Every contract gets the
strongest level that was actually reached in this run, and every function the weakest level among the
functions it relies on.
"""
import axon as A

# weakest first
LEVELS = ("refuted", "unchecked", "assumed", "tested", "proved_in_domain", "proved")
MEANING = {
    "refuted": "a concrete input breaks the contract",
    "unchecked": "nothing checked it in this run",
    "assumed": "declared for foreign code, checked only when it is called",
    "tested": "held on random inputs; not a proof",
    "proved_in_domain": "holds for every input inside the declared domain, not outside it",
    "proved": "holds for all inputs",
}


def own_level(mod, fn, proof):
    if proof["status"] == "refuted":
        return "refuted", {k: v for k, v in proof.items() if k in ("input", "error", "obligation", "line")}
    if proof["status"] == "proved":
        if proof.get("cases") == "all inputs": return "proved", {}
        return "proved_in_domain", {"cases": proof["cases"], "domain": {
            p: f"{lo}..{hi}" for p, (lo, hi) in fn.domain.items()}}
    why = {"not_proved": proof["reason"]} if proof.get("reason") else {}
    p = A.prop_test(mod, fn, quiet=True)
    if p["status"] == "counterexample": return "refuted", {"input": p["input"], "error": p["error"]}
    if p["status"] == "incomplete":  # v0.94
        return "unchecked", {"reason": f"{p['reached_hole']} of {p['cases'] + p['reached_hole']} inputs reach a hole"}
    if p["status"] == "skipped" or not p.get("cases"):
        return "unchecked", {**why, "reason": p.get("reason") or "no usable test case ran"}
    warn = p.get("warning")
    return "tested", {**why, "cases": p["cases"], **({"weak": warn["message"]} if warn else {})}


def evidence(mod, names=(), full=False):
    ck = A.Checker(mod)
    good = ck.check()
    if ck.errors: return {"summary": f"FAIL: {len(ck.errors)} errors", "ok": False, "errors": ck.errors}
    calls, _ = A.call_graph(mod)
    externs = {n: {m for k, m in A.fn_refs(f) if k == "fn" and m in mod.externs} for n, f in mod.fns.items()}
    wanted = list(names) or list(mod.fns)
    needed = [n for n in mod.fns if any(n in A.reach(calls, w) for w in wanted)]
    proofs = {r["fn"]: r for r in A.prove(mod, needed).get("functions", [])}
    level, detail = {}, {}
    for n in needed:
        f = mod.fns[n]
        if n not in good or not (f.contracts() or A.makes_checked(f.body)): continue
        level[n], detail[n] = own_level(mod, f, proofs[n])
    for e in mod.externs:
        level[e], detail[e] = "assumed", {"reason": "foreign code"}
    rows = []
    for n in wanted:
        reached = A.reach(calls, n)
        links = (reached | {e for m in reached for e in externs.get(m, ())}) - {n}
        links = sorted((LEVELS.index(level[m]), m) for m in links if m in level)
        row = {"fn": n, "level": level.get(n, "no_contract"), **detail.get(n, {})}
        if links and (n not in level or links[0][0] < LEVELS.index(level[n])):
            row["weakest_link"] = {"fn": links[0][1], "level": LEVELS[links[0][0]]}
        assumed = [a["text"] for a in A.assumptions(mod, reached)]
        if assumed: row["assumes"] = assumed  # v0.94: its own and its callees'
        rows.append(row)
    count = {lv: sum(r["level"] == lv for r in rows) for lv in (*reversed(LEVELS), "no_contract")}
    shown = lambda r: (r["level"], r.get("weakest_link", {}).get("level"))
    bad = [r["fn"] for r in rows if "refuted" in shown(r)]
    import axon_model
    models = [axon_model.run_model(mod, n, e) for n, e, _ in mod.tests if axon_model.is_model(e)
              and (not names or any(k == "fn" and f in mod.fns and set(names) & A.reach(calls, f) for k, f in A.refs(e, set())))]  # v0.112
    bad += [m["test"] for m in models if m["status"] not in ("passed", "incomplete")]
    out = {"summary": ("FAIL: " if bad else "") + ", ".join([f"{k} {lv.replace('_', ' ')}" for lv, k in count.items() if k]
                                                                    + [f"{sum(m['status'] == 'passed' for m in models)}/{len(models)} models hold"] * bool(models)),
           "ok": not bad, "functions": rows,
           "levels": {lv: MEANING[lv] for lv in LEVELS if any(lv in shown(r) for r in rows)}}
    if models: out["models"] = [axon_model.report(m) for m in models]
    if not full and not names:  # v0.103: a function without a contract that rests on nothing weak is only named; nothing weak is ever left out
        plain = [r for r in rows if r["level"] == "no_contract" and not r.get("assumes") and r.get("weakest_link", {}).get("level", "tested") in ("proved", "proved_in_domain", "tested")]
        out["functions"] = [r for r in rows if r not in plain]
        if plain: out["no_contract"] = ", ".join(r["fn"] for r in plain)
    note = solver_note()
    if note and any(r["level"] in ("tested", "unchecked") for r in rows): out["note"] = note
    return A.with_assumptions(out, mod)


def solver_note():
    """What to do when the SMT backend is missing, or None."""
    import axon_smt
    if axon_smt.z3 is not None: return None
    return f"{axon_smt.Z3_REASON}: only the bounded (domain ...) prover ran; {solver_fix()}"


def solver_fix():
    import os
    return "unset AXON_NO_Z3" if os.environ.get("AXON_NO_Z3") else "pip install 'z3-solver>=4.9.0'"
