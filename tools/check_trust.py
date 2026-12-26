#!/usr/bin/env python3
"""The tools must not sound more certain than they are (v0.93).

- `verify` reports a failure again until it is fixed, never marks a function it did not test as
  verified, and re-runs a test whose text changed;
- `prove` says "OK" only if every contract was proved, and is not `ok` when it proved nothing;
- `evidence` names the level each contract reached, and the weakest one a function relies on.

usage: python3 tools/check_trust.py      exit 0 iff everything holds
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AXON = os.path.join(ROOT, "axon.py")
BAD = []

VERIFY = '''fn f(x: Int) -> Int
requires x > 0 && x < 9
ensures result > x
{ x - 1 }
fn g(x: Int) -> Int
requires x > 0 && x < 9
ensures result > x
{ x - 2 }
test t: f(1) == 2
'''
LEVELS = '''fn inc(x: Int) -> Int
requires x < 1000
ensures result > x
{ x + 1 }
fn small(x: Int) -> Int
requires x * x * x < 1000000
ensures result * result * result >= x * x * x
domain x in 0..20
{ x + 1 }
fn sorted_copy(xs: List<Int>) -> List<Int>
ensures result.len() == xs.len()
{ sort(xs) }
fn plain(xs: List<Int>) -> Int { sorted_copy(xs).len() }
fn wrong(x: Int) -> Int
requires x > 0 && x < 9
ensures result > x
{ x }
fn uses_wrong(x: Int) -> Int
requires x > 0 && x < 9
{ wrong(x) }
'''


def axon(*args, z3=True):
    env = dict(os.environ)
    env.pop("AXON_NO_Z3", None)
    if not z3: env["AXON_NO_Z3"] = "1"
    p = subprocess.run([sys.executable, AXON, *args], capture_output=True, text=True, env=env)
    return p.returncode, json.loads(p.stdout)


def expect(what, cond, got):
    if not cond: BAD.append({"case": what, "got": got})


def main():
    with tempfile.TemporaryDirectory() as d:
        def write(name, text):
            with open(os.path.join(d, name), "w") as fh: fh.write(text)
            return os.path.join(d, name)
        # verify
        v = write("v.axs", VERIFY)
        for i in (1, 2, 3):
            rc, j = axon("verify", v)
            expect(f"verify of a failing module, run {i}", rc == 1 and not j["ok"] and len(j["counterexamples"]) == 2, j["summary"])
        w = write("w.axs", VERIFY.replace("x - 1", "x + 1"))
        rc, j = axon("verify", w, "f")
        expect("verify with a filter", rc == 0, j["summary"])
        rc, j = axon("verify", w)
        expect("a function outside the filter is not verified", rc == 1 and "g" in j["summary"], j["summary"])
        write("w.axs", VERIFY.replace("x - 1", "x + 1").replace("x - 2", "x + 2"))
        rc, j = axon("verify", w)
        expect("verify after the fix re-tests only g", rc == 0 and [c["fn"] for c in j["changed"]] == ["g"], j)
        rc, j = axon("verify", w)
        expect("verify without a change", j["summary"] == "OK: no changes since last verify", j["summary"])
        write("w.axs", VERIFY.replace("x - 1", "x + 1").replace("x - 2", "x + 2").replace("== 2", "== 3"))
        for i in (1, 2):
            rc, j = axon("verify", w)
            expect(f"an edited test runs again, run {i}", rc == 1 and j.get("failed_tests"), j["summary"])
        # prove
        lv = write("levels.axs", LEVELS.split("fn wrong")[0])
        rc, j = axon("prove", write("none.axs", LEVELS.split("fn small")[0]), z3=False)
        expect("nothing proved is not ok", rc == 1 and not j["ok"] and j["summary"].startswith("NOTHING PROVED")
               and "AXON_NO_Z3" in j.get("note", ""), j)
        rc, j = axon("prove", lv, z3=False)
        expect("partly proved is INCOMPLETE", rc == 0 and not j["complete"] and j["summary"].startswith("INCOMPLETE: 1 proved"), j)
        # evidence
        ev = write("ev.axs", LEVELS)
        rc, j = axon("evidence", ev, "--full", z3=False)
        got = {r["fn"]: r["level"] for r in j["functions"]}
        weak = {r["fn"]: r.get("weakest_link") for r in j["functions"]}
        expect("levels without z3", rc == 1 and got == {"inc": "tested", "small": "proved_in_domain", "sorted_copy": "tested",
               "plain": "no_contract", "wrong": "refuted", "uses_wrong": "refuted"}, got)
        expect("weakest link", weak["plain"] == {"fn": "sorted_copy", "level": "tested"}, weak)
        # v0.103: the short form only names functions without a contract, and none that rests on something weak
        for path in (ev, write("ev2.axs", LEVELS + "fn on_wrong(x: Int) -> Int { wrong(x) }\nfn on_plain(x: Int) -> Int assume \"x is small\" { x }\nfn above(x: Int) -> Int { on_plain(x) }\n"),
                     os.path.join(ROOT, "examples/ffi_zlib.ax"), os.path.join(ROOT, "examples/unknowns.axs"), os.path.join(ROOT, "maintenance/axon/app.axs")):
            (_, full), (_, short) = axon("evidence", path, "--full", z3=False), axon("evidence", path, z3=False)
            named = [n for n in short.get("no_contract", "").split(", ") if n]
            rest = {r["fn"]: r for r in full["functions"] if r not in short["functions"]}
            expect(f"evidence, short form of {os.path.basename(path)}", sorted(named) == sorted(rest) and short["summary"] == full["summary"] and short["ok"] == full["ok"]
                   and all(r["level"] == "no_contract" and not r.get("assumes") and r.get("weakest_link", {}).get("level") not in ("refuted", "unchecked", "assumed") for r in rest.values()), (named, rest))
        expect("evidence, short form: something is left out", len(named) > 40, named)
        rc, j = axon("evidence", os.path.join(ROOT, "examples/ffi_zlib.ax"), "crc_zlib")
        expect("foreign code is assumed", j["functions"][0]["weakest_link"]["level"] == "assumed", j)
        has_z3 = subprocess.run([sys.executable, "-c", "import axon_smt, sys; sys.exit(axon_smt.z3 is None)"], cwd=ROOT).returncode == 0
        if has_z3:
            rc, j = axon("evidence", ev, "inc")
            expect("levels with z3", rc == 0 and j["functions"][0]["level"] == "proved", j)
    print(json.dumps({"ok": not BAD, "failures": BAD, "z3": has_z3,
                      "summary": f"FAIL: {', '.join(b['case'] for b in BAD)}" if BAD else
                                 "OK: verify, prove and evidence claim no more than they checked"}, indent=2))
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.exit(main())
