#!/usr/bin/env python3
"""Builds showcase/station/index.html: one file with the program as WebAssembly, every planted mistake with its replay, and the numbers in the text.

    python3 tools/station_page.py [--mistakes FILE.json]     # a result of tools/station_mistakes.py --out; without it they are judged anew
    python3 tools/station_page.py --check                    # are the numbers in index.html still those of the program? (writes nothing)

Needs cargo and the target wasm32-unknown-unknown. No number on the page is written by hand: `{{name}}` in page.html is filled in here.
"""
import argparse, base64, html, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
import axon_smt
import station_mistakes as S

A, HERE = S.A, os.path.join(ROOT, "showcase", "station")
Z3 = axon_smt.z3 is not None
ROUTES, LINES = ["Idle", "Enter", "In", "Out"], ["Clear", "Inbound", "Outbound"]
PLACES = [["OnLine", "West"], ["OnPoints", "West"], ["AtPlatform", "North"], ["AtPlatform", "South"], ["OnPoints", "East"], ["OnLine", "East"]]


def bits(s):
    """The same number that `state` in wasm/src/lib.rs returns."""
    end = lambda e: ROUTES.index(e[1]) | e[2] << 2 | (e[3] == "South") << 3 | LINES.index(e[4]) << 4
    platform = lambda p: 0 if p == "Empty" else 1 + (p[1] == "East")
    return end(s[1]) | end(s[2]) << 6 | platform(s[3]) << 12 | platform(s[4]) << 14


def small(way):
    """[[state, [[from east?, place], ...]], ...]"""
    return [[bits(w[1]), [[int(t[1] == "East"), PLACES.index(t[2])] for t in w[2]]] for _, w in way]


def proved(mod):
    """All six functions are proved. Without z3 nobody can say so: `--check` then checks only the models and the tests, and building the page is refused."""
    if Z3: r = A.prove(mod, S.PROVED); assert r["summary"].startswith("OK: 6 proved, 0 refuted, 0 unbounded"), r["summary"]


def first_try():
    """The first version of the program: proved, tested, and wrong."""
    mod = A.load_file(os.path.join(HERE, "first_try.axs"))
    proved(mod); r = S.run_model(mod, "no_crash")
    assert not S.example_tests(mod) and r["status"] == "failed" and "`always safe`" in r["why"], r.get("why")
    return {"way": small(S.way(r)), "h": "collides"}


def facts():
    mod = A.load_file(S.FILE)
    proved(mod)
    m = {}
    for n in ("no_crash", "no_jam"):
        r = S.run_model(mod, n); assert r["status"] == "passed" and r["model"]["complete"], r
        m[n] = r["model"]
    assert not S.example_tests(mod)
    return {"states": m["no_crash"]["states"], "jam_states": m["no_jam"]["states"], "example_tests": sum(not S.M.is_model(e) for _, e, _ in mod.tests)}


def wasm():
    d = tempfile.mkdtemp()
    try:
        subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "rust", S.FILE, os.path.join(d, "station")], check=True, capture_output=True)
        shutil.copytree(os.path.join(HERE, "wasm"), os.path.join(d, "wasm"))
        subprocess.run(["cargo", "build", "--release", "--quiet", "--target", "wasm32-unknown-unknown"], cwd=os.path.join(d, "wasm"), check=True)
        with open(os.path.join(d, "wasm", "target", "wasm32-unknown-unknown", "release", "station_page.wasm"), "rb") as f: return f.read()
    finally: shutil.rmtree(d)


def part(src, start, end):
    i = src.index(start); return src[i:src.index(end, i)].rstrip()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--mistakes"); ap.add_argument("--check", action="store_true"); a = ap.parse_args()
    if not (a.check or Z3): sys.exit("building the page needs z3: it says what is proved")
    f = facts()
    if a.check:
        first_try()
        with open(os.path.join(HERE, "index.html")) as x: old = json.loads(re.search(r'<script type="application/json" id="facts">(.*?)</script>', x.read(), re.S)[1])
        wrong = {k: (old.get(k), v) for k, v in f.items() if old.get(k) != v}
        print(json.dumps({"ok": not wrong, "summary": f"OK: {f['states']} situations, {'6 proofs' if Z3 else 'proofs not checked (no z3)'}; the page says the same" if not wrong else f"the page is out of date: {wrong}"})); return 1 if wrong else 0
    if not a.mistakes:
        a.mistakes = os.path.join(tempfile.mkdtemp(), "m.json"); subprocess.run([sys.executable, os.path.join(ROOT, "tools", "station_mistakes.py"), "--out", a.mistakes], check=True, stdout=subprocess.DEVNULL)
    with open(a.mistakes) as x: m = json.load(x)
    assert not m["missed"] and not m["false_alarms"] and set(m["happens"]) <= {"collides", "derails", "stuck", "nothing in the models"}, m["happens"]
    rows = [{"f": r["fn"], "l": r["line"], "c": r["change"], "t": int("tests" in r["noticed"]), "p": int("prove" in r["noticed"]), "m": int("model" in r["noticed"]),
             "h": {"nothing in the models": "none"}.get(r["happens"], r["happens"]), "way": small(r.get("way", []))} for r in m["rows"]]
    quiet = [r for r in rows if not r["t"]]
    with open(S.FILE) as x: src = x.read()
    code = part(src, "type Station {", "type Wish") + "\n\n" + part(src, "/// Somebody asks for a route.", "/// Takes a route back")
    f.update(mistakes=len(rows), noticed=m["noticed"], by_tests=sum(r["t"] for r in rows), quiet=len(quiet), quiet_accidents=sum(r["h"] in ("collides", "derails") for r in quiet),
             quiet_stuck=sum(r["h"] == "stuck" for r in quiet), quiet_none=sum(r["h"] == "none" for r in quiet), by_prove=sum(r["p"] for r in rows), by_model=sum(r["m"] for r in rows),
             accidents=sum(r["h"] in ("collides", "derails") for r in rows), stuck=sum(r["h"] == "stuck" for r in rows), none=sum(r["h"] == "none" for r in rows), lines=sum(bool(x.strip()) and not x.strip().startswith("//") for x in part(src, "module station", "// ---- The world").splitlines()))
    w, first = wasm(), first_try()
    f.update(wasm_kb=round(len(w) / 1024), first_steps=len(first["way"]) - 1)
    safe = lambda x: json.dumps(x, separators=(",", ":")).replace("<", "\\u003c")
    with open(os.path.join(HERE, "page.html")) as x: page = x.read()
    for k, v in {**{k: f"{v:,}" for k, v in f.items()}, "code": html.escape(code), "FACTS": safe(f), "ROWS": safe(rows), "FIRST": safe(first), "WASM": base64.b64encode(w).decode()}.items():
        page = page.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{\w+\}\}", page); assert not left, left
    with open(os.path.join(HERE, "index.html"), "w") as x: x.write(page)
    print(json.dumps({**f, "bytes": len(page)}, indent=1)); return 0


if __name__ == "__main__": sys.exit(main())
