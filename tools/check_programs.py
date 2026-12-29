#!/usr/bin/env python3
"""A program computes what it says (v0.105).

Generates random programs (Int, U64, Bool, Str, lists, options, a record, a recursive sum type; expressions, lambdas, `if` and `match` as values and as
statements, loops, assignments, break, continue, return, fail) and computes the result of every call with an evaluator of its own, in Python, that is built
next to the source text and shares no code with Axon. Each result, broken contract, overflow and declared failure becomes a unit test of the program.
All programs must check and all tests must pass. CASES below are fixed programs, most of them with a mistake that must be found.

With --rust the programs are compiled together and their tests run in Rust (needs cargo).

Since v0.106 the programs also use patterns (literals, ranges, `|`, nested, guards, several values), `if let`, `let ... else`, slices and `a..=b`; since v0.107
tuples, and every fifth program is translated in the way that is meant for large functions (`Translator.once`); since v0.111 `match try f(x)`.

usage: python3 tools/check_programs.py [--n PROGRAMS] [--from SEED] [--jobs N] [--rust] [--old] [--keep DIR]        exit 0 iff everything holds
AXON_ROOT=DIR tests another checkout; --old leaves out what is new in v0.106 (negative control: 254 of the first 400 such programs fail in v0.104).

Of two broken contracts or overflows in the same iteration of a loop either may be reported; the tool accepts both.
"""
import argparse, collections, concurrent.futures as cf, itertools, json, math, os, random, re, signal, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.setrecursionlimit(20000)
M, LI, LS, OI, P, E, U = 2**63, "List<Int>", "List<Str>", "Option<Int>", "P", "E", "U64"
TYPES = ["Int", "Int", "Int", "Bool", "Str", LI, LI, LS, OI, P, E, U]
T2, TI, T3, LT = "(Int, Str)", "(Int, Int)", "(Str, (Int, Bool), E)", "List<(Int, Str)>"  # v0.107
PARTS = {T2: ["Int", "Str"], TI: ["Int", "Int"], T3: ["Str", "(Int, Bool)", E], "(Int, Bool)": ["Int", "Bool"]}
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
        return {LI: "[0].slice(0, 0)", LS: '["a"].slice(0, 0)', OI: "[1].find(2)", LT: '[(0, "")].slice(0, 0)'}[t]
    if t == "Int": return str(v) if v >= 0 else f"({v})"
    if t == U: return f"{v}u64"
    if t == "Bool": return "true" if v else "false"
    if t == "Str": return '"' + v + '"'
    if t in (LI, LS): return "[" + ", ".join(lit(x, "Int" if t == LI else "Str") for x in v) + "]"
    if t == LT: return "[" + ", ".join(lit(x, T2) for x in v) + "]"
    if t in PARTS: return "(" + ", ".join(lit(x, p, rust) for x, p in zip(v[1:], PARTS[t])) + ")"
    if t == OI: return "None" if v is None else f"Some({lit(v[0], 'Int')})"
    if t == P: return f"P(a: {lit(v[1], 'Int')}, s: {lit(v[2], 'Str')}, xs: {lit(v[3], LI)})"
    return "A" if v[0] == "A" else f"B({lit(v[1], 'Int')})" if v[0] == "B" else f"C({lit(v[1], E)}, {lit(v[2], E)})"


def closed(lo, hi, incl):
    """Python function of a range pattern."""
    return lambda v: (lo is None or lo <= v) and (hi is None or (v <= hi if incl else v < hi))


