#!/usr/bin/env python3
"""The random values of the property tester end, for every type (v0.100).

Until v0.99 `check`, `test`, `verify` and `diff` never finished when a parameter had a type like
`type Tree { value: Int, children: List<Tree> }`: every constructor contains the type again, so the random value grew without end.

usage: python3 tools/check_gen.py      exit 0 iff everything holds
"""
import concurrent.futures as cf, json, os, random, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A

SECONDS = 20
FINISH = {  # what: (types, type of the parameter)
    "a tree": ("type Tree { value: Int, children: List<Tree> }", "Tree"),
    "a list of trees": ("type Tree { value: Int, children: List<Tree> }", "List<Tree>"),
    "a state with its history": ("type Item { name: Str, qty: Int }\ntype State { items: List<Item>, more: List<Item>, past: List<State> }", "State"),
    "a chain of options": ("type Chain { value: Int, next: Option<Chain> }", "Chain"),
    "a binary tree of options": ("type Bin { l: Option<Bin>, r: Option<Bin>, v: Int }", "Bin"),
    "two types that contain each other": ("type A { bs: List<B>, more: List<B> }\ntype B { xs: List<A>, ys: List<A> }", "A"),
    "a syntax tree": ("type Expr = Num(n: Int) | Add(a: Expr, b: Expr) | Block(body: List<Stmt>)\n"
                      "type Stmt = Print(e: Expr) | If(c: Expr, then: List<Stmt>, other: List<Stmt>)", "Expr"),
    "recursion through a generic type declared later": ("type Rose<T> { v: T, kids: List<Pair<Int, Rose<T>>> }\ntype Pair<A, B> { a: A, b: B }", "Rose<Int>"),
    "a type inside itself with larger arguments": ("type Nest<T> = End | More(v: T, n: Nest<List<T>>)", "Nest<Int>"),
}


def run(cmd, *files):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), cmd, *files], capture_output=True, text=True, timeout=SECONDS)
    return json.loads(p.stdout)


def finishes(what):
    types, t = FINISH[what]; bad = []
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.axs"), os.path.join(d, "b.axs")
        for f, body in ((a, "1"), (b, "2 - 1")): open(f, "w").write(f"{types}\nfn f(x: {t}) -> Int\nensures result == 1\n{{ {body} }}\n")
        for cmd, files in (("test", (a, "--full")), ("diff", (a, b))):
            try: j = run(cmd, *files)
            except subprocess.TimeoutExpired: bad.append({"case": f"{cmd}: {what}", "got": f"no end after {SECONDS} s"}); continue
            cases = [p.get("cases") for p in j.get("properties", [])]
            if not j["ok"] or cmd == "test" and cases != [300]: bad.append({"case": f"{cmd}: {what}", "got": json.dumps(j)[:500]})
    return bad


def depth(v): return 1 + max((depth(c) for c in v.fields[1]), default=0)


def main():
    bad, n = [], 2 * len(FINISH)
    with cf.ThreadPoolExecutor(4) as ex:
        for b in ex.map(finishes, FINISH): bad += b

    def expect(what, ok, got):
        nonlocal n
        n += 1
        if not ok: bad.append({"case": what, "got": str(got)[:500]})
    if not bad:  # these run in this process: with an endless generator they would not come back
        A.load(FINISH["a tree"][0], surface=True)
        ds = [depth(A.gen(("Adt", "Tree", ()), random.Random(i))) for i in range(300)]
        expect("trees of 1, 2, 3 and more levels", all(ds.count(k) >= 10 for k in (1, 2, 3)) and max(ds) > 3, sorted(ds)[::30])
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "f.axs")
            open(f, "w").write("type Tree { value: Int, children: List<Tree> }\nfn deep(t: Tree) -> Bool\nensures result\n"
                               "{ if len(t.children) == 0 { true } else { len(t.children[0].children) == 0 } }\n")
            j = run("test", f); c = j.get("counterexamples", [])
            expect("a mistake that needs three levels is found", len(c) == 1 and c[0]["error"]["code"] == "E_ENSURES", j)
            open(f, "w").write("type Box<T> { v: T }\ntype Never { again: Box<Never> }\nfn f(x: Never) -> Int\nensures result == 1\n{ 1 }\n"
                               "fn g(x: List<Never>) -> Int\nensures result == 0\n{ len(x) }\n")
            ps = {p["fn"]: p for p in run("test", f, "--full")["properties"]}
            expect("a type without values is skipped, with the reason", ps["f"]["status"] == "skipped" and "can be built" in ps["f"]["reason"], ps)
            expect("... and a list of it is empty", ps["g"]["status"] == "passed", ps)
        A.load("type P { x: Int, tags: List<Str> }", surface=True)
        r = random.Random(7); A.gen(("List", ("Adt", "P", ())), r)
        q = random.Random(7)  # the same choices by hand: the values of types that are not recursive stay as they were
        for _ in range(q.choice([0, 1, 2, 3, 5, 8])):
            q.choice(["P"]); A.gen("Int", q); [A.gen("Str", q) for _ in range(q.choice([0, 1, 2, 3, 5, 8]))]
        expect("other types get the same values as before", r.random() == q.random(), "")
    print(json.dumps({"ok": not bad, "checks": n, "failures": bad, "summary": f"FAIL: {', '.join(b['case'] for b in bad)}" if bad else
                      f"OK: {n} checks that random values end and still vary"}, indent=2, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
