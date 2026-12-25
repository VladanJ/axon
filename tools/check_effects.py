#!/usr/bin/env python3
"""Every effect happens exactly once and in order (v0.95).

The surface translator turns statements into expressions and may translate a block more than once. This
generates random imperative programs (nested branches, loops, break/continue/return, effectful and failing
calls everywhere), writes each in Axon and in Python, and compares the printed trace and the outcome.

usage: python3 tools/check_effects.py [-n PROGRAMS] [--seed S] [--rust]      exit 0 iff there is no difference
--rust compiles the programs instead of interpreting them (needs cargo).
AXON_ROOT=DIR tests another checkout (negative control: v0.94 differs on many programs).
"""
import argparse, io, json, os, random, re, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402

LIB = """pub fn noisy(x: Int) -> Int effects io { print("n" + show(x))
  x + 1 }
pub fn check(x: Int) -> Int effects io fail { print("c" + show(x))
  if x % 5 == 4 { fail("bad") }
  x }
"""


class Fail(Exception): pass


class Gen:
    def __init__(self, rnd, prefix):
        self.r, self.n, self.pre, self.ax, self.py = rnd, 0, prefix, [], []

    def put(self, ind, ax, py=None):
        self.ax.append("  " * ind + ax)
        if py != "": self.py.append("    " * ind + (py or ax))

    def fresh(self):
        self.n += 1
        return f"t{self.n}"

    def expr(self, names, fx=0.35):
        r = self.r
        x = r.choice([*names, str(r.randint(0, 6))])
        if r.random() < 0.3: x = f"{x} + {r.choice([*names, str(r.randint(0, 3))])}"
        if r.random() < fx: return r.choice(["{0}noisy({1})", "{0}noisy({1}) + 1", "{0}check({1})"]).format(self.pre, x)
        return x

    def cond(self, names):
        return f"{self.expr(names, 0.2)} {self.r.choice(['<', '>', '==', '!='])} {self.expr(names, 0.1)}"

    def block(self, ind, names, muts, depth, loop):
        names, r = list(names), self.r
        for _ in range(r.randint(1, 4)):
            k = r.random()
            if k < 0.35: self.put(ind, f"{r.choice(muts)} {r.choice(['=', '=', '+='])} {self.expr(names)}")
            elif k < 0.5:
                t = self.fresh(); e = self.expr(names, 0.7)
                self.put(ind, f"let {t} = {e}", f"{t} = {e}"); names.append(t)
            elif k < 0.6: self.put(ind, f"{self.pre}{r.choice(['noisy', 'check'])}({r.choice(names)})")
            elif k < 0.67:
                e = self.expr(names)
                self.put(ind, f"print(show({e}))")
            elif depth == 0: continue
            elif k < 0.85:
                c = self.cond(names)
                self.put(ind, f"if {c} {{", f"if {c}:")
                self.block(ind + 1, names, muts, depth - 1, loop); self.leave(ind + 1, names, loop)
                if r.random() < 0.5:
                    self.put(ind, "} else {", "else:")
                    self.block(ind + 1, names, muts, depth - 1, loop); self.leave(ind + 1, names, loop)
                self.put(ind, "}", "")
            elif k < 0.95:
                i, hi = self.fresh(), self.expr(["2", "3"], 0.2)
                self.put(ind, f"for {i} in 0..{hi} {{", f"for {i} in range(0, {hi}):")
                self.block(ind + 1, [*names, i], muts, depth - 1, True)
                self.put(ind, "}", "")
            else:
                w = self.fresh()
                self.put(ind, f"var {w} = 0", f"{w} = 0")
                c = f"{self.pre}noisy({w}) < 3" if r.random() < 0.5 else f"{w} < 2"
                self.put(ind, f"while {c} {{", f"while {c}:")
                self.put(ind + 1, f"{w} += 1")
                self.block(ind + 1, [*names, w], muts, depth - 1, True)
                self.put(ind, "}", "")
        self.put(ind, f"{muts[0]} += 1")

    def leave(self, ind, names, loop):
        if self.r.random() > 0.25: return
        self.put(ind, self.r.choice(["break", "continue"]) if loop and self.r.random() < 0.6 else f"return {self.expr(names)}")

    def program(self):
        muts = ["a", "b", "c"][:self.r.randint(1, 3)]
        self.put(0, "fn f(x: Int) -> Int effects io fail {", "def f(x):")
        for m in muts: self.put(1, f"var {m} = x", f"{m} = x")
        self.block(1, ["x", *muts], muts, 3, False)
        last = " + ".join(muts)
        self.put(1, last, "return " + last); self.put(0, "}", "")
        return "\n".join(self.ax) + "\n", "\n".join(self.py) + "\n"