class Gen:
    tuples = True  # v0.107
    patterns = True  # v0.106: `match` with any patterns, `if let`, `let ... else`, early exits in values, slices, a..=b

    def __init__(self, seed, prefix=""): self.r, self.fns, self.n, self.prefix, self.rust = random.Random(seed), [], 0, prefix, bool(prefix)

    def type(self): return self.r.choice([T2, TI, T3, LT]) if self.tuples and self.r.random() < .25 else self.r.choice(TYPES)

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
        if t in PARTS: return ("T", *[self.value(p, d - 1) for p in PARTS[t]])
        if t == LT: return tuple(self.value(T2) for _ in range(r.choice([0, 1, 2, 3])))
        k = r.random()
        return ("A",) if d == 0 or k < .3 else ("B", self.value("Int")) if k < .6 else ("C", self.value(E, d - 1), self.value(E, d - 1))

    def var(self, t, env):
        vs = [n for n, (vt, _) in env.items() if vt == t]
        if not vs: return None
        n = self.r.choice(vs); return n, lambda e: e[n]

    # ---- patterns: (text, matcher(value, bindings) -> bool, [(variable, type)])
    def pat(self, t, d, side):
        r = self.r; k = r.random()
        if k < .16: return "_", lambda v, b: True, []
        if t in PARTS and d > 0:
            ps = [self.pat(x, d - 1, side) for x in PARTS[t]]
            return f"({', '.join(a for a, _, _ in ps)})", lambda v, b: all([f(x, b) for (_, f, _), x in zip(ps, v[1:])]), [x for _, _, vs in ps for x in vs]
        if k < .34 or t in (LI, LS, LT) or d <= 0 and t in (OI, P, E, *PARTS):
            n = self.name("w")

            def bind(v, b): b[n] = v; return True
            return n, bind, [(n, t)]
        if t == "Bool": c = r.random() < .5; return str(c).lower(), lambda v, b: v == c, []
        if t in ("Int", U, "Str"):
            vals = {"Int": [0, 1, 2] if self.few else [0, 1, 2, 3, 5, 7, -1, -2, 10, -7], U: [0, 1, 2, 3, 9], "Str": ["", "a", "b", "ab", "c0", "-"]}[t]; tests = []
            for _ in range(r.choice([1, 1, 1, 2, 3])):
                c = r.choice(vals); q = str(c) if t == "Int" else lit(c, t)
                if r.random() < .7: tests.append((q, closed(c, c, True))); self.seen[t].add(c); continue
                c2 = r.choice(vals); incl = r.random() < .5; op = "..=" if incl else ".."; z = str(c2) if t == "Int" else lit(c2, t)
                if r.random() < .3 and c not in ("", 0): tests.append((q + "..", closed(c, None, True)) if side else (op + z, closed(None, c2, incl)))
                elif c < c2 or incl and c == c2: tests.append((q + op + z, closed(c, c2, incl)))
                else: tests.append((q, closed(c, c, True)))
                self.seen[t] |= {c, c2}
            return " | ".join(q for q, _ in tests), lambda v, b: any([f(v) for _, f in tests]), []
        if t == OI:
            if k < .5: return "None", lambda v, b: v is None, []
            a, f, vs = self.pat("Int", d - 1, side); return f"Some({a})", lambda v, b: v is not None and f(v[0], b), vs
        if t == P:
            ps = [self.pat(x, d - 1, side) for x in ("Int", "Str", LI)]
            return f"P({', '.join(a for a, _, _ in ps)})", lambda v, b: all([f(x, b) for (_, f, _), x in zip(ps, v[1:])]), [x for _, _, vs in ps for x in vs]
        if k < .5: return "A", lambda v, b: v[0] == "A", []
        if k < .75: a, f, vs = self.pat("Int", d - 1, side); return f"B({a})", lambda v, b: v[0] == "B" and f(v[1], b), vs
        if k < .82: a, f, vs = self.pat("Int", 0, side); return f"A | B({a if not vs else '_'})", lambda v, b: v[0] == "A" or v[0] == "B" and f(v[1], b), []
        (a, f, vs), (c, g, ws) = self.pat(E, d - 1, side), self.pat(E, d - 1, side)
        return f"C({a}, {c})", lambda v, b: v[0] == "C" and f(v[1], b) and g(v[2], b), vs + ws

    def pool(self, t, d):
        """Values of every kind that the patterns tell apart: their literals and the neighbours of these, in constructors up to the depth d."""
        near = lambda xs: sorted({y for x in xs for y in (x - 1, x, x + 1)})
        if t == "Int": return near(self.seen["Int"]) or [0]
        if t == U: return [x for x in near(self.seen[U]) if x >= 0] or [0]
        if t == "Str": return sorted({y for x in self.seen["Str"] for y in (x, x + "!", x[:-1] + chr(ord(x[-1]) - 1) + "z" if x else "")} | {"zz"})
        if t == "Bool": return [True, False]
        if t in (LI, LS, LT): return [()]
        if t in PARTS: return [("T", *vs) for vs in itertools.product(*[self.pool(p, 0) + [("C", ("A",), ("A",))] * (p == E) for p in PARTS[t]])]
        if t == OI: return [None] + [(x,) for x in self.pool("Int", 0)]
        if t == P: return [("P", x, y, ()) for x in self.pool("Int", 0) for y in self.pool("Str", 0)]
        low = [("A",)] + [("B", x) for x in self.pool("Int", 0)]
        if d == 0: return low
        sub = self.pool(E, d - 1); return low + [("C", x, y) for x in sub for y in sub]

    def rows(self, env, pure, result, most=5):
        """A `match` on one to three values. `result(env)` makes the body of a case: (text, function)."""
        r = self.r; ts = [r.choice(["Int", "Int", "Bool", "Str", OI, OI, E, E, P, U] + [T2, TI, T3] * self.tuples) for _ in range(r.choice([1, 1, 1, 1, 2, 2, 3]))]
        vals = [self.expr(t, env, 1, pure) for t in ts]; side = r.random() < .5; self.seen = {"Int": set(), U: set(), "Str": set()}; self.few = E in ts or T3 in ts
        deep = 2 if len(ts) == 1 else 1; found = []
        for _ in range(r.randint(1, most)):  # (a, b) | (c, d) => ...: only without variables here
            row = [[self.pat(t, deep, side) for t in ts] for _ in range(2 if len(ts) > 1 and r.random() < .4 else 1)]
            found.append((row if not any(vs for ps in row for _, _, vs in ps) else row[:1], r.random() < .25))
        pools = [self.pool(t, deep) for t in ts]
        while math.prod(map(len, pools)) > 20000: pools.pop(); ts.pop(); vals.pop(); found = [([ps[:-1] for ps in row][:len(row) if len(ts) > 1 else 1], g) for row, g in found]
        left = list(itertools.product(*pools)); cases = []
        def fits(row, vs, b): return any(all([p[1](v, b) for p, v in zip(ps, vs)]) for ps in row)
        for row, guarded in [*found, ([[("_", lambda v, b: True, [])] * len(ts)], False)]:
            hit = [vs for vs in left if fits(row, vs, {})]; ps = row[0]
            if not hit: continue  # another case covers it, which is an error
            if not cases and not guarded and len(hit) == len(left): continue
            names = [x for _, _, vs in ps for x in vs]; env2 = {**env, **{n: (t, False) for n, t in names}}
            g, fg = self.expr("Bool", env2, 1, pure) if guarded else (None, None)
            if not guarded: hits = set(map(id, hit)); left = [vs for vs in left if id(vs) not in hits]
            if len(ts) == 1 and any(" | " in a and not a.startswith("(") for a, _, _ in ps) and ts[0] in PARTS: continue
            head = ps[0][0] if len(ts) == 1 else "_" if all(a == "_" for a, _, _ in ps) else " | ".join("(" + ", ".join(a for a, _, _ in ps) + ")" for ps in row)
            cases.append((head + (f" if {g}" if g else ""), row, fg, result(env2)))
        if not cases: return None
        what = vals[0][0] if len(ts) == 1 else "(" + ", ".join(a for a, _ in vals) + ")"

        def go(e):
            vs = [f(e) for _, f in vals]
            for _, row, fg, (_, f) in cases:
                b = {}
                if fits(row, vs, b):
                    e.update(b)
                    if fg is None or fg(e): return f(e)
            raise AssertionError("no case")
        return what, [(h, x) for h, _, _, (x, _) in cases], go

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
        if self.patterns and d > 1 and r.random() < .12:
            m = self.rows(env, pure, lambda env2: self.expr(t, env2, d - 2, pure))
            if m: return f"(match {m[0]} {{ {', '.join(f'{h} => {x}' for h, x in m[1])} }})", m[2]
        if self.tuples and r.random() < .07:  # p.0, p.1.0, xs[i].1
            at = [(q, i) for q, ps in PARTS.items() for i, p in enumerate(ps) if p == t and q != "(Int, Bool)"]
            if at and r.random() < .7: q, i = r.choice(at); a, fa = X(q); return f"{a}.{i}", lambda e: fa(e)[1 + i]
            if t in ("Int", "Bool") and r.random() < .5: a, fa = X(T3); i = int(t == "Bool"); return f"{a}.1.{i}", lambda e: fa(e)[2][1 + i]
            if t in PARTS[T2] and (y := X(LT)) and "[]" not in y[0]: i = PARTS[T2].index(t); (a, fa), (b, fb) = y, X("Int"); return f"{a}[{b}].{i}", lambda e: idx(fa(e), fb(e))[1 + i]
        if self.tuples and r.random() < .1:  # v0.111: the failure of a call as a value; an overflow or a broken contract is none
            fs = [g for g in self.fns if g["fail"]]
            if fs:
                g = r.choice(fs); args = [self.expr(pt, env, d - 1, True) for _, pt in g["params"]]; fa = [f for _, f in args]; n, q = self.name("m"), self.name("m")
                (a, fv), (b, fe) = self.expr(t, {**env, n: (g["ret"], False)}, d - 1, pure), self.expr(t, {**env, q: ("Str", False)}, d - 1, pure)

                def caught(e):
                    vs = [f(e) for f in fa]
                    try: v = g["run"](vs)
                    except Err as x:
                        if x.args[0] != "fail": raise
                        e[q] = "no"; return fe(e)
                    e[n] = v; return fv(e)
                arms = [f"Ok({n}) => {a}", f"Err({q}) => {b}"]; r.shuffle(arms)
                return f"(match try {g['name']}({', '.join(a for a, _ in args)}) {{ {', '.join(arms)} }})", caught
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
        if t in PARTS:
            xs = [X(p) for p in PARTS[t]]; return "(" + ", ".join(a for a, _ in xs) + ")", lambda e: ("T", *[f(e) for _, f in xs])
        if t == LT: return self.e_lt(X, env, d, pure)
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
        if k == 7: a, fa = X("Str"); return f"{a}.trim()", lambda e: fa(e).strip(" \t\n\r")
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
            w = r.random() if self.patterns else 1
            if w < .3: return f"{a}[{i}..{b}]", sl
            if w < .5: return f"{a}[{i}..]", lambda e: (lambda xs, j: xs[j:] if 0 <= j <= len(xs) else idx((), 0))(fa(e), fi(e))
            if w < .7: return f"{a}[..{b}]", lambda e: (lambda xs, q: xs[:q] if 0 <= q <= len(xs) else idx((), 0))(fa(e), fb(e))
            return f"{a}.slice({i}, {b})", sl
        if k == 9: a, fa = X("Int"); return f"range({a} % 5)", lambda e: (lambda n: tuple(range(n)) if n >= 0 else idx((), 0))(rem(fa(e), 5))
        if k == 10: (a, fa), (b, fb) = X("Int"), X(LI); return f"cons({a}, {b})", lambda e: size((fa(e),) + fb(e))
        xs = [X("Int") for _ in range(r.randint(1, 3))]; return "[" + ", ".join(a for a, _ in xs) + "]", lambda e: tuple([f(e) for _, f in xs])

    def lam_pair(self, rt, env, d):
        """|(a, b)| ... for the elements of a List<(Int, Str)>"""
        a, b = self.name("k"), self.name("k"); one = self.r.random() < .3; x, f = self.expr(rt, {**env, a: ("Int", False), **({} if one else {b: ("Str", False)})}, d, True)

        def make(e):
            def go(v): e[a], e[b] = v[1], v[2]; return f(e)
            return go
        return f"|({a}, {'_' if one else b})| {x}", make

    def e_lt(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 5)
        if k == 0 and (y := X(LT)) and "[]" not in y[0]: a, fa = y; l, fl = self.lam_pair("Bool", env, d - 1); return f"{a}.filter({l})", lambda e: (lambda xs, g: tuple([x for x in xs if g(x)]))(fa(e), fl(e))
        if k == 1: a, fa = X(LI); l, fl = self.lam(["Int"], T2, env, d - 1); return f"{a}.map({l})", lambda e: (lambda xs, g: tuple([g(x) for x in xs]))(fa(e), fl(e))
        if k == 2: (a, fa), (b, fb) = X(LT), X(T2); return f"{a}.push({b})", lambda e: size(fa(e) + (fb(e),))
        if k == 3: a, fa = X(LT); return f"{a}.reverse()", lambda e: fa(e)[::-1]
        xs = [X(T2) for _ in range(r.randint(1, 3))]; return "[" + ", ".join(a for a, _ in xs) + "]", lambda e: tuple([f(e) for _, f in xs])

    def e_ls(self, X, env, d, pure):
        r = self.r; k = r.randint(0, 4)
        if k == 1 and self.tuples and r.random() < .5 and (y := X(LT)) and "[]" not in y[0]: a, fa = y; l, fl = self.lam_pair("Str", env, d - 1); return f"{a}.map({l})", lambda e: (lambda xs, g: tuple([g(x) for x in xs]))(fa(e), fl(e))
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

    def choice(self, env, d, loop, ret):
        """Statements of v0.106."""
        r = self.r; k = r.random(); D = self.depth; body = lambda env2: self.block(env2, max(d - 1, 0), loop, ret, r.randint(1, 2))
        if k < .5:
            m = self.rows(env, False, lambda env2: self.block(env2, max(d - 1, 0), loop, ret, 1), 2)  # code after a `return` in a case is copied into the others
            return m and ([f"match {m[0]} {{"] + [y for h, x in m[1] for y in [f"    {h} => {{"] + self.body(self.body(x)) + ["    },"]] + ["}"], m[2])
        o, fo = self.expr(OI, env, D); n = self.name("m"); w = r.choice(vals := [None, None, 0, 1, 2, 5]) if k < .75 else None; x = self.name()
        x1, f1 = self.expr(ret, env, 1); out = r.random() < .3 and loop
        if k < .75:  # if let
            env2 = env if w is not None else {**env, n: ("Int", False)}; (a, fa), (b, fb) = body(env2), body(env)

            def il(e):
                v = fo(e)
                if v is None or w is not None and v[0] != w: return fb(e)
                if w is None: e[n] = v[0]
                fa(e)
            return [f"if let Some({n if w is None else w}) = {o} {{"] + self.body(a) + ["} else {"] + self.body(b) + ["}"], il

        def leave(e):
            if out: raise Brk()
            raise Ret(f1(e))
        end = "break" if out else f"return {x1}"
        if k < .87:  # let ... else
            env[n] = ("Int", False)

            def le(e):
                v = fo(e)
                if v is None: leave(e)
                e[n] = v[0]
            return [f"let Some({n}) = {o} else {{ {end} }}"], le
        a, fa = self.expr("Int", {**env, n: ("Int", False)}, 1); v1 = r.choice([0, 1, 2, 5]) if self.tuples and r.random() < .5 else None; a1, fa1 = self.expr("Int", env, 1); up = [q for q, (t, m) in env.items() if m and t == "Int"]; plus = up and r.random() < .5; q = r.choice(up) if plus else x
        if not plus: env[x] = ("Int", True)

        def ea(e):
            old = e[q] if plus else 0; v = fo(e)
            if v is None: leave(e)
            if v[0] == v1: e[q] = i64(old + fa1(e)); return
            e[n] = v[0]; e[q] = i64(old + fa(e))
        return [f"{q} += " * bool(plus) + f"var {x} = " * (not plus) + f"match {o} {{ None => {end}, {f'Some({v1}) => {a1}, ' if v1 is not None else ''}Some({n}) => {a} }};"], ea

    def tuple_stmt(self, env, d, loop, ret):
        """Statements of v0.107."""
        r = self.r; k = r.random(); D = self.depth; open_ = lambda x: "[]" in x or "None" in x
        if k < .35:  # let (a, b) = p; var (a, b) = (x, y)
            t = r.choice([T2, TI, T3]); mut = r.random() < .5; x, f = self.expr(t, env, D); ann = f": {t}" if open_(x) or r.random() < .2 else ""; names = []

            def take(t, at):
                if t in PARTS and r.random() < .8: return "(" + ", ".join(take(p, at + (i + 1,)) for i, p in enumerate(PARTS[t])) + ")"
                if at and r.random() < .15: return "_"
                n = self.name(); names.append((n, t, at)); return n
            head = take(t, ())
            for n, t2, _ in names: env[n] = (t2, mut)

            def go(e):
                v = f(e)
                for n, _, at in names:
                    y = v
                    for i in at: y = y[i]
                    e[n] = y
            return [f"{'var' if mut else 'let'} {head}{ann} = {x};"], go
        ms = [(n, t) for n, (t, m) in env.items() if m]
        if k < .6 and len(ms) > 1:  # (a, b) = (x, y)
            to = r.sample(ms, 2 if len(ms) < 3 or r.random() < .7 else 3); xs = [self.expr(t, env, D) for _, t in to]

            def put(e):
                vs = [f(e) for _, f in xs]
                for (n, _), v in zip(to, vs): e[n] = v
            return [f"({', '.join(n for n, _ in to)}) = ({', '.join(a for a, _ in xs)});"], put
        if k < .7:  # let (a, Some(b)) = (x, o) else { ... }
            (a, fa), (o, fo) = self.expr("Int", env, 1), self.expr(OI, env, 1); x1, f1 = self.expr(ret, env, 1); n, m = self.name("m"), self.name("m"); pair = r.random() < .5
            q = self.name(); env[n] = env[m] = ("Int", False); pre = [f"let {q}: (Int, Option<Int>) = ({a}, {o});"] if pair else []

            def le(e):
                x, v = fa(e), fo(e)
                if v is None: raise Ret(f1(e))
                e[n], e[m] = x, v[0]
            return pre + [f"let ({n}, Some({m})) = {q if pair else f'({a}, {o})'} else {{ return {x1} }}"], le
        if d <= 0: return None
        count = r.random() < .5; t = LI if count else LT; x, f = self.expr(t, env, D); a, b = self.name("i"), self.name("i"); pre = []
        if "[]" in x: q = self.name(); pre, x = [f"let {q}: {t} = {x};"], q
        lines, go = self.block({**env, a: ("Int", False), b: ("Int" if count else "Str", False)}, d - 1, True, ret, r.randint(1, 3))

        def lp(e):
            for i, v in enumerate(f(e)):
                self.steps -= 1
                if self.steps < 0: raise Big()
                e[a], e[b] = (i, v) if count else v[1:]
                try: go(e)
                except Brk: break
                except Cont: continue
        return pre + [f"for ({a}, {b}) in {x}{'.enumerate()' * count} {{"] + self.body(lines) + ["}"], lp

    def stmt(self, env, d, loop, ret):
        r = self.r; D = self.depth
        if self.tuples and r.random() < .16: return self.tuple_stmt(env, d, loop, ret)
        if self.patterns and r.random() < .14: return self.choice(env, d, loop, ret)
        k = r.random()
        if k < .22 or not any(m for _, m in env.values()):
            t = self.type(); mut = r.random() < .65; x, f = self.expr(t, env, D); n = self.name(); env[n] = (t, mut)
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
                (a, fa), (b, fb) = self.expr("Int", env, 1), self.expr("Int", env, 1); et = "Int"; incl = self.patterns and r.random() < .4; head = f"for {n} in ({a} % 4)..{'=' * incl}({b} % 6) {{"; it = lambda e: range(rem(fa(e), 4), rem(fb(e), 6) + incl)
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
        r = self.r; name = f"{self.prefix}f{len(self.fns) + 1}"; ps = [(self.name("p"), self.type()) for _ in range(r.randint(1, 3))]; ret = self.type()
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


