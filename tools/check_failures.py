#!/usr/bin/env python3
"""`try f(x)` and `fails if` (v0.111): a failure is a value where the caller wants it, and a function fails exactly where it says so, for every tool.

usage: python3 tools/check_failures.py [--cargo]      exit 0 iff everything holds; --cargo also compiles the programs and runs their tests in Rust
AXON_ROOT=DIR tests another checkout. tools/prove_fail_fuzz.py asks the prover about random functions that fail."""
import concurrent.futures as cf, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402

H = "fn half(n: Int) -> Int\n  effects fail\n  fails if n % 2 != 0\n{ if n % 2 != 0 { fail(\"odd\") }\n  n / 2 }\n"
E = "type Err1 = Low(by: Int) | Shut\nfn take(have: Int, n: Int) -> Int\n  effects fail Err1\n  requires have >= 0 && n >= 0\n  fails if n > have\n  ensures result == have - n\n{ if n > have { fail(Low(n - have)) }\n  have - n }\n"
GOOD = {  # programs whose tests all pass
    "values": H + "test a: (try half(4)) == Ok(2)\ntest b: (try half(3)) == Err(\"odd\")\ntest c: (try half(4)) != Err(\"odd\")",
    "match": H + "fn f(n: Int) -> Int { match try half(n) { Ok(v) => v, Err(e) => e.len() } }\ntest a: f(8) == 4 && f(7) == 3",
    "nested patterns": E + "fn f(n: Int) -> Int { match try take(5, n) { Ok(0) => 100, Ok(v) if v > 3 => 50, Ok(v) => v, Err(Low(1)) => -1, Err(Low(k)) => -k * 10, Err(Shut) => 0 } }\n"
                       "test a: f(5) == 100 && f(1) == 50 && f(3) == 2 && f(6) == -1 && f(8) == -30",
    "if let and let else": H + "fn f(n: Int) -> Int {\n  if let Err(e) = try half(n) { return -e.len() }\n  let Ok(a) = try n.half() else { return 0 }\n  a\n}\ntest a: f(6) == 3 && f(5) == -3",
    "passed on by itself": H + "fn f(n: Int) -> Int\n  effects fail\n  fails if n % 4 != 0\n{ half(half(n)) + 1 }\ntest a: f(8) == 3\ntest b fails fail: f(6)\ntest c: (try f(6)) == Err(\"odd\")",
    "one failure as another": H + E + "fn f(n: Int) -> Int\n  effects fail Err1\n{ match try half(n) { Ok(v) => take(5, v), Err(_) => fail(Shut) } }\ntest a: (try f(4)) == Ok(3)\ntest b: (try f(3)) == Err(Shut)\ntest c: (try f(14)) == Err(Low(2))",
    "in a loop": H + "fn f(xs: List<Int>) -> (Int, List<Str>) {\n  var good = 0\n  var bad: List<Str> = []\n  for x in xs {\n    match try half(x) {\n      Ok(v) => { good += v }\n      Err(e) => { bad = bad.push(e + to_str(x)) }\n    }\n  }\n  (good, bad)\n}\n"
                     "test a: f([2, 3, 4, 5]) == (3, [\"odd3\", \"odd5\"])",
    "Unit": "fn check(n: Int) -> Unit\n  effects fail\n  fails if n < 0\n{ if n < 0 { fail(\"negative\") } }\nfn f(n: Int) -> Bool { match try check(n) { Ok(_) => true, Err(_) => false } }\ntest a: f(1) && !f(-1)",
    "in a contract": H + "fn f(n: Int) -> Bool\n  ensures result == ((try half(n)) == Ok(n / 2))\n{ n % 2 == 0 }\ntest a: f(4) && !f(5)",
    "Result as a type": H + "fn f(n: Int) -> Result<List<Int>, Str> {\n  let Ok(v) = try half(n) else { return Err(\"no\") }\n  Ok([v, v])\n}\nfn all(xs: List<Int>) -> List<Result<Int, Str>> { xs.map(|x| try half(x)) }\n"
                            "test a: f(4) == Ok([2, 2]) && f(1) == Err(\"no\")\ntest b: all([1, 2]) == [Err(\"odd\"), Ok(1)]\ntest c: to_str(f(1)) == \"(Err \\\"no\\\")\"",
    "a generic function": "fn first<T>(xs: List<T>) -> T\n  effects fail\n  fails if xs.len() == 0\n{ if xs.len() == 0 { fail(\"empty\") }\n  xs[0] }\nfn f(n: Int) -> (Int, Str) {\n  let a = match try first([n, 2]) { Ok(v) => v, Err(_) => 0 }\n"
                          "  let e: List<Str> = []\n  let b = match try first(e) { Ok(v) => v, Err(m) => m }\n  (a, b)\n}\ntest a: f(7) == (7, \"empty\")",
    "tail calls": "fn down(xs: List<Int>, k: Int) -> Int\n  effects fail\n  requires k >= 0 && k <= xs.len()\n  fails if xs[k..].any(|x| x < 0)\n  ensures result >= k\n{ if k == xs.len() { return k }\n  if xs[k] < 0 { fail(\"negative\") }\n  down(xs, k + 1) }\n"
                  "test a: down([1, 2, 3], 0) == 3\ntest b fails fail: down([1, -2, 3], 0)",
    "a tail call that hides the failure": "fn down(xs: List<Int>, k: Int) -> Int\n  effects fail\n  requires k >= 0 && k <= xs.len()\n  fails if k == 0 && xs.len() > 2\n{ if k == xs.len() { return k }\n  if xs[k] < 0 { fail(\"negative\") }\n  down(xs, k + 1) }\ntest a fails E_FAILS: down([1, 2, 3], 0)\ntest b fails E_FAILS: down([1, -2], 0)",
    "returns where it says that it fails": "fn f(n: Int) -> Int\n  effects fail\n  fails if n > 5\n{ if n > 6 { fail(\"x\") }\n  n }\ntest a fails E_FAILS: f(6)\ntest b fails fail: f(7)\ntest c: f(5) == 5",
    "fails where it does not say so": "fn f(n: Int) -> Int\n  effects fail\n  fails if n > 5\n{ if n > 4 { fail(\"x\") }\n  n }\ntest a fails E_FAILS: f(5)\ntest b fails E_FAILS: (try f(5)) == Err(\"x\")",
    "several conditions": "fn f(n: Int, xs: List<Int>) -> Int\n  effects fail\n  fails if n < 0 || n >= xs.len()\n  fails if xs[n] == 0\n{ if n < 0 || n >= xs.len() { fail(\"place\") }\n  if xs[n] == 0 { fail(\"zero\") }\n  10 / xs[n] }\n"
                          "test a: f(0, [5]) == 2\ntest b: (try f(3, [5])) == Err(\"place\")\ntest c: (try f(0, [0])) == Err(\"zero\")",
    "mistakes are not caught": H + "fn f(xs: List<Int>, n: Int) -> Int\n  effects fail\n  requires n > 0\n{ half(xs[n]) }\nfn g(xs: List<Int>, n: Int) -> Int { match try f(xs, n) { Ok(v) => v, Err(_) => 0 } }\ntest a: g([1, 2], 1) == 1\ntest b fails E_REQUIRES: g([1], 5)\ntest c fails E_REQUIRES: g([1], 0)",
    "effects before the failure stay": "fn f(n: Int) -> Int\n  effects fs, fail\n  fails if n > 1\n{ write_file(\"log\", to_str(n))\n  if n > 1 { fail(\"big\") }\n  n }\nfn g(n: Int) -> Int\n  effects fs\n{ let r = try f(n)\n  match r { Ok(v) => v, Err(e) => e.len() + read_file(\"log\").unwrap_or(\"\").len() } }\ntest a: g(1) == 1 && g(2) == 4",
    "types called T, E and T0": "type E = Bad(n: Int)\ntype T = X\ntype T0 = Y\nfn g(n: Int) -> Int\n  effects fail E\n{ if n > 3 { fail(Bad(n)) }\n  n }\nfn f(n: Int) -> (Int, T0) { match try g(n) { Ok(v) => (v, Y), Err(Bad(k)) => (k * 2, Y) } }\ntest a: f(1) == (1, Y) && f(4) == (8, Y)",
    "names called try and fails": "fn f(try: Int) -> Int {\n  let fails = try + 1\n  if fails > try { fails } else { try }\n}\ntest a: f(3) == 4",
    "a type Result of its own": "type Result = Ok(v: Int) | Err(why: Str) | Later\nfn f(n: Int) -> Result { if n > 0 { Ok(n) } else { Later } }\ntest a: f(1) == Ok(1) && f(0) == Later && Err(\"x\") != Later",
    "trim": "test a: \" \\t a b\\r\\n\".trim() == \"a b\" && \"\\n\".trim() == \"\"\ntest b: \"x\\n\".trim().len() == 1",
}
BAD = {  # what is refused: (code, what the message or the fix says, program)
    "match without try": ("E_TYPE", "match try half(...)", H + "fn f(n: Int) -> Int { match half(n) { Ok(v) => v, Err(e) => 0 } }"),
    "a block": ("E_SYNTAX", "match try f(x)", H + "fn f(n: Int) -> Int { try { half(n) } }"),
    "`?`": ("E_SYNTAX", "goes to the caller by itself", H + "fn f(n: Int) -> Int effects fail { half(n)? }"),
    "a call that cannot fail": ("E_EFFECT", "'id' cannot fail", "fn id(n: Int) -> Int { n }\nfn f(n: Int) -> Int { match try id(n) { Ok(v) => v, Err(e) => 0 } }"),
    "an index": ("E_SYNTAX", "check it before", "fn f(xs: List<Int>) -> Int { match try xs[0] { Ok(v) => v, Err(e) => 0 } }"),
    "an argument that fails": ("E_EFFECT", "compute the argument first", H + "fn f(n: Int) -> Int effects fail { match try half(half(n)) { Ok(v) => v, Err(e) => 0 } }"),
    "a case is missing": ("E_NONEXHAUSTIVE", "does not handle: Err", H + "fn f(n: Int) -> Int { match try half(n) { Ok(v) => v } }"),
    "a case is missing in a nested pattern": ("E_NONEXHAUSTIVE", "Err", H + "fn f(n: Int) -> Int { match try half(n) { Ok(0) => 1, Ok(v) => v } }"),
    "used as the value": ("E_TYPE", "take the value out", H + "fn f(n: Int) -> Int { try half(n) }"),
    "own Result": ("E_DUPLICATE", "rename it", "type Result = Ok(v: Int) | Bad\n" + H + "fn f(n: Int) -> Int { match try half(n) { Ok(v) => v, Err(e) => 0 } }"),
    "Result with one argument": ("E_TYPE_SYNTAX", "Result<Int, Str>", "fn f(n: Int) -> Result<Int> { Ok(n) }"),
    "a clause without the effect": ("E_EFFECT", "effects fail", "fn f(n: Int) -> Int\n  fails if n < 0\n{ n }"),
    "a clause without a condition": ("E_SYNTAX", "fails if n < 0", "fn f(n: Int) -> Int\n  fails Str\n{ n }"),
    "a clause about the result": ("E_UNBOUND", "about the parameters", H + "fn f(n: Int) -> Int effects fail fails if result < 0 { half(n) }"),
    "a clause that fails": ("E_IMPURE_CONTRACT", "try f(x)", H + "fn f(n: Int) -> Int\n  effects fail\n  fails if half(n) > 3\n{ half(n) }"),
    "nobody handles it": ("E_EFFECT", "effects fail", H + "fn f(n: Int) -> Int { half(n) }"),
    "the wrong error": ("E_EFFECT", "fails with", H + E + "fn f(n: Int) -> Int effects fail Err1 { half(n) }"),
}
L = "  requires n >= -99 && n <= 99\n"
PROVE = {  # programs with a function f, and what `prove` has to say about it
    "exact": (H + "fn f(n: Int) -> Int\n" + L + "  effects fail\n  fails if n % 2 != 0\n{ half(n) }", "proved"),
    "a condition too few": (H + "fn f(n: Int) -> Int\n" + L + "  effects fail\n  fails if n % 4 == 1\n{ half(n) }", "refuted"),
    "a condition too many": ("fn f(n: Int) -> Int\n" + L + "  effects fail\n  fails if n > 3\n{ if n > 4 { fail(\"x\") }\n  n }", "refuted"),
    "what the caller gets": (E + "fn f(n: Int) -> Int\n  requires n >= 0\n  ensures result == (if n > 5 { -1 } else { 5 - n })\n{ match try take(5, n) { Ok(v) => v, Err(_) => -1 } }", "proved"),
    "what the caller does not get": (E + "fn f(n: Int) -> Int\n  requires n >= 0\n  ensures result == (if n > 4 { -1 } else { 5 - n })\n{ match try take(5, n) { Ok(v) => v, Err(_) => -1 } }", "refuted"),
    "after a failure nothing goes wrong": ("fn f(n: Int) -> Int\n  effects fail\n  ensures result <= 6\n{ if n > 5 { fail(\"x\") }\n  n + 1 }", "proved"),
    "before a failure it does": ("fn f(n: Int) -> Int\n  effects fail\n  ensures result <= 6\n{ let m = n + 1\n  if n > 5 { fail(\"x\") }\n  m }", "refuted"),
    "in the value of the failure": ("fn f(n: Int) -> Int\n  effects fail\n  ensures result <= 5\n{ if n > 5 { fail(\"x\" + to_str(n + 1)) }\n  n }", "refuted"),
    "`requires` of a call under try": (E + "fn f(n: Int) -> Bool\n  ensures result || n > 5\n{ match try take(5, n) { Ok(_) => true, Err(_) => false } }", "refuted"),
    "an operand that is not reached": (H + "fn f(n: Int) -> Bool\n" + L + "  effects fail\n  fails if n > 0 && n % 2 != 0\n{ n > 0 && half(n) > 3 }", "proved"),
    "an Option": ("fn f(o: Option<Int>) -> Int\n  effects fail\n  fails if o == None\n  ensures o == Some(result)\n{ match o { Some(v) => v, None => fail(\"none\") } }", "proved"),
    "a solver that gives up with an error": ("fn f(y: List<Int>) -> (Int, Int)\n  ensures result == (y[0], (0 - 1))\n  ensures result == ((if false { 2 } else { 3 } * y.len()), y.len())\n{ ((if false { 2 } else { 3 } * y.len()), y.len()) }", "unbounded"),
    "a recursion": ("fn f(n: Int) -> Int\n  effects fail\n  requires n >= 0\n  fails if n > 5\n{ if n == 0 { 0 } else { if n > 5 { fail(\"x\") }\n  f(n - 1) } }", "unbounded"),
}
HASH = [  # two programs, a function, does its hash change?
    (H + "fn f(n: Int) -> Int effects fail { half(n) }", H.replace("  fails if n % 2 != 0\n", "") + "fn f(n: Int) -> Int effects fail { half(n) }", True),  # `half` promises less
    (H, H.replace("(n: Int)", "(k: Int)").replace("n %", "k %").replace("n /", "k /"), False),
    (H, H.replace("fails if n % 2 != 0", "fails if n % 2 == 1"), True),
]
fails, n = [], 0


