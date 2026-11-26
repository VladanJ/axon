#!/usr/bin/env python3
"""How strong are the hidden tests? Apply single-point mutations to Rust solutions and count how many
mutants the hidden tests reject (a mutant that still compiles but passes every hidden case "survives").

usage: BENCH_TASKS=tasks2 test_strength.py SOLUTIONS_DIR HIDDEN.json [MAX_PER_TASK]
SOLUTIONS_DIR contains <task>/src/lib.rs (a contestant workspace's solutions/ directory).
"""
import json, os, re, random, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as Hn

SWAPS = [(r"<=", "<"), (r"(?<![<>=!-])<(?![<=])", "<="), (r">=", ">"), (r"(?<![<>=-])>(?![>=])", ">="),
         (r"==", "!="), (r"!=", "=="), (r"\+ 1\b", "+ 2"), (r"- 1\b", "- 2"), (r"&&", "||"), (r"\|\|", "&&")]


def mutants(src):
    body = src.split("#[cfg(test)]")[0]
    out = []
    for pat, rep in SWAPS:
        for m in re.finditer(pat, body):
            out.append((m.start(), f"{m.group(0)} -> {rep}", body[:m.start()] + rep + body[m.end():]))
    return out


def main():
    sols, hidden = sys.argv[1], json.load(open(sys.argv[2]))
    k = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    r, report = random.Random(7), {}
    for t in Hn.T.TASKS:
        src = open(os.path.join(sols, t["name"], "src", "lib.rs")).read()
        ms = mutants(src)
        r.shuffle(ms)
        killed = survived = invalid = 0
        surv = []
        for _, desc, msrc in ms[:k]:
            with tempfile.TemporaryDirectory() as d:
                ws = os.path.join(d, "ws")
                os.makedirs(os.path.join(ws, "solutions", t["name"], "src"))
                open(os.path.join(ws, "solutions", t["name"], "src", "lib.rs"), "w").write(msrc)
                res = Hn.score_task("rust", ws, t, hidden[t["name"]], os.path.join(d, "work"))
            if res["status"] != "ok": invalid += 1
            elif res["passed"] == res["total"]: survived += 1; surv.append(desc)
            else: killed += 1
        report[t["name"]] = dict(killed=killed, survived=survived, not_compiling=invalid, survivors=surv)
        print(t["name"], report[t["name"]], flush=True)
    tot_k = sum(v["killed"] for v in report.values()); tot_s = sum(v["survived"] for v in report.values())
    print(json.dumps({"killed": tot_k, "survived": tot_s, "kill_rate": round(tot_k / max(1, tot_k + tot_s), 3)}))
    json.dump(report, open(os.path.join(HERE, "results", "test_strength_" + Hn.T.__name__ + ".json"), "w"), indent=1)


if __name__ == "__main__":
    main()