class Slow(BaseException): pass  # not caught by the programs or the tools
def slow(*_): raise Slow


def limited(f):
    """`f`, stopped after LIMIT seconds: a program must not take exponential time to load (v0.106)."""
    def g(a):
        signal.signal(signal.SIGALRM, slow); signal.alarm(LIMIT)
        try: return f(a)
        except Slow: return SLOW[f.__name__](a)
        finally: signal.alarm(0)
    return g


LIMIT, TOO_SLOW = 60, "took more than 60 s"
SLOW = {"check_": lambda a: (os.path.join(a[1], f"r{a[0]}.axs"), 0, "time", TOO_SLOW), "case_": lambda a: {"file": case_file(a), "at": a[0], "got": TOO_SLOW}}
def check(a): return limited(check_)(a)
def case(a): return limited(case_)(a)
def case_file(a): return os.path.join(a[3], "case_" + re.sub(r"\W+", "_", a[0]) + ".axs")


def check_(a):
    seed, keep, Gen.patterns, Gen.tuples = a; import axon as A, axon_surface as S
    S.COPIES = 8 if seed % 3 else 1  # with 1, almost every early exit is noted in a variable (see join_exits)
    S.STEPS = 5000 if seed % 5 else 0  # with 0, all functions are translated like large ones (see small_enough)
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
    # v0.107: `a` was 0; and code that doubled with every repetition of a statement (v0.106 did not finish loading any of these)
    ("a field beside a nested pattern in let else", "type W = W(x: Int, y: Option<Int>)\n" + I + "{ let W(a, Some(b)) = W(n, Some(2)) else { return 0; }; a * 10 + b }\ntest t: f(3) == 32", "ok"),
    ("a return in each of 24 loops", I + "{ var s = 0; " + "".join(f"if n > {i} {{ for x in [n, {i}] {{ if x == {i} + 90 {{ return s; }} }} s += 1; }} " for i in range(24)) + "s }\ntest t: f(5) == 5 && f(99) == 9", "ok"),
    ("a return in each of 20 values", I + "{ var s = 0; " + "".join(f"s += if n > {i} {{ 1 }} else {{ if n == {i} - 90 {{ return 7; }} 2 }}; " for i in range(20)) + "s }\ntest t: f(5) == 35 && f(-85) == 7", "ok"),
    ("16 nested loops and branches", I + "{ var s = 0; " + "".join(f"for i{i} in 0..1 {{ " if i % 2 else f"if n > {i} {{ " for i in range(16)) + "s += 1; if s > 50 { return s; } " + "} s = (s * 2 + 1) % 1000; " * 16 + "s }\ntest t: f(-1) == 1", "ok"),
    ("the smallest Int divided by -1", I + "{ (-9223372036854775807 - 1) / n }\ntest t fails E_OVERFLOW: f(-1) == 0\ntest u: f(1) < 0 && f(-2) == 4611686018427387904", "ok"),  # v0.114: no error in the interpreter up to v0.113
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
    # v0.106
    ("read in vain in a loop", I + "{ var v = 1; if n > 1 { v = [1][n]; } for i in 0..3 { if n == n { continue; } var w = v; } 3 }" + R, "ok"),
    ("read in vain in a while", I + "{ var v = 1; v = [1][n]; var i = 0; while i < 2 { i += 1; if n == n { continue; } let w = v; } 3 }" + R, "ok"),
    ("assigned and read in vain in a loop", I + "{ var v = 1; for i in 0..3 { if n == 4 { continue; } v = [1][n]; if n > 9 { break; } for j in 0..2 { if n == n { continue; } var w = v; } } 3 }" + R, "ok"),
    ("carried around a loop", I + "{ var v = 0; var s = 0; for i in 0..n { if i == 1 { continue; } s += v; v = i; } s }\ntest t: [f(1), f(3), f(4), f(5)] == [0, 0, 2, 5]", "ok"),
    ("every constructor is listed", "fn f(p: P2) -> Int { match p { A2(Some(0), x) | A2(x, Some(0)) => 1, A2(_, _) => 2, B2 => 3 } }\ntype P2 = A2(a: Option<Int>, b: Option<Int>) | B2\ntest t: [f(B2), f(A2(None, Some(0)))] == [3, 1]", "ok, 0 warnings"),
    ("a case stands for constructors", "fn f(p: P2, q: P2) -> Int { match (p, q) { (A2, _) => 1, (_, A2) => 2, _ => 3 } }\ntype P2 = A2 | B2 | C2\ntest t: [f(B2, B2), f(C2, A2)] == [3, 2]", "ok, 1 warnings"),
    ("one constructor needs no other case", "fn f(o: Option<Int>, q: Q) -> Int { match (o, q) { (_, Q(_, 0)) => 1, (Some(3), _) => 2, (None, _) => 3, (_, Q(_, _)) => 4 } }\ntest t: [f(None, Q([], 0)), f(Some(3), Q([], 1)), f(None, Q([], 1)), f(Some(1), Q([], 1))] == [1, 2, 3, 4]", "ok"),
    ("two ranges that are everything", I + "{ match n { ..=0 => 1, 1.. => 2 } }\ntest t: [f(0), f(1)] == [1, 2]", "ok"), ("two ranges that are not", I + "{ match n { ..=0 => 1, 2.. => 2 } }", "E_NONEXHAUSTIVE"),
    ("alternatives of several values", "fn f(a: Option<Int>, b: Option<Int>) -> Int { match (a, b) { (Some(x), None) | (None, Some(x)) if x > 0 => x, (Some(x), Some(y)) => x * y, (None, None) => 0, _ => -1 } }\ntest t: [f(Some(3), None), f(None, Some(4)), f(None, Some(-4)), f(Some(2), Some(5)), f(None, None)] == [3, 4, -1, 10, 0]", "ok"),
    ("an alternative without a value", "fn f(a: Bool, b: Bool) -> Int { match (a, b) { (true, _) | (_, true) => 1, (false, false) => 2 } }\ntest t: [f(true, true), f(false, true), f(false, false)] == [1, 1, 2]", "ok"),
    ("a value is computed once", I + 'effects io { match say(n) { 0 => 1, 1 | 2 => 2, x if x > 9 => 3, _ => 4 } }\nfn say(n: Int) -> Int effects io { print("x"); n }', "ok"),
    ("unread variable of a pattern", I + "{ match n / (n - 5) { x => 1 } }", "E_REDUNDANT_CASE"), ("a value that no case reads", I + "{ match (n, 1 / (n - 5)) { (1, _) => 1, _ => 2 } }" + R, "ok"),
    ("a guard sees the variables of its case only", "fn f(o: Option<Int>) -> Int { match o { Some(x) if x > 3 => x, Some(y) if x > 1 => y, _ => 0 } }", "E_UNBOUND"),
    ("the same name in two cases", "fn f(o: Option<Int>) -> Int { match o { Some(x) if x > 3 => x, Some(x) => { let y = x; y + 1 } None => { let y = 2; let x = 3; x * y } } }\ntest t: [f(Some(4)), f(Some(1)), f(None)] == [4, 2, 6]", "ok"),
    ("a changed variable is looked at once", I + "{ var k = n; match k { 1 => { k = 2; } 2 => { k = 1; } j => { k = k + j; } } k }\ntest t: [f(1), f(2), f(4)] == [2, 1, 8]", "ok"),
    ("a mistake in a guard", I + "{ match n { 1 if 1 / (n - 1) > 0 => 1, _ => 2 } }\ntest t fails E_REQUIRES: f(1)\ntest u: f(2) == 2", "ok"),
    ("the variable of let and of the case", "fn f(o: Option<Int>) -> Int { let x = match o { Some(x) => x, None => return 0 }; var y = 1; y += x; y }\ntest t: [f(Some(4)), f(None)] == [5, 0]", "ok"),
    ("let else in a loop", "fn f(xs: List<Option<Int>>) -> Int { var s = 0; for o in xs { let Some(x) = o else { continue }; if x < 0 { break } s += x; } s }\ntest t: f([Some(1), None, Some(2), Some(-1), Some(5)]) == 3", "ok"),
    ("a hole in a copied case", "fn f(o: Option<Int>) -> Int { match o { Some(1) => 1, Some(2) if 1 > 2 => 2, _ => ?? } }", "ok"),
    ("a variable that only another branch reads", "fn f(c: Bool, n: Int) -> Int { var s = 0; var t = 0; if n > 0 { var y = 0; if c { y = 1; s = 2; } if y > 0 { t = 1; } } s + t }\ntest t: [f(true, 1), f(false, 1)] == [3, 0]", "ok"),
    ("many early returns", "fn f(s: Str) -> Int {\n" + "".join(f'    if s.len() > {i} {{ if s[{i}] == "x" {{ return {i} }} }}\n' for i in range(25)) + '    -1\n}\ntest t: [f("aaax"), f("aaa"), f("")] == [3, -1, -1]', "ok"),
    ("many early exits of a loop", I + "{ var s = 0; for i in 0..n {\n" + "".join(f"    if i > {i} {{ if i % {i + 2} == {i + 1} {{ break }} else if i == {i + 7} {{ continue }} s += 1 }}\n" for i in range(12)) + "    s += 100 }\n    s }\ntest t: [f(1), f(2), f(3), f(9)] == [100, 100, 100, 100]", "ok"),
    ("largest number", "fn f(n: Int) -> Int { match n { -9223372036854775808 => 1, 0..=9223372036854775807 => 2, _ => 3 } }\ntest t: [f(-9223372036854775807 - 1), f(9223372036854775807), f(-1)] == [1, 2, 3]", "ok"),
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


