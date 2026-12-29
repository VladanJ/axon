#!/usr/bin/env python3
"""Invariants of types (v0.109): a value that breaks one can not be made, wherever the code is, and every tool knows it.

usage: python3 tools/check_invariants.py [--cargo]      exit 0 iff everything holds; --cargo also compiles the programs and runs their tests in Rust
AXON_ROOT=DIR tests another checkout."""
import concurrent.futures as cf, json, os, random, re, shutil, subprocess, sys, tempfile, time

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402

R = "type R { lo: Int, hi: Int } invariant lo <= hi\n"
B = "fn sum(xs: List<Int>) -> Int { var t = 0\n for x in xs { t += x }\n t }\ntype B { xs: List<Int>, total: Int }\n  invariant total == sum(xs)\n"
S = "type S = C(r: Int) invariant r > 0 | Q(w: Int, h: Int)\n    invariant w > 0\n    invariant h > w\n  | E\n"
T = "\ntest t fails E_TYPE_INVARIANT: "
GOOD = {  # programs whose tests all pass
    "a record": R + "fn f(a: Int) -> R { R(lo: a, hi: a) }\ntest a: f(1).hi == 1" + T + "R(lo: 2, hi: 1)",
    "in a function whose result is not read": R + "fn f(a: Int) -> Int { let r = R(lo: a, hi: 0)\n a }\ntest a: f(0) == 0" + T + "f(1)",
    "in the branch that runs only": R + "fn f(a: Int) -> Int { if a > 0 { 1 } else { R(lo: 1, hi: a).lo } }\ntest a: f(3) == 1" + T + "f(0)",
    "constructors of a sum type": S + "test a: Q(w: 1, h: 2) != E" + T + "C(0)\ntest u fails E_TYPE_INVARIANT: Q(w: 1, h: 1)\ntest v fails E_TYPE_INVARIANT: Q(w: 0, h: 1)",
    "with a function": B + "test a: B([1, 2], 3).total == 3" + T + "B([1, 2], 4)",
    "`|` of numbers in parentheses": "type M = A(n: Int) invariant (n | 1) == 3 | Z\ntest a: A(2) != Z" + T + "A(4)",
    "`|` in a lambda": "type M = A(xs: List<Int>) invariant xs.all(|x| x > 0) | Z\ntest a: A([1]) != Z" + T + "A([0])",
    "a quantifier": "type M { xs: List<Int> } invariant forall i in 1..xs.len(): xs[i - 1] <= xs[i]\ntest a: M([1, 1, 2]).xs.len() == 3" + T + "M([2, 1])",
    "fields that are called like builtins": "type M { min: Int, max: Int, len: Int, list: List<Int>, result: Int }\n  invariant min <= max && len == list.len() && result >= min\n"
                                          "test a: M(min: 1, max: 2, len: 1, list: [7], result: 1).len == 1" + T + "M(min: 1, max: 2, len: 2, list: [7], result: 1)",
    "a field that is called like a function": "fn size(xs: List<Int>) -> Int { xs.len() }\ntype M { xs: List<Int>, size: Int } invariant size == size(xs)\ntest a: M([4], 1).size == 1" + T + "M([4], 2)",
    "a generic type": "type M<T> { xs: List<T>, n: Int } invariant n == xs.len()\nfn f(a: Str) -> M<Str> { M([a, a], 2) }\ntest a: f(\"x\").n == 2" + T + "M([true], 2)",
    "a match": "type M { a: Option<Int>, b: Int } invariant match a { Some(v) => v == b, None => b == 0 }\ntest a: M(Some(3), 3) != M(None, 0)" + T + "M(None, 1)",
    "a type in a type": R + "type M { r: R, n: Int } invariant n >= r.lo && n <= r.hi\ntest a: M(R(lo: 1, hi: 3), 2).n == 2" + T + "M(R(lo: 1, hi: 3), 4)\ntest u fails E_TYPE_INVARIANT: M(R(lo: 3, hi: 1), 2)",
    "a tree in order": "type Tr = Leaf | Node(l: Tr, v: Int, r: Tr) invariant below(l, v) && above(r, v)\n"
                       "fn below(t: Tr, k: Int) -> Bool { match t { Leaf => true, Node(l, v, r) => v < k && below(l, k) && below(r, k) } }\n"
                       "fn above(t: Tr, k: Int) -> Bool { match t { Leaf => true, Node(l, v, r) => v > k && above(l, k) && above(r, k) } }\n"
                       "fn put(t: Tr, k: Int) -> Tr { match t { Leaf => Node(l: Leaf, v: k, r: Leaf), Node(l, v, r) => if k < v { Node(l: put(l, k), v: v, r: r) } else if k > v { Node(l: l, v: v, r: put(r, k)) } else { t } } }\n"
                       "test a: put(put(Leaf, 2), 1) == Node(l: Node(l: Leaf, v: 1, r: Leaf), v: 2, r: Leaf)" + T + "Node(l: Node(l: Leaf, v: 3, r: Leaf), v: 2, r: Leaf)",
    "a mistake in the invariant is that mistake": "type M { a: Int, b: Int } invariant a / b > 0\ntest a: M(a: 4, b: 2).a == 4\ntest t fails E_REQUIRES: M(a: 4, b: 0)",
    "a rule about Float": "type M { x: Float } invariant x >= 0.0 && x <= 1.0\ntest a: M(0.5).x == 0.5" + T + "M(1.5)",
}
BAD = {  # code of the first error, a word of its message or fix, program
    "not Bool": ("E_TYPE", "Bool", "type M { a: Int } invariant a + 1"),
    "an unknown name": ("E_UNBOUND", "b", "type M { a: Int } invariant b > 1"),
    "impure": ("E_IMPURE_CONTRACT", "io", "fn p(a: Int) -> Bool effects io { print(a)\n true }\ntype M { a: Int } invariant p(a)"),
    "needs itself": ("E_FORM", "makes a value", "type M { a: Int } invariant M(1).a == a"),
    "needs itself in a function": ("E_FORM", "in 'h'", "fn g(a: Int) -> Bool { h(a) == 1 }\nfn h(a: Int) -> Int { M(a).a }\ntype M { a: Int } invariant g(a)"),
    "no fields": ("E_FORM", "no fields", "type M = A(n: Int) | B invariant 1 > 0"),
    "inside the braces": ("E_SYNTAX", "close the fields first", "type M { a: Int, invariant a > 0 }"),
    "`where`": ("E_SYNTAX", "write `invariant`", "type M { a: Int } where a > 0"),
    "a hole": ("E_FORM", "hole", "type M { a: Int } invariant a > ??"),
    "an order that T may not have": ("E_TYPE", "type parameter", "type M<T> { a: T, b: T } invariant a < b"),
}
PROVE = {  # program, function, status
    "taken for granted": (R + "fn f(r: R) -> Int requires r.lo >= 0 ensures result >= 0 { r.hi - r.lo }", "proved"),
    "not a rule, not granted": ("type R { lo: Int, hi: Int }\nfn f(r: R) -> Int requires r.lo >= 0 && r.hi >= 0 ensures result >= 0 { r.hi - r.lo }", "refuted"),
    "has to be shown": (R + "fn f(r: R) -> R requires r.hi < 100 { R(lo: r.lo, hi: r.hi + 1) }", "proved"),
    "is not there": (R + "fn f(r: R) -> R { R(lo: r.hi, hi: r.lo) }", "refuted"),
    "in a value that nothing reads": (R + "fn f(r: R) -> Int ensures result == 1 { let x = R(lo: r.hi, hi: r.lo)\n 1 }", "refuted"),
    "from a list": (R + "fn f(rs: List<R>) -> Bool requires rs.len() > 0 ensures result { rs[0].lo <= rs[0].hi }", "proved"),
    "of the other constructor only": (S + "fn f(s: S) -> Bool ensures result { match s { C(r) => r > 0, Q(w, h) => h > 1, E => true } }", "proved"),
    "of another constructor": (S + "fn f(s: S) -> Bool ensures result { match s { C(r) => r > 1, Q(w, h) => h > 1, E => true } }", "refuted"),
    "from a call": (R + "fn g(a: Int) -> R requires a < 9 { R(lo: a, hi: a + 1) }\nfn f(a: Int) -> Bool requires a < 5 ensures result { let r = g(a)\n r.lo <= r.hi }", "proved"),
    "from a call whose requires does not hold": (R + "fn g(a: Int) -> R requires a < 9 { R(lo: a, hi: a + 1) }\nfn f(a: Int) -> Bool ensures result { let r = g(a)\n r.lo <= r.hi }", "refuted"),
    "the same function in rule and code": ("fn twice(a: Int) -> Int requires a >= 0 && a < 1000 { a + a }\ntype D { a: Int, b: Int } invariant a >= 0 && a < 1000 && b == twice(a)\n"
                                           "fn f(d: D) -> D ensures result.b == twice(d.a) { D(a: d.a, b: twice(d.a)) }", "proved"),
}
HASH = [  # two programs, a function, does its hash change?
    (R + "fn f(r: R) -> Int { r.lo }", "type R { lo: Int, hi: Int } invariant lo < hi\nfn f(r: R) -> Int { r.lo }", True),
    (R + "fn f(r: R) -> Int { r.lo }", "type Z = R(lo: Int, hi: Int) invariant lo <= hi\nfn f(r: Z) -> Int { r.lo }", False),
    (R + "type M { r: R }\nfn f(m: M) -> M { m }", "type R { lo: Int, hi: Int }\ntype M { r: R }\nfn f(m: M) -> M { m }", True),
    (B + "fn f(b: B) -> B { b }", B.replace("t += x", "t += x + 0") + "fn f(b: B) -> B { b }", True),
    (B + "fn f(b: B) -> B { b }", B.replace("sum(", "total(").replace("fn sum", "fn total") + "fn f(b: B) -> B { b }", False),
    ("type R { lo: Int, hi: Int } invariant lo <= hi invariant hi > 0\nfn f(r: R) -> R { r }", "type R { lo: Int, hi: Int } invariant hi > 0 && lo <= hi\nfn f(r: R) -> R { r }", False),
    (R + "fn f(n: Int) -> Int { n }", "type R { lo: Int, hi: Int }\nfn f(n: Int) -> Int { n }", False),
]
fails, n = [], 0


