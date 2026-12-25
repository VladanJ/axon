#!/usr/bin/env python3
"""Diagnostics point at the right place in a program of several files (v0.97).

Every error has the line in its own file; an error in an imported module also names the `file`. Until v0.96 the
main module of a program with imports had no lines at all, and the line of an imported module came without its file.
Also: a line that starts with `&&`, `==`, `+`, ... continues the previous one, as rustfmt writes it.

usage: python3 tools/check_lines.py      exit 0 iff everything holds
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD, N = [], [0]
LOW = "module low\n\ntype Kind = Big | Small\n\npub fn half(n: Int) -> Int { n / 2 }\n\n// a comment\npub fn up(n: Int) -> Int\nrequires n < 5000\nensures result > n\n{ %s }\n\ntest low_test: up(1) == %s\n"
TOP = "module top\nimport low\n\nfn twice(n: Int) -> Int\nrequires n >= 0 && n < 1000\nensures result >= n\n{\n    let h = low.up(n)\n    %s\n}\n\ntest top_test: twice(2) == %s\n"


def expect(what, ok, got=None):
    N[0] += 1
    if not ok: BAD.append({"case": what, "got": str(got)[:600]})


def axon(cmd, path):
    p = subprocess.run([sys.executable, os.path.join(os.environ.get("AXON_ROOT", ROOT), "axon.py"), cmd, path], capture_output=True, text=True, timeout=120)
    return json.loads(p.stdout)


def found(d, prefix):
    """(line, base name of the file) of the first diagnostic whose path starts so."""
    if isinstance(d, dict):
        if str(d.get("path", "")).startswith(prefix): return d.get("line"), os.path.basename(d.get("file") or "")
        d = list(d.values())
    for x in d if isinstance(d, list) else []:
        r = found(x, prefix)
        if r: return r
    return None


def main():
    with tempfile.TemporaryDirectory() as d:
        def program(low="n + 1", low_t="2", top="h + n", top_t="5"):
            open(os.path.join(d, "low.axs"), "w").write(LOW % (low, low_t))
            p = os.path.join(d, "top.axs"); open(p, "w").write(TOP % (top, top_t))
            return p
        j = axon("test", program()); expect("the correct program passes", j["ok"], j)
        j = axon("check", program(low='n + "x"', top="h + true"))
        expect("type error in the main module", found(j, "fn:twice") == (9, ""), j)
        expect("type error in an imported module", found(j, "fn:low.up") == (11, "low.axs"), j)
        j = axon("check", program(low="n + )"))
        expect("syntax error in an imported module", (j["errors"][0].get("line"), os.path.basename(j["errors"][0].get("file", ""))) == (11, "low.axs"), j)
        expect("the summary names the file", "low.axs" in j["summary"], j)
        j = axon("test", program(low="n - 1", low_t="0", top_t="3"))
        expect("counterexample in an imported module", found(j, "fn:low.up") == (10, "low.axs"), j)
        j = axon("test", program(top="h + n + 1"))
        expect("failing test in the main module", found(j, "test:top_test") == (12, ""), j)
        j = axon("test", program(low_t="7"))
        expect("failing test in an imported module", found(j, "test:low:low_test") == (13, "low.axs"), j)
        for op, a, b in [("&&", "true", "n > 0"), ("||", "n > 5", "n > 0"), ("==", "n", "3"), ("!=", "n", "4"), ("<=", "n", "3"), (">=", "n", "3")]:
            p = os.path.join(d, "one.axs")
            open(p, "w").write(f"fn f(n: Int) -> Bool {{\n    {a}\n        {op} {b}\n}}\ntest t: f(3)\n")
            j = axon("test", p); expect(f"a line starting with {op}", j["ok"], j)
        open(p, "w").write("pub type Kind = Big | Small\ntest t: Big != Small\n")
        j = axon("test", p); expect("pub type", j["ok"], j)
        open(p, "w").write('fn f(s: Str) -> Str {\n    let a = s\n        + "b"\n        + "c"\n    a\n}\ntest t: f("a") == "abc"\n')
        j = axon("test", p); expect("lines starting with +", j["ok"], j)
    print(json.dumps({"ok": not BAD, "checks": N[0], "failures": BAD, "summary":
                      f"FAIL: {', '.join(b['case'] for b in BAD)}" if BAD else
                      f"OK: {N[0]} checks of lines and files in programs of several modules"}, indent=2, ensure_ascii=False))
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.exit(main())