def case_(a):
    name, src, want, keep = a; import axon as A; p = case_file(a)
    with open(p, "w") as f: f.write(f"module m\n\n{DECL}{src}\n")
    try:
        mod = A.load_file(p); ck = A.Checker(mod); ck.check()
        got = ck.errors[0]["code"] if ck.errors else next((f"{r.get('got') or r.get('error')}" for t in mod.tests for r in [A.run_unit_test(mod, *t)] if r["status"] != "passed"), "ok")
        if got == "ok" and want != "ok": got = f"ok, {sum(w['code'] == 'W_WILDCARD' for w in ck.warnings)} warnings"
    except A.AxError as e: got = e.d["code"]
    except Exception as e: got = repr(e)
    return None if got == want else {"file": p, "at": name, "got": f"{got} instead of {want}"}


# v0.106: types that only the checker knows: a declared `None` in a loop, an element that is never read, one name for two variables, a bare `None` in a `match`
KNOWN = """
fn known1(n: Int) -> Int { var s = 0; for i in 0..n { var e: Option<List<Int>> = None; if i > 1 { s += 1 } match e { Some(x) => { s += x.len() } None => { s += 2 } } } s }
fn known2(n: Int) -> Int { var s = 0; for i in 0..n { let e = None; let g = []; match e { Some(x) => { s += 1 } None => { s += 2 + g.len() } } } s }
fn known3(c: Bool) -> Int { if c { let x = None; match x { Some(y) => abs(y), None => 1 } } else { let x = None; match x { Some(y) => y.reverse().len(), None => 2 } } }
fn known4(n: Int) -> Int { match (None, n) { (Some(y), 1) => 1, _ => 2 } }
test known: [known1(3), known2(3), known3(true), known3(false), known4(1)] == [7, 6, 1, 2, 2]
"""
LEFT_OUT = []
BIG = 20000  # nodes of the core form: a few random programs are so large that rustc needs gigabytes for them