def run_python(src, x):
    out = []

    def noisy(v): out.append(f"n{v}"); return v + 1

    def check(v):
        out.append(f"c{v}")
        if v % 5 == 4: raise Fail
        return v
    env = {"noisy": noisy, "check": check, "show": str, "print": out.append,
           "lib": type("lib", (), {"noisy": staticmethod(noisy), "check": staticmethod(check)})}
    exec(src, env)
    try: return env["f"](x), out
    except Fail: return "fail", out


def run_axon(m, x):
    out = io.StringIO()
    try: r = A.Interp(m, out=out).call("f", [x])
    except A.AxFail: r = "fail"
    except A.AxError as e: r = e.d["code"]
    return r, out.getvalue().split("\n")[:-1]


def overflowed(want, got):
    """Python integers have no limit: an Axon overflow after the same trace is right."""
    return got[0] == "E_OVERFLOW" and want[1][:len(got[1])] == got[1]


def rust(n, seed):
    """All programs in one crate, with a main that calls each of them."""
    progs = [Gen(random.Random(f"{seed}:{i}"), "").program() for i in range(n)]
    with tempfile.TemporaryDirectory() as d:
        p, out = os.path.join(d, "many.axs"), os.path.join(d, "crate")
        with open(p, "w") as fh:
            fh.write(LIB.replace("pub ", "") + "".join(ax.replace("fn f(", f"fn f{i}(") for i, (ax, _) in enumerate(progs)))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "rust", p, out], capture_output=True, text=True)
        if r.returncode: return {"ok": False, "summary": f"FAIL: transpile: {r.stdout[-800:]}"}
        os.makedirs(os.path.join(out, "src", "bin"))
        with open(os.path.join(out, "src", "bin", "m.rs"), "w") as fh:
            fh.write("use many::*;\nfn main() {\n" + "".join(
                f"  for x in [0i64, 1, 3] {{ println!(\"@{i} {{}}\", x); let r = std::panic::catch_unwind(|| f{i}(x)); println!(\"={{}}\", "
                "match r { Ok(Ok(v)) => v.to_string(), Ok(Err(_)) => \"fail\".into(), Err(_) => \"E_OVERFLOW\".into() }); }\n"
                for i in range(n)) + "}\n")
        r = subprocess.run(["cargo", "run", "-q", "--bin", "m"], cwd=out, capture_output=True, text=True)
    runs = re.findall(r"@(\d+) (\d+)\n((?:[^=].*\n)*)=(.*)\n", r.stdout)
    if len(runs) != 3 * n: return {"ok": False, "summary": f"FAIL: cargo run: {r.stderr[-1500:]}"}
    bad = []
    for i, x, trace, res in runs:
        want, got = run_python(progs[int(i)][1], int(x)), (res, trace.split("\n")[:-1])
        if (str(want[0]), want[1]) != got and not overflowed(want, got):
            bad.append({"program": progs[int(i)][0], "x": x, "python": str(want)[:300], "rust": str(got)[:300]})
    return {"ok": not bad, "smallest": sorted(bad, key=lambda b: len(b["program"]))[:2], "summary":
            f"FAIL: {len(bad)}/{len(runs)} compiled runs differ from Python" if bad else f"OK: {n} compiled programs, {len(runs)} runs, all as in Python"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust", action="store_true")
    ap.add_argument("-n", type=int, default=600); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    if a.rust:
        j = rust(min(a.n, 150), a.seed)
        print(json.dumps(j, indent=2)); return 0 if j["ok"] else 1
    bad, ran, fx = [], 0, 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "lib.axs"), "w") as fh: fh.write(LIB)
        for i in range(a.n):
            imported = i % 3 == 0
            ax, py = Gen(random.Random(f"{a.seed}:{i}"), "lib." if imported else "").program()
            p = os.path.join(d, "p.axs")
            with open(p, "w") as fh: fh.write(("import lib\n" if imported else LIB) + ax)
            try:
                m = A.load_file(p)
                errs = A.Checker(m); errs.check()
                if errs.errors: raise A.AxError(errs.errors[0]["code"], errs.errors[0]["message"])
            except A.AxError as e:
                bad.append({"program": ax, "error": e.d["message"]}); continue
            for x in (0, 1, 3):
                want, got = run_python(py, x), run_axon(m, x)
                ran += 1; fx += len(want[1])
                if want != got and not overflowed(want, got):
                    bad.append({"program": ax, "x": x, "python": [str(want[0]), " ".join(want[1])[:300]],
                                "axon": [str(got[0]), " ".join(got[1])[:300]]}); break
    bad.sort(key=lambda b: len(b["program"]))
    print(json.dumps({"ok": not bad, "programs": a.n, "runs": ran, "effects": fx, "different": len(bad), "smallest": bad[:2],
                      "summary": f"FAIL: {len(bad)}/{a.n} programs differ from Python" if bad else
                                 f"OK: {a.n} programs, {ran} runs, {fx} effects, all as in Python"}, indent=2))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.modules.setdefault("axon", A)
    sys.exit(main())
