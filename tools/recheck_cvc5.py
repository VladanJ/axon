#!/usr/bin/env python3
"""A second solver for every proof (v0.113).

`prove` says "proved" when z3 finds no counterexample to any of the conditions of a function. This tool runs `prove`, takes each question
that z3 answered with "impossible", and asks cvc5, a solver that shares no code with z3. If cvc5 finds a solution, one of the two is wrong,
or `prove` said "proved" for another reason than z3's answer: the gate fails.

It cannot see a mistake in the translation of Axon to these questions, because both solvers get the same ones; the fuzzers (prove_fuzz,
prove_data_fuzz, prove_fail_fuzz) and prove_mutants look for those by running programs.

usage: python3 tools/recheck_cvc5.py [--random N [--no-examples]] [--seed S] [--seconds T] [FILE...]     (default: all examples)
Every run ends with a test of itself: z3 is made to hide its counterexamples, and cvc5 has to notice.
cvc5 is optional: `pip install cvc5`. Without it the tool says that nothing was checked again, and ends with 0.
"""
import argparse, collections, glob, json, multiprocessing, os, re, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import axon as A
import axon_smt as S
try: import cvc5
except ImportError: cvc5 = None


def text(s):
    """The question in SMT-LIB. z3 writes some of it in its own way."""
    t = s.to_smt2()
    t = re.sub(r"(?<![(\w!.|])and(?=[\s)])", "true", t)  # a conjunction of nothing
    return "(set-logic ALL)\n" + re.sub(r"^\(set-info .*\)$", "", t, flags=re.M).replace("(_ int2bv 64)", "(_ int_to_bv 64)").replace("bv2nat", "ubv_to_int").replace("bv2int", "ubv_to_int")


def ask(question, seconds, pipe):
    try:
        tm = cvc5.TermManager(); sol = cvc5.Solver(tm)
        for k, v in (("strings-exp", "true"), ("fp-exp", "true"), ("tlimit-per", str(int(seconds * 1000)))): sol.setOption(k, v)
        p = cvc5.InputParser(sol); p.setStringInput(cvc5.InputLanguage.SMT_LIB_2_6, question, "question")
        out = ""
        while not (c := p.nextCommand()).isNull(): out += c.invoke(sol, p.getSymbolManager())
        pipe.send(out.strip())
    except BaseException as e: pipe.send(f"error: {type(e).__name__}: {str(e)[:300]}")


def second(question, seconds):
    """unsat, sat, unknown, or `error: ...`. In a process of its own: a solver can crash, or not keep to its limit."""
    here, there = multiprocessing.Pipe(False)
    p = multiprocessing.Process(target=ask, args=(question, seconds, there), daemon=False); p.start(); there.close()
    try: r = here.recv() if here.poll(seconds * 2 + 5) else "unknown"
    except EOFError: r = "error: cvc5 crashed"
    p.kill(); p.join(); here.close()
    if r.startswith("unknown"): return "unknown"
    return r if r in ("unsat", "sat") or r.startswith("error: ") else f"error: {r[:300]}"


def job(a):
    """One module: [(file, function, question number, answer, question unless confirmed)], proofs, proofs that rest on inputs that were run."""
    name, seconds, seed, lie = a
    try: mod = A.load_file(name) if seed is None else module(seed)
    except A.AxError: return [], 0, 0
    d = tempfile.mkdtemp(prefix="axon-recheck-")

    def watch(smt, s, ran):  # `prove` works in a child process, so the questions go through files
        with open(os.path.join(d, "q"), "a") as f: f.write(json.dumps([smt.fn.name, text(s), len(ran)]) + "\n")
    S.WATCH, solver = watch, S.z3.Solver
    if lie: S.z3.Solver = Liar
    try: r = A.prove(mod, list(mod.fns))
    finally: S.WATCH, S.z3.Solver = None, solver
    good = {f["fn"] for f in r.get("functions", []) if f["status"] == "proved" and f.get("smt")}
    path, out, seen, runs = os.path.join(d, "q"), [], set(), set()
    for line in open(path) if os.path.exists(path) else []:
        fn, q, ran = json.loads(line)
        if ran and fn in good: runs.add(fn)
        if fn not in good or (fn, q) in seen: continue
        seen.add((fn, q)); out.append((name, fn, len(out), ans := second(q, seconds), None if ans == "unsat" else q))
    if os.path.exists(path): os.remove(path)
    os.rmdir(d)
    return out, len(good), len(runs)


