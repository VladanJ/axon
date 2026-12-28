#!/usr/bin/env python3
"""What a program means does not depend on the names in it (v0.104).

1. Syntax means the same whatever functions a program declares. One function at a time gets the name of a builtin (every name, many signatures), next to
   a program that uses operators, loops, indexing and assignments. With a function `len` in the module, `for x in xs` used to call it.
2. Every example keeps its hashes and test results when its functions, variables, fields, types and constructors get awkward names: Rust keywords, names of
   Rust's standard library, names that the generated Rust uses itself. With --cargo N, N of them must also behave the same in Rust.
3. A declaration of the standard `Option<T>` is the builtin one, also in an imported module; other uses of builtin names are refused where they are declared.

usage: python3 tools/check_names.py [--rounds N] [--cargo N] [--jobs N] [--seed S] [--only TEXT]       exit 0 iff everything holds
"""
import argparse, concurrent.futures as cf, glob, json, os, random, re, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(HERE, "tools")]
import axon as A, axon_surface as S, check_split as C

PROGRAM = '''
fn ints(a: Int, b: Int, xs: List<Int>) -> List<Int> {
    var n = 0;
    for y in xs { n += y; }
    for i in 0..3 { n = n * 2 + i; }
    while n > 20 { n = n / 3 - 1; }
    [a / b, a % b, -a, a - b, a * b + 1, n, xs[0], if a > b && a != 3 || b >= 9 { 1 } else { 2 }]
}
fn assign(b: Int, xs: List<Int>) -> List<Int> { var ys = xs; ys[0] = b; ys[1] += 5; ys + [9] }
fn strs(s: Str) -> List<Str> { var r = [s + "!", if s == "abc" && !(s != "abc") { "y" } else { "n" }, s[0]]; for c in s { r = r + [c]; } r }
fn u64s(u: U64) -> List<U64> { [u & u, u | u, u ^ 1u64, u % 3u64, u / 2u64] }
fn floats(x: Float) -> List<Float> { [x / 2.0, -x, x * 2.0 + x, x - 1.0] }
fn bools(xs: List<Int>, x: Float) -> List<Bool> { [xs == [1], x < 2.0, !(x < 2.0), xs != [1]] }
fn tree(o: Option<Int>) -> Option<Int> { match o { Some(k) => Some(-k), None => None } }

'''
USES = {"ints": "ints(7, 3, [1, 2, 3]) == []", "assign": "assign(3, [1, 2]) == []", "strs": 'strs("abc") == []', "u64s": "u64s(5u64) == []",
        "floats": "floats(1.5) == []", "bools": "bools([1], 1.5) == []", "tree": "tree(Some(4)) == None"}
PARAMS = ["a: Int", "xs: List<Int>", "s: Str", "b: Bool", "a: Float", "a: U64", "o: Option<Int>", "a: Int, b: Int", "xs: List<Int>, i: Int", "a: Str, b: Str",
          "a: Bool, b: Bool", "xs: List<Int>, ys: List<Int>", "s: Str, i: Int", "a: Float, b: Float", "a: U64, b: U64", "xs: List<Str>, ys: List<Str>",
          "xs: List<Int>, f: Fn(Int) -> Int", "xs: List<Int>, i: Int, j: Int", "xs: List<Int>, z: Int, f: Fn(Int, Int) -> Int"]
RETURNS = {"Int": "424242", "Bool": "false", "Str": '"zz"', "List<Int>": "[42]"}
SYNTAX = {"if", "let", "match", "exists", "forall", "else", "Some", "None", "_"}  # no names of functions
LOW = ("move ref dyn yield async await try impl trait static const unsafe use enum struct priv typeof virtual abstract become final macro override unsized main new "
       "drop clone vec string str i64 u64 bool f64 char usize std core alloc println format panic assert ok err some none rc cell iter into from as_str self_ gen raw "
       "union auto default it args env v out frames x1 ax_len ax_add ax_contracts ax_str_get eq cmp hash fmt debug option arc borrow to_string to_owned as_ref "
       "deref index add sub mul zip rev").split()
