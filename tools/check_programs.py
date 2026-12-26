#!/usr/bin/env python3
"""A program computes what it says (v0.105).

Generates random programs (Int, U64, Bool, Str, lists, options, a record, a recursive sum type; expressions, lambdas, `if` and `match` as values and as
statements, loops, assignments, break, continue, return, fail) and computes the result of every call with an evaluator of its own, in Python, that is built
next to the source text and shares no code with Axon. Each result, broken contract, overflow and declared failure becomes a unit test of the program.
All programs must check and all tests must pass. CASES below are fixed programs, most of them with a mistake that must be found.

With --rust the programs are compiled together and their tests run in Rust (needs cargo).

usage: python3 tools/check_programs.py [--n PROGRAMS] [--from SEED] [--jobs N] [--rust] [--keep DIR]        exit 0 iff everything holds
AXON_ROOT=DIR tests another checkout (negative control: 254 of the first 400 programs fail in v0.104).

Of two broken contracts or overflows in the same iteration of a loop either may be reported; the tool accepts both.
"""
import argparse, collections, concurrent.futures as cf, json, os, random, re, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.setrecursionlimit(20000)
M, LI, LS, OI, P, E, U = 2**63, "List<Int>", "List<Str>", "Option<Int>", "P", "E", "U64"
TYPES = ["Int", "Int", "Int", "Bool", "Str", LI, LI, LS, OI, P, E, U]
HEAD = "type P { a: Int, s: Str, xs: List<Int> }\ntype E = A | B(n: Int) | C(l: E, r: E)\n"


BROKEN = {"E_REQUIRES", "E_OVERFLOW"}


class Err(Exception): pass
class Big(Exception): pass
class Brk(Exception): pass
class Cont(Exception): pass
class Ret(Exception): pass


def i64(v):
    if not -M <= v < M: raise Err("E_OVERFLOW")
    return v


def quot(a, b):
    if b == 0: raise Err("E_REQUIRES")
    q = abs(a) // abs(b); return i64(-q if (a < 0) != (b < 0) else q)