def nodes(x):
    n, todo = 0, [x]
    while todo:
        y = todo.pop(); n += 1
        if isinstance(y, list): todo += y
    return n


def small(a):
    s, keep = a; import axon as A; fns, _ = part = program(s, prefix=f"p{s}_"); p = os.path.join(keep, f"part{s}.axs")
    with open(p, "w") as f: f.write(f"module part{s}\n\n{HEAD}\n{fns}\n")
    try: return part if sum(nodes(f.body) for f in A.load_file(p).fns.values()) <= BIG else None
    except A.AxError: return part  # reported by the crate


def compiled(lo, n, keep, jobs):
    """All programs in one crate; their unit tests are the tests of the crate."""
    with cf.ProcessPoolExecutor(jobs) as ex: parts = [x for x in ex.map(small, [(s, keep) for s in range(lo, lo + n)]) if x]
    LEFT_OUT.append(n - len(parts)); p, out = os.path.join(keep, "many.axs"), os.path.join(keep, "crate")
    with open(p, "w") as f: f.write("module many\n\n" + HEAD + "\n" + "\n".join(x for x, _ in parts) + "\n" + "\n".join(t for _, t in parts) + "\n" + late().replace("type P { a: Int }\n", "").replace("P(a: xs[0]).a", "xs[0]") + KNOWN)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "rust", p, out], capture_output=True, text=True)
    if r.returncode: return 0, [{"file": p, "at": "rust", "got": (r.stdout + r.stderr)[-1500:]}]
    r = subprocess.run(["cargo", "test", "-q", "--offline"], cwd=out, capture_output=True, text=True); m = re.search(r"(\d+) passed; (\d+) failed", r.stdout)
    if not m: return 0, [{"file": p, "at": "cargo", "got": r.stderr[max(0, r.stderr.find("\nerror")):][:3000]}]
    return int(m[1]), [{"file": p, "at": x, "got": " ".join(y.split())[:300]} for x, y in re.findall(r"---- (\S+) stdout ----\n(.*?)(?=\n----|\nfailures:|\Z)", r.stdout, re.S)]