class Liar(S.z3.Solver if S.z3 else object):
    """For `--sabotage`: a z3 that finds a counterexample and does not say so."""
    def check(self, *a):
        r = super().check(*a)
        return S.z3.unsat if r == S.z3.sat else r


def module(seed):
    import prove_data_fuzz as F
    return A.load(F.program(seed)[0], surface=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*"); ap.add_argument("--random", type=int, default=0, help="also N random functions of prove_data_fuzz"); ap.add_argument("--no-examples", action="store_true"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=5); ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1)); ap.add_argument("--sabotage", action="store_true", help="z3 hides its counterexamples: this must fail"); ap.add_argument("--keep", metavar="DIR", help="write the questions that were not confirmed there")
    a = ap.parse_args(); t0 = time.time()
    if cvc5 is None or S.z3 is None:
        print(json.dumps({"ok": True, "checked": 0, "summary": f"SKIPPED: nothing was checked again: {'cvc5 is not installed' if cvc5 is None else S.Z3_REASON}"})); return 0
    files = a.files or ([] if a.no_examples else sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs")))
    todo = [(f, a.seconds, None, a.sabotage) for f in files] + [(f"random {s}", a.seconds, s, a.sabotage) for s in range(a.seed, a.seed + a.random)]
    with ProcessPoolExecutor(a.jobs) as ex: rs = list(ex.map(job, todo, chunksize=1 if files else 8))
    rows = [x for r in rs for x in r[0]]; proofs = sum(r[1] for r in rs)
    count = collections.Counter(x[3].split(":")[0] for x in rows)
    whole = proofs - len({(x[0], x[1]) for x in rows if x[3] != "unsat"})
    if a.keep:
        os.makedirs(a.keep, exist_ok=True)
        for i, x in enumerate(x for x in rows if x[4]):
            with open(os.path.join(a.keep, f"{i}.smt2"), "w") as f: f.write(f"; {x[0]} {x[1]}: {x[3]}\n{x[4]}")
    noticed = any(x[3] == "sat" for x in job(("examples/tuples.axs", a.seconds, None, True))[0])  # the test of the test
    few = whole * 5 < proofs * 4  # cvc5 or the translation changed: what is hardly checked is not checked
    wrong = [{"file": x[0], "fn": x[1]} for x in rows if x[3] == "sat"]
    errors = collections.Counter(x[3][:160] for x in rows if x[3].startswith("error"))
    print(json.dumps({"ok": (ok := not wrong and bool(rows) and noticed and not few), "notices_a_lying_z3": noticed, "proofs": proofs, "confirmed_proofs": whole, "proofs_with_inputs_that_were_run": sum(r[2] for r in rs), "questions": len(rows), "confirmed": count["unsat"], "contradicted": wrong[:20], "no_answer": count["unknown"],
        "not_understood": dict(errors.most_common(8)), "not_confirmed": sorted({f"{x[0]}:{x[1]}" for x in rows if x[3] != "unsat"})[:60], "seconds": round(time.time() - t0),
        "summary": (f"FAIL: cvc5 contradicts {len(wrong)} answers of z3" if wrong else "FAIL: nothing was checked" if not rows else "FAIL: cvc5 did not notice a z3 that hides its counterexamples" if not noticed else "FAIL: too few proofs confirmed" if few else "OK: no contradiction") + f"; {whole} of {proofs} proofs confirmed, {count['unknown']} questions without an answer, {sum(errors.values())} not understood"}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