def expect(name, ok, got=None):
    global n
    n += 1
    if not ok: fails.append({"check": name, "got": str(got)[:400]})


def cli(*a):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), *a], capture_output=True, text=True)
    return json.loads(p.stdout) if p.stdout.startswith("{") else {"text": p.stdout + p.stderr}


def cargo(d, src):
    crate = os.path.join(d, "crate_" + re.sub(r"\W+", "_", src[0])); f = crate + ".axs"
    with open(f, "w") as fh: fh.write(src[1])
    r = cli("rust", f, crate)
    if not r.get("ok"): return src[0], False, r
    p = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=crate, capture_output=True, text=True, env={**os.environ, "CARGO_BUILD_JOBS": "2"}); shutil.rmtree(os.path.join(crate, "target"), ignore_errors=True)
    return src[0], p.returncode == 0, p.stdout[-300:] + p.stderr[-600:]


def main():
    with tempfile.TemporaryDirectory() as d, cf.ThreadPoolExecutor(8) as ex:
        def write(name, src):
            p = os.path.join(d, name)
            with open(p, "w") as f: f.write(src)
            return p
        path = lambda i, k, src: write(f"{k}{i}.axs", src + "\n")
        for name, r in zip(GOOD, ex.map(lambda x: cli("test", path(x[0], "g", x[1])), enumerate(GOOD.values()))):
            tests = [t for t in r.get("failed_tests", [])]
            expect(f"runs: {name}", not r.get("errors") and not tests and "/0 unit" not in r.get("summary", ""), r)
            bad = [c for c in r.get("counterexamples", []) if c["error"]["code"] not in ("E_TYPE_INVARIANT", "E_OVERFLOW", "E_REQUIRES")]
            expect(f"random values: {name}", not bad, bad)
        for (name, (code, word, _)), r in zip(BAD.items(), ex.map(lambda x: cli("check", path(x[0], "b", x[1][2])), enumerate(BAD.values()))):
            e = (r.get("errors") or [{}])[0]
            expect(f"refused: {name}", e.get("code") == code and word in e.get("message", "") + str(e.get("fix")) and e.get("line"), r)
        # the core notation of a type can be read back
        for name, src in GOOD.items():
            import axon_surface
            back = A.load("\n".join(A.show(f) for f in axon_surface.translate(src)))
            expect(f"core notation: {name}", A.INVS and not [e for e in _errors(back)], _errors(back))
        # random values keep the rules, and are not all alike
        for name, src, t in (("computed field", B, ("Adt", "B", ())), ("range", R, ("Adt", "R", ())), ("sum type", S, ("Adt", "S", ())), ("sorted", GOOD["a quantifier"], ("Adt", "M", ()))):
            m = A.load(src, surface=True); r = random.Random(3); vs = [A.gen(t, r) for _ in range(200)]
            expect(f"generator: {name}", all(A.valid(m, v) for v in vs) and len({A.vshow(v) for v in vs}) > 20, len({A.vshow(v) for v in vs}))
        # a clock that jumps, or a computer that sleeps, changes nothing (v0.116): the generator counts only the time that it computes
        class Jumps:
            now = 0.0
            def __getattr__(self, n): return getattr(time, n)
            def time(self): self.now += 3.0; return self.now
            monotonic = perf_counter = time
        m = A.load(S, surface=True); some = lambda: [A.vshow(A.gen(("Adt", "S", ()), r)) for r in [random.Random(3)] for _ in range(50)]
        steady, A.time = some(), Jumps()
        try: jumped = some()
        except A.NoValue as err: jumped = err.d["message"]
        finally: A.time = time
        expect("generator: the clock jumps", jumped == steady, jumped)
        m = A.load(R + "fn f(r: R) -> Bool requires r.hi > 3 { r.hi < 100 }", surface=True)
        # a module keeps its rule when others use it
        write("shop.axs", "module shop\n\ntype Line { qty: Int } invariant ok(qty)\n\nfn ok(qty: Int) -> Bool { qty > 0 }\n\npub fn line(qty: Int) -> Line { Line(qty) }\n")
        main_ = write("main.axs", "module main\n\nimport shop\n\nfn more(l: shop.Line) -> shop.Line { shop.Line(l.qty + 1) }\n\ntest a: more(shop.line(1)).qty == 2\ntest b fails E_TYPE_INVARIANT: shop.Line(0)\ntest c fails E_TYPE_INVARIANT: shop.line(-1)\n")
        r = cli("test", main_); expect("imported type", not r.get("failed_tests") and not r.get("errors"), r)
        r = cli("impact", main_, "shop.ok"); expect("impact follows the invariant", "more" in r.get("text", ""), r)
        r = cli("context", main_, "more"); expect("context shows the invariant", "(invariant shop.Line (shop.ok qty))" in r.get("text", ""), r)
        r = cli("run", main_, "more", "(shop.Line 0)"); expect("an argument on the command line", (r.get("errors") or [{}])[0].get("code") == "E_TYPE_INVARIANT", r)
        # diff
        f = "fn f(r: R) -> Int { r.hi }\n"; old, less, more = write("o.axs", R + f), write("l.axs", "type R { lo: Int, hi: Int }\n" + f), write("m.axs", R.strip() + " && hi < 9\n" + f)
        r = cli("diff", old, less, "--spec-gate"); expect("diff: a rule is gone", not r["ok"] and "invariant of 'R': weakened" in r.get("spec_review", []) and r["functions"][0]["status"] == "no_difference_found", r)
        r = cli("diff", old, more, "--spec-gate"); expect("diff: a rule more", r["ok"] and r["contracts"][0]["verdict"] == "strengthened", r)
        r = cli("diff", old, old); expect("diff: the same", r["summary"] == "OK: no semantic change", r)
        for i, (a, b, change) in enumerate(HASH):
            h = [A.Hasher(A.load(x, surface=True)).h("f") for x in (a, b)]; expect(f"hash {i}", (h[0] != h[1]) == change, h)
        import axon_smt
        if axon_smt.z3 is not None:
            for name, r in zip(PROVE, ex.map(lambda x: cli("prove", path(x[0], "p", x[1][0])), enumerate(PROVE.values()))):
                got = next((f for f in r.get("functions", []) if f["fn"] == "f"), r); expect(f"prove: {name}", got.get("status") == PROVE[name][1], got)
        if "--cargo" in sys.argv:
            with cf.ThreadPoolExecutor(3) as ex2:
                for name, ok, out in ex2.map(lambda x: cargo(d, x), GOOD.items()): expect(f"rust: {name}", ok, out)
    print(json.dumps({"ok": not fails, "summary": f"{'FAIL' if fails else 'OK'}: {n - len(fails)}/{n} checks of invariants", "failures": fails[:12]}, indent=1)); return 1 if fails else 0


def _errors(m): ck = A.Checker(m); ck.check(); return ck.errors


if __name__ == "__main__": sys.exit(main())
