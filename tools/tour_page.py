#!/usr/bin/env python3
"""Builds the language tour (showcase/tour): eight short programs that look right, and Axon itself in the browser.

    python3 tools/tour_page.py              # writes showcase/tour/site; the first time, it downloads z3 for browsers (6.5 MB)
    python3 tools/tour_page.py --record     # asks Axon about every program again and stores the answers
    python3 tools/tour_page.py --check      # does Axon still give the stored answers? (gate step; downloads nothing)

    python3 -m http.server -d showcase/tour/site     # a page with a worker needs a server
"""
import hashlib, io, json, os, shutil, sys, urllib.request, zipfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
TOUR = os.path.join(ROOT, "showcase", "tour"); PROGRAMS = os.path.join(TOUR, "programs"); SITE = os.path.join(TOUR, "site")
sys.path[:0] = [ROOT, TOUR]

PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.7/full/"
Z3 = ("https://files.pythonhosted.org/packages/be/0d/39cfeb73dafdc22000e5e915abe7d1e3f238710a32f0531b23b77f80608a/z3_solver-5.3.3.0-py3-none-pyemscripten_2026_0_wasm32.whl",
      "9381d9516345f53b21a8f4df243c5d608e9625aac658c3fb3975457bad260f60")
AXON = ["axon.py", "axon_diff.py", "axon_evidence.py", "axon_model.py", "axon_rust.py", "axon_smt.py", "axon_surface.py", "axon_world.py"]
BEFORE = {"grade_after": "grade_before", "grade_fixed": "grade_before"}
# What each program is there to show. An answer of another kind makes the page wrong.
EXPECTED = {"middle_sum": "input", "middle_famous": "input", "middle_bounded": "proved", "middle_odd": "proved", "share": "input", "share_fixed": "proved", "concert": "input",
            "concert_fixed": "proved", "withdraw": "proved", "withdraw_edge": "input", "reduced": "proved", "reduced_test": "test", "reduced_fixed": "proved", "seat": "order",
            "seat_fixed": "every order", "grade_after": "changed", "grade_fixed": "same", "yours": "proved"}


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f: return f.read()


def answer(name):
    import ask
    os.chdir(PROGRAMS)
    return name, ask.ask(name + ".axs", BEFORE[name] + ".axs" if name in BEFORE else None)


def answers():
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool: return dict(pool.map(answer, EXPECTED))


def mistakes(got, stored):
    """The inputs may be others with another z3. The kind of an answer, its line and its reason may not."""
    for name, kind in EXPECTED.items():
        if got[name]["kind"] != kind: yield f"{name}: {got[name]['kind']}, expected {kind}: {got[name].get('why')}"
        for key in ("kind", "line", "why", "trace", "proved") if kind != "input" else ("kind", "line"):
            if got[name].get(key) != stored.get(name, {}).get(key): yield f"{name}: {key} is {got[name].get(key)!r}, stored is {stored.get(name, {}).get(key)!r} (--record stores the new answers)"


def solver():
    keep = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "axon", Z3[0].rsplit("/", 1)[1])
    if not os.path.exists(keep):
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        with urllib.request.urlopen(Z3[0], timeout=120) as r: data = r.read()
        with open(keep, "wb") as f: f.write(data)
    with open(keep, "rb") as f: data = f.read()
    if hashlib.sha256(data).hexdigest() != Z3[1]: sys.exit(f"{keep} is not the file that was tested; delete it and try again")
    return zipfile.ZipFile(io.BytesIO(data))


def build(stored):
    shutil.rmtree(SITE, ignore_errors=True); os.makedirs(os.path.join(SITE, "z3"))
    names = sorted(n[:-4] for n in os.listdir(PROGRAMS) if n.endswith(".axs"))
    data = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
    page = read(TOUR, "page.html").replace("{{programs}}", data({n: read(PROGRAMS, n + ".axs").rstrip("\n") for n in names})).replace("{{recorded}}", data(stored))
    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8") as f: f.write(page)
    for n in AXON: shutil.copy(os.path.join(ROOT, n), SITE)
    for n in ("ask.py", "worker.mjs"): shutil.copy(os.path.join(TOUR, n), SITE)
    z, files = solver(), AXON + ["ask.py"]
    for n in z.namelist():
        to = "z3/libz3.wasm" if n == "z3/lib/libz3.so" else n if n.startswith("z3/") and n.count("/") == 1 and n.endswith(".py") else None
        if to:
            with open(os.path.join(SITE, to), "wb") as f: f.write(z.read(n))
            files.append(to)
    with open(os.path.join(SITE, "files.json"), "w") as f: json.dump({"pyodide": PYODIDE, "files": files}, f)
    print(f"{SITE}: {sum(os.path.getsize(os.path.join(d, n)) for d, _, ns in os.walk(SITE) for n in ns) // 1024} KB")


def main():
    where = os.path.join(TOUR, "answers.json")
    if "--record" in sys.argv:
        got = answers(); bad = [m for m in mistakes(got, got)]
        if bad: print("\n".join(bad)); return 1
        with open(where, "w", encoding="utf-8") as f: json.dump(got, f, indent=1, ensure_ascii=False, sort_keys=True); f.write("\n")
    stored = json.loads(read(where))
    if "--check" in sys.argv:
        import axon_smt
        if axon_smt.z3 is None: print(json.dumps({"ok": True, "summary": "OK: skipped, because the answers need z3"})); return 0
        bad = list(mistakes(answers(), stored))
        print(json.dumps({"ok": not bad, "wrong": bad, "summary": f"FAIL: {len(bad)} answers are not those on the page" if bad else f"OK: Axon's answers to {len(EXPECTED)} programs are those on the page"})); return 1 if bad else 0
    build(stored); return 0


if __name__ == "__main__": sys.exit(main())