def expect(name, ok, got=None):
    global n
    n += 1
    if not ok: fails.append({"check": name, "got": str(got)[:400]})


def cli(*a):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), *a], capture_output=True, text=True); i = 0 if p.stdout.startswith("{") else p.stdout.find("\n{") + 1
    try: return {**json.loads(p.stdout[i:]), "all": p.stdout}
    except ValueError: return {"text": p.stdout + p.stderr}


def cargo(d, x):
    crate = os.path.join(d, "crate_" + re.sub(r"\W+", "_", x[0])); f = crate + ".axs"
    with open(f, "w") as fh: fh.write(x[1])
    r = cli("rust", f, crate)
    if not r.get("ok"): return x[0], False, r
    p = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=crate, capture_output=True, text=True, env={**os.environ, "CARGO_BUILD_JOBS": "2"}); shutil.rmtree(os.path.join(crate, "target"), ignore_errors=True)
    return x[0], p.returncode == 0, p.stdout[-300:] + p.stderr[-600:]


def main():
    with tempfile.TemporaryDirectory() as d, cf.ThreadPoolExecutor(8) as ex:
        def write(name, src):
            p = os.path.join(d, name)
            with open(p, "w") as f: f.write(src)
            return p
        path = lambda i, k, src: write(f"{k}{i}.axs", src + "\n")
        for name, r in zip(GOOD, ex.map(lambda x: cli("test", path(x[0], "g", x[1])), enumerate(GOOD.values()))):
            expect(f"runs: {name}", not r.get("errors") and not r.get("failed_tests") and "unit tests passed" in r.get("summary", "") and " 0/0 unit" not in r["summary"], r)
            bad = [c for c in r.get("counterexamples", []) if c["error"]["code"] not in ("E_OVERFLOW", "E_REQUIRES", *(["E_FAILS"] if "E_FAILS" in GOOD[name] else []))]
            expect(f"random values: {name}", not bad, bad)
            expect(f"no internal names: {name}", not re.search(r"(Ok|Err|Result|T|E)__\w", r.get("all", "")), r.get("all"))
        for (name, (code, word, _)), r in zip(BAD.items(), ex.map(lambda x: cli("check", path(x[0], "b", x[1][2])), enumerate(BAD.values()))):
            e = (r.get("errors") or [{}])[0]
            expect(f"refused: {name}", len(r.get("errors", [])) == 1 and e.get("code") == code and word in e.get("message", "") + str(e.get("fix")) and e.get("line") and "__" not in str(e), r)
        import axon_surface
        for name, src in GOOD.items():  # the core notation can be read back
            back = A.load("\n".join(A.show(f) for f in axon_surface.translate(src))); ck = A.Checker(back); ck.check()
            expect(f"core notation: {name}", not ck.errors, ck.errors)
        r = cli("check", write("i.axs", H + "fn f(n: Int) -> Int {\n  try half(n)\n  n\n}\n")); w = [x for x in r.get("warnings", []) if x["code"] == "W_FAILURE_IGNORED"]; expect("an ignored failure is a warning", len(w) == 1 and w[0]["line"] == 7, r)
        # modules: the failure of another module, with its own type
        write("shop.axs", "module shop\n\ntype Problem = Few(by: Int) | Shut\n\npub fn take(have: Int, n: Int) -> Int\n  effects fail Problem\n  fails if n > have\n{ if n > have { fail(Few(n - have)) }\n  have - n }\n\npub fn safe(n: Int) -> Result<Int, Problem> { try take(3, n) }\n")
        m = write("main.axs", "module main\n\nimport shop\n\nfn f(n: Int) -> Int { match try shop.take(5, n) { Ok(v) => v, Err(shop.Few(k)) => -k, Err(shop.Shut) => 0 } }\nfn g(n: Int) -> Result<Int, shop.Problem> { shop.safe(n) }\n\ntest a: f(2) == 3 && f(7) == -2\ntest b: g(1) == Ok(2) && g(5) == Err(shop.Few(2))\n")
        r = cli("test", m); expect("modules", not r.get("failed_tests") and not r.get("errors") and "2/2 unit" in r["summary"], r)
        r = cli("run", m, "g", "5"); expect("run shows the value", r.get("result") == "(Err (Few 2))" and "Result<" in r.get("type", ""), r)
        r = cli("context", m, "f"); expect("context shows the condition", "(fails (> n have))" in str(r), r)
        # diff
        old = write("o.axs", E); same = write("s.axs", E.replace("fails if n > have", "fails if have < n")); other = write("d.axs", E.replace("fails if n > have", "fails if n >= have")); less = write("l.axs", E.replace("  fails if n > have\n", ""))
        r = cli("diff", old, other, "--spec-gate"); c = (r.get("contracts") or [{}])[0]; expect("diff: another condition", not r["ok"] and c.get("verdict") == "different" and c["example"]["have"] == c["example"]["n"] and c["example"]["now"] == "fails", r)
        r = cli("diff", old, less, "--spec-gate"); expect("diff: no condition any more", not r["ok"] and r["contracts"][0]["verdict"] == "weakened", r)
        r = cli("diff", less, old, "--spec-gate"); expect("diff: a new condition", r["ok"] and r["contracts"][0]["verdict"] == "strengthened", r)
        for i, (a, b, change) in enumerate(HASH):
            f = "f" if "fn f" in a else "half"; h = [A.Hasher(A.load(x, surface=True)).h(f) for x in (a, b)]; expect(f"hash {i}", (h[0] != h[1]) == change, h)
        import axon_smt
        if axon_smt.z3 is not None:
            r = cli("diff", old, same, "--spec-gate"); expect("diff: the same condition in other words", r["ok"] and r["contracts"][0]["verdict"] == "equivalent", r)
            for name, r in zip(PROVE, ex.map(lambda x: cli("prove", path(x[0], "p", x[1][0])), enumerate(PROVE.values()))):
                got = next((f for f in r.get("functions", []) if f["fn"] == "f"), r); expect(f"prove: {name}", got.get("status") == PROVE[name][1] and not str(got.get("reason")).startswith("internal"), got)
        if "--cargo" in sys.argv:
            with cf.ThreadPoolExecutor(4) as ex2:
                for name, ok, out in ex2.map(lambda x: cargo(d, x), GOOD.items()): expect(f"rust: {name}", ok, out)
                r = cli("rust", m, os.path.join(d, "mods")); p = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=os.path.join(d, "mods"), capture_output=True, text=True); expect("rust: modules", p.returncode == 0, p.stdout[-200:] + p.stderr[-600:])
    print(json.dumps({"ok": not fails, "summary": f"{'FAIL' if fails else 'OK'}: {n - len(fails)}/{n} checks of failures", "failures": fails[:12]}, indent=1)); return 1 if fails else 0


if __name__ == "__main__": sys.exit(main())