UP = ("Vec String Box Rc Clone Copy Debug PartialEq PartialOrd Ord Eq Hash FnMut Iterator Default Drop Send Sync Arc Cell RefCell HashMap Cow Ordering Less Greater "
      "Equal Into From ToString Range Path File Error Any Sized Deref Index Add Sub Mul Display Write Read T U K V").split()


def outcomes(path):
    try:
        mod = A.load_file(path); ck = A.Checker(mod); ck.check()
        if ck.errors: return {"check": f"{ck.errors[0]['code']} {ck.errors[0]['message']} {ck.errors[0].get('path')}"}
        return {t[0]: (r.get("status"), r.get("got"), str(r.get("error", {}).get("code"))) for t in mod.tests for r in [A.run_unit_test(mod, *t)]}
    except A.AxError as e: return {"load": str(e)}


def builtin(name):
    """The outcomes with a function `name` in the module, for every signature that change something."""
    bad, n = [], 0
    with tempfile.TemporaryDirectory(prefix="axon-names-") as d:
        path = os.path.join(d, "m.axs")

        def run(extra):
            with open(path, "w") as f: f.write("module m\n" + extra + PROGRAM + "".join(f"test {k}: {v}\n" for k, v in USES.items()))
            return outcomes(path)
        want = run("")
        if set(want) != set(USES): return 0, [{"case": "the program itself", "got": want}]
        for ps in PARAMS:
            for ret, v in RETURNS.items():
                got = run(f"fn {name}({ps}) -> {ret} {{ {v} }}\n"); n += 1
                if got != want: bad.append({"case": f"with fn {name}({ps}) -> {ret}", "got": {k: x for k, x in got.items() if want.get(k) != x}})
    return n, bad


def names_of(src):
    its, _ = C.items(src)
    S.reset_lines(); S.DECL.clear(); S.PARENT.clear(); S.PARENT[0] = None; S.ERRS.clear()
    program = S.Parser(src).program()
    out = {k[1] for k in S.DECL} | {p for it in program if it[0] == "fn" for p, _ in it[2]}
    for kind, name, text, ns in its:
        out |= set(ns)
        if kind == "type": out |= set(re.findall(r"\b([a-z_]\w*)\s*:", text))
    return out


def renamed(a):
    """A program with other names: (name, what changed, folder)."""
    path, rnd, keep, cargo = a; name = os.path.relpath(path, HERE)
    with open(path) as f: src = f.read()
    try:
        mod = A.load_file(path)
        if A.Checker(mod).check() != set(mod.fns): return name, None
        ws = names_of(src)
    except (C.Skip, A.AxError): return name, None
    if re.search(r"\btest\b[^\n]* fails ", src): return name, None  # the word after `fails` is no name
    old, tests = {f: A.Hasher(mod).h(f) for f in mod.fns}, outcomes(path)
    free = A.RESERVED | A.LIB | set(A.HOF) | {"result", "self", "true", "false", "_", "Some", "None"}
    typed = set(A.TYPES) | set(A.CTORS) | {f for cs in A.TYPES.values() for fs in cs.values() for f, _ in fs}
    ws = sorted(w for w in ws if w not in free); r = random.Random(f"{rnd} {name}")
    low, up = ([w for w in pool if not re.search(rf"\b{w}\b", src)] for pool in (LOW, UP)); r.shuffle(low); r.shuffle(up)
    new = {}
    for w in ws:
        pool = up if w[0].isupper() else low
        if pool and r.random() < .75: new[w] = pool.pop()
    d = os.path.join(keep, name.replace("/", "_")[:-4] + f"-{rnd}"); os.makedirs(d); p = os.path.join(d, "prog.axs")
    with open(p, "w") as f: f.write(C.TOKEN.sub(lambda m: new.get(m.group(0), m.group(0)), src))
    got = outcomes(p); back = {v: k for k, v in new.items()}; bad = []
    if {back.get(k, k): v[0] for k, v in got.items()} != {k: v[0] for k, v in tests.items()} or "check" in got or "load" in got:
        return name, [{"case": f"{name} round {rnd}", "file": p, "got": {k: v for k, v in got.items() if k in ("check", "load") or tests.get(back.get(k, k), "?")[0] != v[0]}}]
    mod = A.load_file(p); hs = A.Hasher(mod)
    if not typed & set(new):  # the names of types, constructors and fields are part of what a function is
        here = lambda f: f if f in mod.fns else next(x for x in mod.fns if x.startswith(f + "__"))  # a word of the core, such as `try`, has another name inside
        wrong = [f for f, h in old.items() if hs.h(here(new.get(f, f))) != h]
        if wrong: bad.append({"case": f"{name} round {rnd}", "file": p, "other hashes": wrong[:6]})
    if cargo:
        run = lambda q: subprocess.run([sys.executable, os.path.join(ROOT, "tools", "difftest.py"), q, "5"], capture_output=True, text=True, cwd=ROOT)
        x = run(p)
        if x.returncode and not run(path).returncode: bad.append({"case": f"{name} round {rnd} in Rust", "file": p, "got": (x.stdout + x.stderr)[-1500:]})
    return name, bad