def rem(a, b):
    if b == 0: raise Err("E_REQUIRES")
    if a == -M and b == -1: raise Err("E_OVERFLOW")
    return a - b * (abs(a) // abs(b) * (-1 if (a < 0) != (b < 0) else 1))


def idx(xs, i):
    if not 0 <= i < len(xs): raise Err("E_REQUIRES")
    return xs[i]


def size(v):
    if len(v) > 3000: raise Big()
    return v


def total(xs):
    n = 0
    for x in xs: n = i64(n + x)
    return n


def lit(v, t, rust=False):
    if rust and v in ((), None):  # Rust wants to know the type of an empty list also where nothing depends on it
        return {LI: "[0].slice(0, 0)", LS: '["a"].slice(0, 0)', OI: "[1].find(2)"}[t]
    if t == "Int": return str(v) if v >= 0 else f"({v})"
    if t == U: return f"{v}u64"
    if t == "Bool": return "true" if v else "false"
    if t == "Str": return '"' + v + '"'
    if t in (LI, LS): return "[" + ", ".join(lit(x, "Int" if t == LI else "Str") for x in v) + "]"
    if t == OI: return "None" if v is None else f"Some({lit(v[0], 'Int')})"
    if t == P: return f"P(a: {lit(v[1], 'Int')}, s: {lit(v[2], 'Str')}, xs: {lit(v[3], LI)})"
    return "A" if v[0] == "A" else f"B({lit(v[1], 'Int')})" if v[0] == "B" else f"C({lit(v[1], E)}, {lit(v[2], E)})"


class Gen:
    def __init__(self, seed, prefix=""): self.r, self.fns, self.n, self.prefix, self.rust = random.Random(seed), [], 0, prefix, bool(prefix)

    def name(self, p="v"): self.n += 1; return f"{p}{self.n}"

    def value(self, t, d=2):
        r = self.r
        if t == "Int": return r.choice([0, 1, 2, 3, 5, 7, 10, -1, -2, -7, r.randint(-50, 50), r.randint(-50, 50)] + ([M - 1, -M + 1, 2**31] if r.random() < .15 else []))
        if t == U: return r.choice([0, 1, 2, 3, 9, 255, 2**64 - 1, r.randint(0, 1000)])
        if t == "Bool": return r.random() < .5
        if t == "Str": return "".join(r.choice("ab c0Z,-é") for _ in range(r.choice([0, 1, 2, 3, 5])))
        if t == LI: return tuple(self.value("Int") for _ in range(r.choice([0, 1, 2, 3, 4, 6])))
        if t == LS: return tuple(self.value("Str") for _ in range(r.choice([0, 1, 2, 3])))
        if t == OI: return None if r.random() < .3 else (self.value("Int"),)
        if t == P: return ("P", self.value("Int"), self.value("Str"), self.value(LI))
        k = r.random()
        return ("A",) if d == 0 or k < .3 else ("B", self.value("Int")) if k < .6 else ("C", self.value(E, d - 1), self.value(E, d - 1))

    def var(self, t, env):
        vs = [n for n, (vt, _) in env.items() if vt == t]
        if not vs: return None
        n = self.r.choice(vs); return n, lambda e: e[n]

    def lam(self, ts, rt, env, d):
        """A lambda: (text, function of the frame that gives a Python function)."""
        ps = [self.name("k") for _ in ts]; x, f = self.expr(rt, {**env, **{p: (t, False) for p, t in zip(ps, ts)}}, d, True)

        def make(e):
            def go(*vs):
                for p, v in zip(ps, vs): e[p] = v
                return f(e)
            return go
        return f"|{', '.join(ps)}| {x}", make

    def expr(self, t, env, d, pure=False):
        """(text, function of the frame) of a random expression of type t."""
        r = self.r; self.pure = pure
        if d <= 0 or r.random() < .12:
            v = self.var(t, env) if r.random() < .85 else None
            if v: return v
            c = self.value(t, 1); return lit(c, t, self.rust), lambda e: c
        X = lambda ty, dd=d - 1: self.expr(ty, env, dd, pure)
        k = r.random()
        if k < .10:
            (c, fc), (a, fa), (b, fb) = X("Bool"), X(t), X(t)
            return f"(if {c} {{ {a} }} else {{ {b} }})", lambda e: fa(e) if fc(e) else fb(e)
        if k < .16:
            o, fo = X(OI); n = self.name("m"); a, fa = self.expr(t, {**env, n: ("Int", False)}, d - 1, pure); b, fb = X(t)

            def m1(e):
                v = fo(e)
                if v is None: return fb(e)
                e[n] = v[0]; return fa(e)
            arms = [f"Some({n}) => {a}", f"None => {b}"]; r.shuffle(arms)
            return f"(match {o} {{ {', '.join(arms)} }})", m1
        if k < .21:
            o, fo = X(E); n, l, q = self.name("m"), self.name("m"), self.name("m"); a, fa = X(t); b, fb = self.expr(t, {**env, n: ("Int", False)}, d - 1, pure)
            c, fc = self.expr(t, {**env, l: (E, False), q: (E, False)}, d - 1, pure)

            def m2(e):
                v = fo(e)
                if v[0] == "A": return fa(e)
                if v[0] == "B": e[n] = v[1]; return fb(e)
                e[l], e[q] = v[1], v[2]; return fc(e)
            arms = [f"A => {a}", f"B({n}) => {b}", f"C({l}, {q}) => {c}"]; r.shuffle(arms)
            return f"(match {o} {{ {', '.join(arms)} }})", m2
        if k < .30:
            fs = [g for g in self.fns if g["ret"] == t and not (g["fail"] and (pure or not self.may_fail))]
            if fs:
                g = r.choice(fs); args = [X(pt) for _, pt in g["params"]]; fa = [f for _, f in args]
                return f"{g['name']}({', '.join(a for a, _ in args)})", lambda e: g["run"]([f(e) for f in fa])
        return getattr(self, "e_" + {"Int": "int", "Bool": "bool", "Str": "str", LI: "li", LS: "ls", OI: "oi", P: "p", E: "e", U: "u"}[t])(X, env, d, pure)

    def e_int(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 17)
        if k < 6:
            (a, fa), (b, fb) = X("Int"), X("Int"); op = r.choice("++--*/%")
            go = {"+": lambda x, y: i64(x + y), "-": lambda x, y: i64(x - y), "*": lambda x, y: i64(x * y), "/": quot, "%": rem}[op]
            return f"({a} {op} {b})", lambda e: go(fa(e), fb(e))
        if k == 6: t = r.choice([LI, LS, "Str"]); a, fa = X(t); return f"{a}.len()", lambda e: len(fa(e))
        if k == 7: a, fa = X(LI); return f"{a}.sum()", lambda e: total(fa(e))
        if k == 8: (a, fa), (b, fb) = X(LI), X("Int"); return f"{a}[{b}]", lambda e: idx(fa(e), fb(e))
        if k == 9: a, fa = X(P); return f"{a}.a", lambda e: fa(e)[1]
        if k == 10: (a, fa), (b, fb) = X("Int"), X("Int"); g = r.choice(["min", "max"]); h = {"min": min, "max": max}[g]; return f"{g}({a}, {b})", lambda e: h(fa(e), fb(e))
        if k == 11: (a, fa), (b, fb) = X(OI), X("Int"); return f"unwrap_or({a}, {b})", lambda e: (lambda o, z: z if o is None else o[0])(fa(e), fb(e))
        if k == 12:
            (a, fa), (z, fz) = X(LI), X("Int"); l, fl = self.lam(["Int", "Int"], "Int", env, d - 1)

            def fold(e):
                xs, acc, g = fa(e), fz(e), fl(e)
                for x in xs: acc = g(acc, x)
                return acc
            return f"{a}.fold({z}, {l})", fold
        if k == 13: a, fa = X(LI); l, fl = self.lam(["Int"], "Bool", env, d - 1); return f"{a}.count({l})", lambda e: (lambda xs, g: sum([g(x) for x in xs]))(fa(e), fl(e))
        if k == 14: a, fa = X("Int"); return f"(-{a})", lambda e: i64(-fa(e))
        if k == 15: a, fa = X("Int"); return f"abs({a})", lambda e: i64(abs(fa(e)))
        (a, fa), (b, fb) = X("Int"), X("Int")
        if k == 16: return f"div({a}, {b})", lambda e: (lambda x, y: i64(x // y) if y else idx((), 0))(fa(e), fb(e))
        return f"mod({a}, {b})", lambda e: (lambda x, y: (idx((), 0) if not y else x % y))(fa(e), fb(e))

    def e_bool(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 11)
        if k < 4:
            t = r.choice(["Int", "Int", "Str", U]); (a, fa), (b, fb) = X(t), X(t); op = r.choice(["<", "<=", ">", ">=", "==", "!="])
            go = {"<": lambda x, y: x < y, "<=": lambda x, y: x <= y, ">": lambda x, y: x > y, ">=": lambda x, y: x >= y, "==": lambda x, y: x == y, "!=": lambda x, y: x != y}[op]
            return f"({a} {op} {b})", lambda e: go(fa(e), fb(e))
        if k == 4: t = r.choice([LI, LS, OI, P, E, "Bool"]); (a, fa), (b, fb) = X(t), X(t); return f"({a} == {b})", lambda e: fa(e) == fb(e)
        (a, fa) = X("Bool") if k < 9 else (None, None)
        if k in (5, 6): b, fb = X("Bool"); return f"({a} && {b})", lambda e: fa(e) and fb(e)
        if k == 7: b, fb = X("Bool"); return f"({a} || {b})", lambda e: fa(e) or fb(e)
        if k == 8: return f"(!{a})", lambda e: not fa(e)
        if k == 9: (a, fa), (b, fb) = X(LI), X("Int"); return f"{a}.contains({b})", lambda e: (lambda xs, x: x in xs)(fa(e), fb(e))
        if k == 10: (a, fa), (b, fb) = X("Str"), X("Str"); return f"{a}.contains({b})", lambda e: (lambda x, y: y in x)(fa(e), fb(e))
        a, fa = X(LI); l, fl = self.lam(["Int"], "Bool", env, d - 1); g = r.choice(["any", "all"])

        def quant(e):
            xs, h = fa(e), fl(e)
            for x in xs:
                if h(x) == (g == "any"): return g == "any"
            return g == "all"
        return f"{a}.{g}({l})", quant

    def e_str(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 8)
        if k < 3: (a, fa), (b, fb) = X("Str"), X("Str"); return f"({a} + {b})", lambda e: size(fa(e) + fb(e))
        if k == 3: a, fa = X("Int"); return f"to_str({a})", lambda e: str(fa(e))
        if k == 4: a, fa = X(P); return f"{a}.s", lambda e: fa(e)[2]
        if k == 5: (a, fa), (b, fb) = X("Str"), X("Int"); return f"{a}[{b}]", lambda e: idx(fa(e), fb(e))
        if k == 6: a, fa = X(LS); return f'{a}.join("-")', lambda e: size("-".join(fa(e)))
        if k == 7: a, fa = X("Str"); return f"{a}.trim()", lambda e: fa(e).strip(" ")
        (a, fa), (b, fb) = X("Str"), X("Int"); n = self.name("t")
        return f"{a}.slice(0, min({a}.len(), 2))", lambda e: (fa(e), fa(e))[1][:2]

    def e_li(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 11)
        if k == 0: (a, fa), (b, fb) = X(LI), X(LI); return f"({a} + {b})", lambda e: size(fa(e) + fb(e))
        if k == 1: a, fa = X(LI); l, fl = self.lam(["Int"], "Int", env, d - 1); return f"{a}.map({l})", lambda e: (lambda xs, g: tuple([g(x) for x in xs]))(fa(e), fl(e))
        if k == 2: a, fa = X(LI); l, fl = self.lam(["Int"], "Bool", env, d - 1); return f"{a}.filter({l})", lambda e: (lambda xs, g: tuple([x for x in xs if g(x)]))(fa(e), fl(e))
        if k == 3: a, fa = X(LI); return f"{a}.reverse()", lambda e: fa(e)[::-1]
        if k == 4 and (y := X(LI)) and "[]" not in y[0]: a, fa = y; return f"{a}.sort()", lambda e: tuple(sorted(fa(e)))
        if k == 5: (a, fa), (b, fb) = X(LI), X("Int"); return f"{a}.push({b})", lambda e: size(fa(e) + (fb(e),))
        if k == 6: a, fa = X(P); return f"{a}.xs", lambda e: fa(e)[3]
        if k == 7:
            (a, fa), (i, fi), (b, fb) = X(LI), X("Int"), X("Int")

            def put(e):
                xs, j, v = fa(e), fi(e), fb(e); idx(xs, j); return xs[:j] + (v,) + xs[j + 1:]
            return f"{a}.set({i}, {b})", put
        if k == 8:
            (a, fa), (i, fi), (b, fb) = X(LI), X("Int"), X("Int")

            def sl(e):
                xs, j, q = fa(e), fi(e), fb(e)
                if not 0 <= j <= q <= len(xs): raise Err("E_REQUIRES")
                return xs[j:q]
            return f"{a}.slice({i}, {b})", sl
        if k == 9: a, fa = X("Int"); return f"range({a} % 5)", lambda e: (lambda n: tuple(range(n)) if n >= 0 else idx((), 0))(rem(fa(e), 5))
        if k == 10: (a, fa), (b, fb) = X("Int"), X(LI); return f"cons({a}, {b})", lambda e: size((fa(e),) + fb(e))
        xs = [X("Int") for _ in range(r.randint(1, 3))]; return "[" + ", ".join(a for a, _ in xs) + "]", lambda e: tuple([f(e) for _, f in xs])

    def e_ls(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 4)
        if k == 0: a, fa = X("Str"); return f'{a}.split(",")', lambda e: tuple(fa(e).split(","))
        if k == 1: a, fa = X(LI); l, fl = self.lam(["Int"], "Str", env, d - 1); return f"{a}.map({l})", lambda e: (lambda xs, g: tuple([g(x) for x in xs]))(fa(e), fl(e))
        if k == 2: a, fa = X("Str"); return f"{a}.chars()", lambda e: tuple(fa(e))
        if k == 3: (a, fa), (b, fb) = X(LS), X("Str"); return f"{a}.push({b})", lambda e: size(fa(e) + (fb(e),))
        xs = [X("Str") for _ in range(r.randint(1, 3))]; return "[" + ", ".join(a for a, _ in xs) + "]", lambda e: tuple([f(e) for _, f in xs])

    def e_oi(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 3)
        if k == 0: a, fa = X("Int"); return f"Some({a})", lambda e: (fa(e),)
        if k == 1:
            a, fa = X(LI); l, fl = self.lam(["Int"], "Bool", env, d - 1)

            def pos(e):
                xs, g = fa(e), fl(e)
                for i, x in enumerate(xs):
                    if g(x): return (i,)
                return None
            return f"{a}.position({l})", pos
        if k == 2: (a, fa), (b, fb) = X(LI), X("Int"); return f"{a}.find({b})", lambda e: (lambda xs, x: (xs.index(x),) if x in xs else None)(fa(e), fb(e))
        a, fa = X("Str")

        def pi(e):
            s = fa(e); t = s[1:] if s.startswith("-") else s
            return (int(s),) if t and all("0" <= c <= "9" for c in t) and -M <= int(s) < M else None
        return f"{a}.parse_int()", pi

    def e_p(self, X, env, d, pure):
        fs = [("a", X("Int")), ("s", X("Str")), ("xs", X(LI))]; ev = [f for _, (_, f) in fs]
        return "P(" + ", ".join(f"{n}: {a}" for n, (a, _) in fs) + ")", lambda e: ("P", *[f(e) for f in ev])

    def e_e(self, X, env, d, pure):
        k = self.r.randint(0, 2)
        if k == 0: return "A", lambda e: ("A",)
        if k == 1: a, fa = X("Int"); return f"B({a})", lambda e: ("B", fa(e))
        (a, fa), (b, fb) = X(E), X(E); return f"C({a}, {b})", lambda e: ("C", fa(e), fb(e))

    def e_u(self, X, env, d, pure):
        r = self.r; W = 2**64; (a, fa), (b, fb) = X(U), X(U); op = r.choice("+-*/%&|^")

        def dv(x, y): return idx((), 0) if y == 0 else x // y
        def md(x, y): return idx((), 0) if y == 0 else x % y
        go = {"+": lambda x, y: (x + y) % W, "-": lambda x, y: (x - y) % W, "*": lambda x, y: x * y % W, "/": dv, "%": md, "&": lambda x, y: x & y, "|": lambda x, y: x | y, "^": lambda x, y: x ^ y}[op]
        return f"({a} {op} {b})", lambda e: go(fa(e), fb(e))

    # ---- statements: (lines, function of the frame)
    def block(self, env, d, loop, ret, n, value=None):
        env = dict(env); lines, run = [], []
        for _ in range(n):
            s = self.stmt(env, d, loop, ret)
            if s: lines += s[0]; run.append(s[1])
        fv = None
        if value: x, fv = self.expr(value, env, d); lines.append(x)

        def go(e):
            for f in run: f(e)
            return fv(e) if fv else None
        return lines, go

    def body(self, lines): return ["    " + x for x in lines]

    def stmt(self, env, d, loop, ret):
        r = self.r; k = r.random(); D = self.depth
        if k < .22 or not any(m for _, m in env.values()):
            t = r.choice(TYPES); mut = r.random() < .65; x, f = self.expr(t, env, D); n = self.name(); env[n] = (t, mut)
            ann = f": {t}" if "[]" in x or "None" in x or r.random() < .2 else ""

            def dec(e): e[n] = f(e)
            return [f"{'var' if mut else 'let'} {n}{ann} = {x};"], dec
        ms = [(n, t) for n, (t, m) in env.items() if m]
        if k < .46:
            n, t = r.choice(ms)
            if t == "Int" and r.random() < .5:
                op = r.choice("+-*"); x, f = self.expr("Int", env, D); go = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b}[op]

                def up(e): v = f(e); e[n] = i64(go(e[n], v))
                return [f"{n} {op}= {x};"], up
            if t in (LI, LS) and r.random() < .6:
                et = "Int" if t == LI else "Str"; x, f = self.expr(et, env, D)
                if r.random() < .5:
                    def ps(e): e[n] = size(e[n] + (f(e),))
                    return [f"{n}.push({x});"], ps
                i, fi = self.expr("Int", env, 1)

                def ia(e):
                    a = (f(e), fi(e))[::-1]; b = e[n]; idx(b, a[0]); e[n] = b[:a[0]] + (a[1],) + b[a[0] + 1:]
                return [f"{n}[{i}] = {x};"], ia
            x, f = self.expr(t, env, D)

            def st(e): e[n] = f(e)
            return [f"{n} = {x};"], st
        if k < .60 and d > 0:
            c, fc = self.expr("Bool", env, D); a, fa = self.block(env, d - 1, loop, ret, r.randint(1, 2)); b, fb = self.block(env, d - 1, loop, ret, r.randint(1, 2)) if r.random() < .5 else (None, lambda e: None)
            return [f"if {c} {{"] + self.body(a) + (["} else {"] + self.body(b) if b else []) + ["}"], lambda e: fa(e) if fc(e) else fb(e)
        if k < .68 and d > 0:
            o, fo = self.expr(OI, env, D); n = self.name("m"); a, fa = self.block({**env, n: ("Int", False)}, d - 1, loop, ret, r.randint(1, 2)); b, fb = self.block(env, d - 1, loop, ret, 1)

            def mt(e):
                v = fo(e)
                if v is None: return fb(e)
                e[n] = v[0]; fa(e)
            return [f"match {o} {{", f"    Some({n}) => {{"] + self.body(self.body(a)) + ["    },", "    None => {"] + self.body(self.body(b)) + ["    },", "}"], mt
        if k < .88 and d > 0:
            n, w, pre = self.name("i"), r.random(), []
            if w < .4:
                t = r.choice([LI, LS, "Str"]); x, f = self.expr(t, env, D); et = "Int" if t == LI else "Str"; it = lambda e: f(e)
                if "[]" in x: q = self.name(); pre, x = [f"let {q}: {t} = {x};"], q  # the elements have no type of their own
                head = f"for {n} in {x} {{"
            else:
                (a, fa), (b, fb) = self.expr("Int", env, 1), self.expr("Int", env, 1); et = "Int"; head = f"for {n} in ({a} % 4)..({b} % 6) {{"; it = lambda e: range(rem(fa(e), 4), rem(fb(e), 6))
            a, fb_ = self.block({**env, n: (et, False)}, d - 1, True, ret, r.randint(1, 3))
            if w > .8:  # the same as a while loop
                (c, fc) = self.expr("Bool", {**env, n: ("Int", False)}, 1); lim = r.randint(1, 5)
                a, fw = self.block({**env, n: ("Int", False)}, d - 1, True, ret, r.randint(1, 3))

                def wh(e):
                    e[n] = 0
                    while e[n] < lim and fc(e):
                        e[n] += 1
                        try: fw(e)
                        except Brk: break
                        except Cont: continue
                        self.steps -= 1
                        if self.steps < 0: raise Big()
                return [f"var {n} = 0;", f"while {n} < {lim} && {c} {{", f"    {n} += 1;"] + self.body(a) + ["}"], wh

            def lp(e):
                for v in it(e):
                    self.steps -= 1
                    if self.steps < 0: raise Big()
                    e[n] = v
                    try: fb_(e)
                    except Brk: break
                    except Cont: continue
            return pre + [head] + self.body(a) + ["}"], lp
        if k < .93 and loop:
            c, fc = self.expr("Bool", env, D); z = r.choice(["break", "continue"]); ex = Brk if z == "break" else Cont

            def bc(e):
                if fc(e): raise ex()
            return [f"if {c} {{ {z}; }}"], bc
        if k < .98:
            c, fc = self.expr("Bool", env, D); x, f = self.expr(ret, env, D)
            if self.may_fail and r.random() < .4:
                def fl(e):
                    if fc(e): raise Err("fail")
                return [f'if {c} {{ fail("no"); }}'], fl

            def rt(e):
                if fc(e): raise Ret(f(e))
            return [f"if {c} {{ return {x}; }}"], rt
        return None

    def function(self):
        r = self.r; name = f"{self.prefix}f{len(self.fns) + 1}"; ps = [(self.name("p"), r.choice(TYPES)) for _ in range(r.randint(1, 3))]; ret = r.choice(TYPES)
        self.may_fail = r.random() < .3; self.depth = r.choice([1, 2, 2, 3])
        lines, go = self.block({p: (t, False) for p, t in ps}, r.choice([0, 1, 2, 3]), False, ret, r.randint(0, 6), ret)

        def run(args):
            self.steps -= 1
            if self.steps < 0: raise Big()
            e = {p: v for (p, _), v in zip(ps, args)}
            try: return go(e)
            except Ret as x: return x.args[0]
        self.fns.append({"name": name, "params": ps, "ret": ret, "fail": self.may_fail, "run": run,
                         "text": f"fn {name}({', '.join(f'{p}: {t}' for p, t in ps)}) -> {ret}{' effects fail' if self.may_fail else ''} {{\n" + "\n".join(self.body(lines)) + "\n}\n"})


def program(seed, nf=8, nt=5, prefix=""):
    """(functions, tests) of one random program."""
    g = Gen(seed, prefix)
    for _ in range(nf): g.function()
    tests = []
    for f in g.fns:
        for j in range(nt):
            args = [g.value(t) for _, t in f["params"]]; g.steps = 4000; call = f"{f['name']}({', '.join(lit(a, t) for a, (_, t) in zip(args, f['params']))})"
            try: tests.append(f"test {f['name']}_{j}: {call} == {lit(f['run'](args), f['ret'])}")
            except Err as e: tests.append(f"test {f['name']}_{j} fails {e.args[0]}: {call}")
            except (Big, RecursionError): pass
    return "\n".join(f["text"] for f in g.fns), "\n".join(tests)


def check(a):
    seed, keep = a; import axon as A
    fns, tests = program(seed); p = os.path.join(keep, f"r{seed}.axs")
    with open(p, "w") as f: f.write(f"module r{seed}\n\n{HEAD}\n{fns}\n{tests}\n")
    try:
        mod = A.load_file(p); ck = A.Checker(mod); ck.check(); codes = {t[0]: t[2] for t in mod.tests}
        if ck.errors: return p, len(codes), "check", f"{ck.errors[0]['code']} {ck.errors[0]['message']}"
        for t in mod.tests:
            r = A.run_unit_test(mod, *t)
            if r["status"] != "passed" and not (codes[t[0]] in BROKEN and r.get("got") in BROKEN): return p, len(codes), f"test {t[0]}", str(r.get("got") or r.get("error"))
        return p, len(codes), None, None
    except A.AxError as e: return p, 0, "load", str(e)
    except Exception as e: return p, 0, "crash", repr(e)


DECL = "type Q { name: List<Int>, call: Int }\nfn small(n: Int) -> Bool requires n < 3 { true }\nfn odd(n: Int) -> Int effects fail { if n > 5 { fail(\"big\"); } n }\n"
I = "fn f(n: Int) -> Int "
L = "fn f(xs: List<Int>, n: Int) -> List<Int> "
R = "\ntest t fails E_REQUIRES: f(5)"
CASES = [  # (name, program, "ok" (it checks and its tests pass) or the code of its error); what the random programs do not have: mistakes, and rare forms
    ("unread let", I + "{ let x = [1][n]; 3 }" + R, "ok"), ("overwritten var", I + "{ var x = [1][n]; x = 2; x }" + R, "ok"),
    ("unread let in a branch", I + "{ var s = 0; if n > 2 { let x = [1][n]; s += 1; } s }" + R, "ok"),
    ("unread call in a branch", I + "{ var s = 0; if n > 1 { let ok = small(n); s += 1; } s }" + R, "ok"),
    ("unread assignment in a branch", I + "{ var y = 0; if n > 2 { y = [1][n]; } 3 }" + R, "ok"), ("unread element", I + "{ var s = [1]; s[n] = 3; 3 }" + R, "ok"),
    ("unread push", "fn f(n: Int) -> Unit { var xs = [1]; xs.push(1 / (n - 5)) }\ntest t fails E_REQUIRES: f(5) == f(5)", "ok"),
    ("condition of a branch without effect", I + "{ var s = 0; if n > 1 { if [1][n] > 0 { s = 1; } } 3 }" + R, "ok"),
    ("loop without effect in a branch", I + "{ var s = 0; if n > 1 { var i = 0; while i < n { s = s + [1][i]; i = i + 1; } } 3 }" + R, "ok"),
    ("before a break", I + "{ var s = 0; for i in 0..n { if i > 2 { let q = 1 / (i - 3); break; } s += i; } s }" + R, "ok"),
    ("a mistake before a failure", I + 'effects fail { var x = [1]; if n > 0 { x[9] = 2; if n > 1 { fail("no"); } } x[0] }' + R, "ok"),
    ("a failure before a mistake", I + "effects fail { var s = 0; for i in 0..1 { s = odd(n + 1); let q = 1 / (n - 5); } s }\ntest t fails fail: f(5)", "ok"),
    ("the start of a range first", I + "effects fail { var s = 0; for i in odd(n + 1)..(1 / (n - 5)) { s += i; } s }\ntest t fails fail: f(5)", "ok"),
    ("unread type error", I + '{ let x = 1 + "a"; 3 }', "E_TYPE"), ("unread field", "fn f(q: Q) -> Int { let x = q.nme; 3 }", "E_UNBOUND"),
    ("unread type error in a branch", I + '{ var s = 0; if n > 1 { let x = n + "a"; s += 1; } s }', "E_TYPE"),
    ("wrong declaration", I + "{ let x: Str = n; n }", "E_TYPE"), ("wrong declaration, read", I + "{ let x: Str = 5; x + 1 }", "E_TYPE"),
    ("wrong declaration in a loop", I + "{ var s = 0; for i in 0..n { let x: Str = i; s += 1; } s }", "E_TYPE"),
    ("wrong assignment", I + '{ var x: Int = 1; if n > 0 { x = "s"; } 3 }', "E_TYPE"), ("unknown type", I + "{ let x: Nonsense = 5; 3 }", "E_TYPE_SYNTAX"),
    ("declared empty list", 'fn f(b: Bool) -> Str { let xs: List<Str> = if b { [] } else { [] }; var s = "x"; for x in xs { if x <= x { break; } s = s + x; } s }\ntest t: f(true) == "x"', "ok"),
    ("declared function", I + "{ let g: Fn(Int) -> Int = |k| k + 1; let unused: Fn(Int) -> Int = |k| k * 2; g(n) }\ntest t: f(1) == 2", "ok"),
    ("unknown variable in a loop", I + "{ for i in 0..n { y = i; } 1 }", "E_UNBOUND"), ("unknown variable in a branch", I + "{ for i in 0..n { if i > 1 { y = i; } } 1 }", "E_UNBOUND"),
    ("assigned parameter of a pattern", "fn f(o: Option<Int>) -> Int { match o { Some(n) => { n = 3; }, None => {} } 1 }", "E_SYNTAX"),
    ("arguments called name and call", I + "{ var s = 0; for i in 0..n { let q = i * 2; s += q; let p = Q(name: [1, 2], call: 1); s += p.name.len() + p.call; } s }\ntest t: f(2) == 8", "ok"),
    ("push as a value", L + "{ if n > 2 { xs } else { xs.push(n) } }\ntest t: f([1], 1) == [1, 1]", "ok"),
    ("push as the value of a let", L + "{ let ys = if n > 2 { xs } else { xs.push(n) }; ys + xs }\ntest t: f([1], 2) == [1, 2, 1]", "ok"),
    ("push as a statement", L + "{ var ys = xs; if n > 0 { ys.push(n) } else { ys.pop() } ys }\ntest t: f([1], 2) == [1, 2]", "ok"),
    ("comparison of a comparison", "fn f(a: Int, b: Int, c: Bool) -> Bool { (a < b) == c }\ntest t: f(1, 2, true)", "ok"),
    ("sort before the type is known", I + "{ var xs = []; let ys = xs.sort(); xs.push([1]); ys.len() + xs.len() }", "E_TYPE"),
    ("a list in itself", I + "{ var xs = []; for i in 0..n { xs.push(xs); } xs.len() }", "E_TYPE"), ("chain", "fn f(a: Int, b: Int, c: Int) -> Bool { a < b < c }", "E_SYNTAX"),
]


# Operations on a list or an option whose type only the loop shows that fills it: `var xs = []; for i in 0..3 { xs.push(i); }`. All are accepted.
LATE = {"i": """
    xs.sort().len(); xs.sum(); xs[0]; xs.last(); xs.contains(1); xs.find(1) == Some(1); xs.reverse().len(); xs.map(|x| x + 1).len();
    xs.filter(|x| x > 0).len(); xs.fold(0, |a, x| a + x); xs.any(|x| x > 1); xs.all(|x| x > 1); xs.count(|x| x == 1); xs.position(|x| x == 2) == Some(2);
    xs.slice(0, 1).len(); (xs + [1]).len(); (xs + xs).len(); xs == [0, 1, 2]; xs[0] + 1; -xs[0]; abs(xs[0]); min(xs[0], 1); max(xs[0], xs[1]); xs[0] < xs[1];
    xs[0] < 1; xs[0] % 2 == 0; to_str(xs[0]).len(); xs[0].to_str().len(); xs[0] == xs[1]; xs.set(0, 5).len(); xs.pop().len(); cons(1, xs).len();
    Some(xs[0]) == Some(0); unwrap_or(xs.find(9), xs[0]); ints(xs); int(xs[0]); P(a: xs[0]).a; if xs[0] == 0 { 1 } else { 2 }; xs[0] * xs[0]; xs[0] / 1;
    div(xs[0], 1); xs[0] & 1; to_float(xs[0]) < 1.0; to_u64(xs[0]) == 0u64; range(xs[1]).len()""", "to_str(i)": """
    xs.sort().len(); xs.join("-").len(); xs[0].len(); xs.contains("0"); xs[0].contains("0"); xs.find("0") == Some(0); xs[0].find("0") == Some(0);
    xs.map(|x| x + "a").len(); xs.filter(|x| x == "0").len(); xs.fold("", |a, x| a + x).len(); xs.any(|x| x.len() > 1); xs[0] + "a" == "0a";
    xs[0] + xs[1] == "01"; "a" + xs[0] == "a0"; xs[0] < xs[1]; xs[0] < "a"; xs[0].trim().len(); xs[0].split(",").len(); xs[0].chars().len();
    xs[0].parse_int() == Some(0); xs[0].slice(0, 1).len(); xs[0].starts_with("0"); xs[0].upper().len(); xs[0].is_digit(); xs[0][0] == "0"; xs[0].code();
    strs(xs); xs == ["0", "1", "2"]; xs[0].reverse().len(); xs.last().len(); (xs + ["a"]).len()""", "Some(i)": """
    o == Some(1); is_some(o); is_none(o); unwrap_or(o, 0); match o { Some(k) => k + 1, None => 0 }; match o { Some(k) => k.to_str().len(), None => 0 };
    opt(o); if o == None { 0 } else { 1 }; [o].len()"""}


def late():
    """One module with a function for each operation in LATE."""
    out = ["type P { a: Int }", "fn ints(xs: List<Int>) -> Int { xs.len() }", "fn int(x: Int) -> Int { x }", "fn strs(xs: List<Str>) -> Int { xs.len() }", "fn opt(o: Option<Int>) -> Int { unwrap_or(o, 0) }"]
    for v, ops in LATE.items():
        for op in re.split(r";\s+", " ".join(ops.split())):
            fill = f"var o = None; for i in 0..3 {{ if i == 1 {{ o = {v}; }} }}" if "Some" in v else f"var xs = []; for i in 0..3 {{ xs.push({v}); }}"
            out.append(f"fn late{len(out)}() -> Bool {{ {fill} let r = {op}; [r].len() == 1 }}\ntest late{len(out)}: late{len(out)}()")
    return "\n".join(out) + "\n"


def core_import(keep):
    """A core program may import a surface module with declared variables."""
    import axon as A; p = os.path.join(keep, "core.ax")
    with open(os.path.join(keep, "low.axs"), "w") as f: f.write("module low\npub fn g(n: Int) -> Int { let x: Int = n + 1; let y: Str = \"a\"; x + y.len() }\n")
    with open(p, "w") as f: f.write("(module core)\n(import low)\n(fn f (params (n Int)) (returns Int) (effects) (body (low.g n)))\n(test a (= (f 1) 3))\n")
    try: m = A.load_file(p); ck = A.Checker(m); ck.check(); bad = ck.errors or [r for t in m.tests for r in [A.run_unit_test(m, *t)] if r["status"] != "passed"]
    except Exception as e: bad = repr(e)
    return {"file": p, "at": "a core program imports a surface module", "got": str(bad)} if bad else None


def case(a):
    name, src, want, keep = a; import axon as A; p = os.path.join(keep, "case_" + re.sub(r"\W+", "_", name) + ".axs")
    with open(p, "w") as f: f.write(f"module m\n\n{DECL}{src}\n")
    try:
        mod = A.load_file(p); ck = A.Checker(mod); ck.check()
        got = ck.errors[0]["code"] if ck.errors else next((f"{r.get('got') or r.get('error')}" for t in mod.tests for r in [A.run_unit_test(mod, *t)] if r["status"] != "passed"), "ok")
    except A.AxError as e: got = e.d["code"]
    except Exception as e: got = repr(e)
    return None if got == want else {"file": p, "at": name, "got": f"{got} instead of {want}"}


def compiled(lo, n, keep):
    """All programs in one crate; their unit tests are the tests of the crate."""
    parts = [program(s, prefix=f"p{s}_") for s in range(lo, lo + n)]; p, out = os.path.join(keep, "many.axs"), os.path.join(keep, "crate")
    with open(p, "w") as f: f.write("module many\n\n" + HEAD + "\n" + "\n".join(x for x, _ in parts) + "\n" + "\n".join(t for _, t in parts) + "\n" + late().replace("type P { a: Int }\n", "").replace("P(a: xs[0]).a", "xs[0]"))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "rust", p, out], capture_output=True, text=True)
    if r.returncode: return 0, [{"file": p, "at": "rust", "got": (r.stdout + r.stderr)[-1500:]}]
    r = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=out, capture_output=True, text=True); m = re.search(r"(\d+) passed; (\d+) failed", r.stdout)
    if not m: return 0, [{"file": p, "at": "cargo", "got": r.stderr[:3000]}]
    return int(m[1]), [{"file": p, "at": x, "got": " ".join(y.split())[:300]} for x, y in re.findall(r"---- (\S+) stdout ----\n(.*?)(?=\n----|\nfailures:|\Z)", r.stdout, re.S)]