def main():
    ap = argparse.ArgumentParser(); o = ap.add_argument
    o("--n", type=int, default=400); o("--from", type=int, default=0, dest="lo"); o("--jobs", type=int, default=6); o("--rust", action="store_true"); o("--keep", default=""); o("--no-tuples", action="store_true"); o("--old", action="store_true")
    a = ap.parse_args(); Gen.patterns = not a.old; Gen.tuples = not (a.old or a.no_tuples); keep = a.keep or tempfile.mkdtemp(prefix="axon-programs-"); os.makedirs(keep, exist_ok=True)
    if a.rust: tests, bad = compiled(a.lo, a.n, keep, a.jobs); wrong = len(bad)
    else:
        with cf.ProcessPoolExecutor(a.jobs) as ex: cases = ex.map(case, [(*c, keep) for c in [*CASES, ("late types", late(), "ok")]]); done = list(ex.map(check, [(s, keep, Gen.patterns, Gen.tuples) for s in range(a.lo, a.lo + a.n)], chunksize=2)); cases = list(cases)
        bad = [{"file": p, "at": at, "got": got[:300]} for p, _, at, got in done if at]; tests = sum(n for _, n, _, _ in done); wrong = len(bad)
        bad = [b for b in cases if b] + [b for b in [core_import(keep)] if b] + sorted(bad, key=lambda b: os.path.getsize(b["file"])); wrong = len(bad)
    ok = not bad; what = f"{a.n - sum(LEFT_OUT)} random programs{f' compiled to Rust ({sum(LEFT_OUT)} larger ones left out)' if a.rust else f' and {len(CASES) + 2} cases'}"
    if ok and not a.keep: import shutil; shutil.rmtree(keep, ignore_errors=True)
    print(json.dumps({"ok": ok, "summary": f"OK: {what} compute what an independent evaluator computes ({tests} tests)" if ok else
                      f"FAIL: {wrong} {'tests' if a.rust else 'programs'} of {what} differ", "tests": tests, "failures": bad[:20], "groups": dict(collections.Counter(
                          re.sub(r"\d+", "N", b["got"])[:70] for b in bad).most_common(12))}, indent=1, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
