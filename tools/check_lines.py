#!/usr/bin/env python3
"""Programs of several files: diagnostics point at the right place (v0.97), named arguments and import order work (v0.99).

Every error has the line in its own file; an error in an imported module also names the `file`. Until v0.96 the
main module of a program with imports had no lines at all, and the line of an imported module came without its file.
Also: a line that starts with `&&`, `==`, `+`, ... continues the previous one, as rustfmt writes it.

From v0.65 to v0.98 named arguments of a call into another module were read by position, without any error, and a module
imported again after a module that imports it too was loaded twice: "defined twice", in a correct program.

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
        open(os.path.join(d, "names.axs"), "w").write("type P { x: Int, y: Int }\ntype N = N(list: Int, get: Int)\n"
            "pub fn sub(a: Int, b: Int, c: Int) -> Int\nrequires a < 99 && b < 99 && c < 99 && a > -99 && b > -99 && c > -99\n{ a - b * 10 + c * 100 }\n"
            "pub fn odd(list: Int, get: Int) -> Int { if list > get { 1 } else { 0 } }\n")
        for what, e in [("all named", "names.sub(c: 3, b: 2, a: 1) == 281"), ("mixed", "names.sub(1, c: 3, b: 2) == 281"), ("the first one last", "names.sub(2, 3, a: 1) == 281"),
                        ("fields", "names.P(y: 1, x: 2).x == 2"), ("parameters named like builtins", "names.odd(get: 1, list: 2) == 1"),
                        ("fields named like builtins", "names.N(get: 1, list: 2) == names.N(2, 1)")]:
            open(p, "w").write(f"import names\ntest t: {e}\n")
            j = axon("test", p); expect(f"named arguments across modules: {what}", j["ok"], j)
        for e in ("names.sub(q: 1, b: 2, c: 3) == 1", "names.P(x: 1, x: 2).x == 1", "names.P(x: 1, z: 2).x == 1"):
            open(p, "w").write(f"import names\ntest t: {e}\n")
            j = axon("check", p); expect(f"refused: {e}", not j["ok"], j)
        open(p, "w").write("import names\nfn f(a: Int, b: Int) -> names.P { names.P(b, a) }\nfn g(x: Int, y: Int) -> names.P { names.P(y, x) }\n")
        j = axon("check", p); expect("a plausible swap is reported across modules", [w["code"] for w in j["warnings"]] == ["W_NAMED_REQUIRED"], j)
        def write(name, text): open(os.path.join(d, name), "w").write(text)
        write("base.axs", "type P { x: Int }\npub fn g(x: Int) -> Int { x }\n")
        write("mid.axs", "import base\npub fn f(p: base.P) -> Int { base.g(p.x) }\n")
        write("deep.axs", "import mid\nimport base\npub fn d(x: Int) -> Int { mid.f(base.P(x)) }\n")
        for order in (("mid", "base"), ("base", "mid"), ("deep", "mid", "base"), ("base", "deep", "mid"), ("mid", "deep", "base")):
            write("one.axs", "".join(f"import {m}\n" for m in order) + "test t: mid.f(base.P(3)) == base.g(3)\n")
            j = axon("test", p); expect(f"imports in the order {', '.join(order)}", j["ok"], j)
        write("one.axs", "import mid\nfn a(x: Int) -> Int { x }\nfn a(x: Int) -> Int { x + 1 }\n")
        j = axon("check", p); expect("a function that really is defined twice", j["errors"][0]["code"] == "E_DUPLICATE", j)
        expect("... with the line of the second one", j["errors"][0].get("line") == 3, j)
        write("dup.axs", "type T = A | B\n\ntype T = C\n")
        write("one.axs", "import dup\nfn a(x: Int) -> Int { x }\n")
        j = axon("check", p); e = j["errors"][0]
        expect("... and with its file in an imported module", (e["code"], e.get("line"), os.path.basename(e.get("file") or "")) == ("E_DUPLICATE", 3, "dup.axs"), j)
        write("base2.axs", 'pub fn bad(x: Int) -> Int\nrequires x > 0\n{ x + "a" }\n')
        write("one.axs", "import base2\nfn ok(x: Int) -> Int\nrequires x > 0 && x < 9\nensures result > 0\n{ base2.bad(x) }\nfn top(x: Int) -> Int\nrequires x > 0 && x < 9\nensures result > 0\n{ ok(x) }\n")
        for cmd in ("test", "verify"):
            j = axon(cmd, p); expect(f"{cmd}: callers of a function with errors are not run", not j["ok"] and "E_INTERNAL" not in json.dumps(j) and not j.get("counterexamples"), j)
        j = axon("verify", p); expect("verify again: still not OK", not j["ok"], j)
        write("base2.axs", "pub fn bad(x: Int) -> Int\nrequires x > 0\n{ x - 1 }\n")
        j = axon("verify", p); expect("verify after the repair: the skipped callers are tested now", len(j.get("counterexamples", [])) == 2, j)
        # v0.101: names in an imported module. A parameter hides a function of the module; a function used as a value is found; a private one is not
        write("lib.axs", "fn twice(x: Int) -> Int { x * 2 }\npub fn go(xs: List<Int>, twice: Fn(Int) -> Int) -> List<Int> { xs.map(|x| twice(x)) }\n"
              "pub fn doubled(xs: List<Int>) -> List<Int> { xs.map(twice) }\npub type R { twice: Int }\npub fn part(r: R) -> Int { r.twice }\n"
              "pub fn same(twice: Int) -> Int\nrequires twice < 9\nensures result == twice\n{ twice }\n")
        for what, e in [("a parameter named like a function of its module", "lib.go([1], |x| x + 5) == [6]"), ("a function of the module as a value", "lib.doubled([1, 2]) == [2, 4]"),
                        ("a field named like a function", "lib.part(lib.R(twice: 7)) == 7"), ("... and in contracts", "lib.same(3) == 3")]:
            write("one.axs", f"import lib\ntest t: {e}\n")
            j = axon("test", p); expect(f"imported module: {what}", not j.get("errors") and not j.get("failed_tests"), j)
        write("one.axs", "import lib\ntest t: [1].map(lib.twice) == [2]\n")
        j = axon("check", p); expect("a private function as a value is refused", j.get("errors", [{}])[0].get("code") == "E_PRIVATE", j)
        # v0.101: the hash of a function depends on every function that it reaches, also in a cycle, and on nothing else
        def hashes(a="1", order="ab", names=("a", "b", "c")):
            x, y, z = names
            f = {"a": f"fn {x}(n: Int) -> Int\nrequires n >= 0 && n < 50\n{{ if n == 0 {{ {a} }} else {{ {y}(n - 1) }} }}\n",
                 "b": f"fn {y}(n: Int) -> Int\nrequires n >= 0 && n < 50\nensures result > 0\n{{ if n == 0 {{ 1 }} else {{ {z}(n - 1) }} }}\n"
                      f"fn {z}(n: Int) -> Int\nrequires n >= 0 && n < 50\n{{ if n == 0 {{ 2 }} else {{ {x}(n - 1) }} }}\n"}
            write("one.axs", "".join(f[k] for k in order))
            h = axon("check", p)["functions"]; return [h[n] for n in names]
        h = hashes()
        expect("mutual recursion: a change reaches every function of the cycle", not set(h) & set(hashes(a="0")), h)
        expect("mutual recursion: the order of the definitions does not matter", h == hashes(order="ba"), h)
        expect("mutual recursion: names do not matter", h == hashes(names=("z", "m", "k")), h)
        hashes(); axon("verify", p); hashes(a="0"); j = axon("verify", p)
        expect("verify finds what a change breaks elsewhere in the cycle", "b" in [c["fn"] for c in j.get("counterexamples", [])], j)
        for last in ("Int", "Str"):
            write("one.axs", "".join(f"type T{i} {{ x: T{i + 1} }}\n" for i in range(1, 12)) + f"type T12 {{ v: {last} }}\nfn same(a: T1, b: T1) -> Str {{ if a == b {{ \"same\" }} else {{ show(a) }} }}\n")
            h = (h if last == "Str" else []) + [axon("hash", p)["hashes"]["same"]]
        expect("a change twelve types deep reaches the hash", h[0] != h[1], h)
        write("get.axs", "fn get(n: Int) -> Int { n }\ntest t: get(2) == 2\n")
        r = subprocess.run([sys.executable, os.path.join(os.environ.get("AXON_ROOT", ROOT), "axon.py"), "context", os.path.join(d, "get.axs"), "get"], capture_output=True, text=True)
        expect("a function named like a builtin can be named on the command line", r.returncode == 0, r.stdout)
    print(json.dumps({"ok": not BAD, "checks": N[0], "failures": BAD, "summary":
                      f"FAIL: {', '.join(b['case'] for b in BAD)}" if BAD else
                      f"OK: {N[0]} checks of lines, files, names, import order and hashes in programs of several modules"}, indent=2, ensure_ascii=False))
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.exit(main())