def main():
    ap = argparse.ArgumentParser(); o = ap.add_argument
    o("--n", type=int, default=400); o("--from", type=int, default=0, dest="lo"); o("--jobs", type=int, default=6); o("--rust", action="store_true"); o("--keep", default="")
    a = ap.parse_args(); keep = a.keep or tempfile.mkdtemp(prefix="axon-programs-"); os.makedirs(keep, exist_ok=True)
    if a.rust: tests, bad = compiled(a.lo, a.n, keep); wrong = len(bad)
    else:
        with cf.ProcessPoolExecutor(a.jobs) as ex: done = list(ex.map(check, [(s, keep) for s in range(a.lo, a.lo + a.n)], chunksize=2))
        bad = [{"file": p, "at": at, "got": got[:300]} for p, _, at, got in done if at]; tests = sum(n for _, n, _, _ in done); wrong = len(bad)
        bad = [b for b in map(case, [(*c, keep) for c in [*CASES, ("late types", late(), "ok")]]) if b] + [b for b in [core_import(keep)] if b] + sorted(bad, key=lambda b: os.path.getsize(b["file"])); wrong = len(bad)
    ok = not bad; what = f"{a.n} random programs{' compiled to Rust' if a.rust else f' and {len(CASES) + 2} cases'}"
    if ok and not a.keep: import shutil; shutil.rmtree(keep, ignore_errors=True)
    print(json.dumps({"ok": ok, "summary": f"OK: {what} compute what an independent evaluator computes ({tests} tests)" if ok else
                      f"FAIL: {wrong} {'tests' if a.rust else 'programs'} of {what} differ", "tests": tests, "failures": bad[:20], "groups": dict(collections.Counter(
                          re.sub(r"\d+", "N", b["got"])[:70] for b in bad).most_common(12))}, indent=1, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