def declared():
    """Types and constructors with the names of builtin ones."""
    option = "type Option<T> = Some(value: T) | None\n"; bad = []
    lib = "module lib\n" + option + "pub fn half(n: Int) -> Option<Int> { if n % 2 == 0 { Some(n / 2) } else { None } }\n"
    root = ("module root\nimport lib\nfn f(n: Int) -> Int { match lib.half(n) { Some(k) => k, None => -1 } }\nfn g(n: Int) -> lib.Option<Int> { lib.half(n) }\n"
            "test a: f(4) == 2\ntest b: f(3) == -1\ntest c: g(2) == Some(1)\n")
    with tempfile.TemporaryDirectory(prefix="axon-names-") as d:
        for name, text in (("lib", lib), ("root", root)):
            with open(os.path.join(d, name + ".axs"), "w") as f: f.write(text)
        got = outcomes(os.path.join(d, "root.axs"))
        if {k: v[0] for k, v in got.items()} != dict.fromkeys("abc", "passed"): bad.append({"case": "Option<T> declared in an imported module", "got": got})
        for text, word in (("type Color = Red | None", "'None' is a constructor of the builtin type"), ("type Pick = Some(n: Int) | All", "'Some' is a constructor of the builtin type"),
                           ("type Option = Some(value: Int) | None", "'Some' is a constructor of the builtin type"), ("type Int { a: Int }", "'Int' is a builtin type")):
            with open(os.path.join(d, "m.axs"), "w") as f: f.write("module m\n" + text + "\n")
            try: A.load_file(os.path.join(d, "m.axs")); bad.append({"case": text, "got": "accepted"})
            except A.AxError as e:
                if word not in str(e) or not e.d.get("fix"): bad.append({"case": text, "got": e.d})
    return bad


def main():
    ap = argparse.ArgumentParser(); o = ap.add_argument
    o("--rounds", type=int, default=4); o("--cargo", type=int, default=0); o("--jobs", type=int, default=6); o("--seed", type=int, default=0); o("--only", default="")
    a = ap.parse_args(); keep = tempfile.mkdtemp(prefix="axon-names-")
    fs = [f for f in sorted(glob.glob(os.path.join(HERE, "examples", "*.axs"))) if a.only in f]
    words = [] if a.only else sorted(n for n in A.RESERVED | A.LIB | set(A.HOF) if n.isidentifier() and n not in SYNTAX)
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        one = list(ex.map(builtin, words)); two = list(ex.map(renamed, [(f, a.seed + i, keep, False) for i in range(a.rounds) for f in fs]))
        done = [f for f in fs if any(n == os.path.relpath(f, HERE) and b is not None for n, b in two)]
        random.Random(a.seed).shuffle(done); rust = list(ex.map(renamed, [(f, a.seed + 1000, keep, True) for f in done[:a.cargo]]))
    bad = declared() + [b for _, bs in one for b in bs] + [b for _, bs in two + rust for b in bs or []]
    k = sum(b is not None for _, b in two)
    text = f"{len(words)} builtin names in {sum(n for n, _ in one)} signatures, {k} renamed programs, {len(rust)} compiled"
    print(json.dumps({"summary": (f"FAIL: {len(bad)} differences in " if bad else "OK: names change nothing in ") + text, "ok": not bad and k > 0, "failures": bad[:12]}, indent=1))
    return 0 if not bad and k else 1


if __name__ == "__main__":
    sys.exit(main())
