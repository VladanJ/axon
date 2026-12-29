#!/usr/bin/env python3
"""A second prover, to check the first one (v0.114).

axon_smt.py turns a function into conditions for z3. Its mistakes were in that translation, where a second solver cannot see them. This file does the same
job in another way, and shares no code with it:

  - it runs the function like the interpreter, with unknown inputs: every `if`, `match` and `&&` splits the run in two, and an overflow, a division by zero or
    a broken contract is the end of a run, not a condition that has to be proved on the side;
  - values of declared types, tuples and options are taken apart, so the solver only sees Int, Bool and Str;
  - the body of a function that is called is run too; nothing is taken from its contract;
  - the question is written as text for cvc5. z3 is not used.

A counterexample is run in the interpreter, which decides who is right.

It understands Int, Bool, Str, declared types, tuples, Option, lists, calls, `fail`, `try` and `fails if`. Lists as inputs, loops, recursion and types that
contain themselves are only followed up to a small size: a counterexample found there is a real one, but finding none is no proof ("bounded"). Not
understood: U64, Float, functions as values. Then it says so, and nothing is compared.

Every run ends with a test of itself: the bug with backslashes of v0.112 is put back, and the comparison has to notice.

usage: python3 tools/second_prover.py [--random N [--no-examples]] [--seed S] [--sabotage NAME] [FILE...]        exit 0 iff the provers never contradict each other
"""
import argparse, collections, glob, itertools, json, multiprocessing, os, re, signal, sys, time
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.environ.get("AXON_ROOT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
import axon as A
try: import cvc5
except ImportError: cvc5 = None

LO, HI = -2**63, 2**63 - 1
RUNS = 3000  # at most so many runs of one function


class NotUnderstood(Exception): pass
class TooMany(NotUnderstood): pass


class T:
    """An unknown Int, Bool or Str."""
    __slots__ = ("sort", "text")
    def __init__(self, sort, text): self.sort, self.text = sort, text


def lit(v):
    """A value as SMT-LIB text."""
    if isinstance(v, T): return v.text
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, int): return str(v) if v >= 0 else f"(- {-v})"
    if isinstance(v, str): return '"' + "".join(c if " " <= c <= "~" and c not in '"\\' else f"\\u{{{ord(c):x}}}" for c in v) + '"'
    raise NotUnderstood("a value that is no Int, Bool or Str")


def sort_of(v): return v.sort if isinstance(v, T) else "Bool" if isinstance(v, bool) else "Int" if isinstance(v, int) else "Str" if isinstance(v, str) else None


def no(c): return not c if isinstance(c, bool) else T("Bool", c.text[5:-1] if c.text.startswith("(not ") else f"(not {c.text})")


def both(cs, stop=False):
    """All of them (or, with stop=True, any of them)."""
    if any(c is stop for c in cs): return stop
    cs = [c for c in cs if not isinstance(c, bool)]
    return (not stop) if not cs else cs[0] if len(cs) == 1 else T("Bool", f"({'or' if stop else 'and'} {' '.join(c.text for c in cs)})")


class Run:
    """All runs of the functions of a module. `ev` gives a list of (conditions, kind, value): kind is "is" for a value, "fail" for `fail(value)`, "error" for a run
    that ends with the error `value`. The conditions of the results of one call exclude each other and cover everything."""

    def __init__(self, mod, size): self.mod, self.size, self.defs, self.names, self.count, self.active, self.cut = mod, size, [], [], 0, [], False

    def term(self, sort, text):
        """Long terms get a name, so that nothing grows without bound."""
        if len(text) > 160:
            n = f"t{len(self.defs)}"; self.defs.append(f"(define-fun {n} () {'String' if sort == 'Str' else sort} {text})"); return T(sort, n)
        return T(sort, text)

    def split(self, pc, c):
        """The conditions under which c holds, and under which it does not; None where that cannot be."""
        if isinstance(c, bool): return (pc, None) if c else (None, pc)
        n = no(c).text
        if c.text in pc: return pc, None
        if n in pc: return None, pc
        return (*pc, c.text), (*pc, n)

    def then(self, outs, f):
        """Go on with f(conditions, value) where there is a value."""
        r = []
        for pc, k, v in outs: r += f(pc, v) if k == "is" else [(pc, k, v)]
        self.count += len(r)
        if self.count > 40 * RUNS or len(r) > RUNS: raise TooMany("too many runs")
        return r

    def all(self, es, env, pc):
        """Several expressions, one after the other: the values as a list."""
        outs = [(pc, "is", [])]
        for e in es: outs = self.then(outs, lambda p, vs, e=e: [(q, k, [*vs, v] if k == "is" else v) for q, k, v in self.ev(e, env, p)])
        return outs

    def need(self, pc, c, error, value):
        """The value if c holds, else the error."""
        y, n = self.split(pc, c)
        return ([(y, "is", value)] if y is not None else []) + ([(n, "error", error)] if n is not None else [])

    def whole(self, pc, v):
        """The result of an operation on Int has 64 bits."""
        return self.need(pc, LO <= v <= HI if isinstance(v, int) else T("Bool", f"(<= {lit(LO)} {v.text} {lit(HI)})"), "E_OVERFLOW", v)

    def fork(self, pc, c, yes, other):
        """`yes` where c holds, `other` where it does not; one value for both if that is possible."""
        y, n = self.split(pc, c)
        a = yes(y) if y is not None else []; b = other(n) if n is not None else []
        if len(a) == 1 == len(b) and a[0][:2] == (y, "is") and b[0][:2] == (n, "is") and sort_of(a[0][2]) and sort_of(a[0][2]) == sort_of(b[0][2]):
            return [(pc, "is", self.term(sort_of(a[0][2]), f"(ite {c.text} {lit(a[0][2])} {lit(b[0][2])})"))]
        return a + b

    def same(self, a, b):
        if isinstance(a, A.Con) and isinstance(b, A.Con): return a.ctor == b.ctor and both([self.same(x, y) for x, y in zip(a.fields, b.fields)])
        if isinstance(a, list) and isinstance(b, list): return len(a) == len(b) and both([self.same(x, y) for x, y in zip(a, b)])
        if a is None and b is None: return True
        if not sort_of(a) or sort_of(a) != sort_of(b): raise NotUnderstood("==")
        return a == b if not isinstance(a, T) and not isinstance(b, T) else self.term("Bool", f"(= {lit(a)} {lit(b)})")

    def ev(self, e, env, pc):
        value = lambda v: [(pc, "is", v)]
        if isinstance(e, (A.U64, float)): raise NotUnderstood("U64 and Float")
        if isinstance(e, (bool, int)): return value(e)
        if isinstance(e, A.Str): return value(str(e))
        if isinstance(e, A.Sym):
            if e == "unit": return value(None)
            if e in env: return value(env[e])
            raise NotUnderstood("a function as a value")
        h = e[0]
        if isinstance(h, list) or h in env: raise NotUnderstood("a function as a value")
        if h == "if": return self.then(self.ev(e[1], env, pc), lambda p, c: self.fork(p, c, lambda q: self.ev(e[2], env, q), lambda q: self.ev(e[3], env, q)))
        if h in ("and", "or"):
            stop, rest = h == "or", e[1:]

            def go(i, p):
                if i == len(rest): return [(p, "is", not stop)]

                def one(q, c):
                    end = lambda x: [(x, "is", stop)]
                    return self.fork(q, c, end, lambda x: go(i + 1, x)) if stop else self.fork(q, c, lambda x: go(i + 1, x), end)
                return self.then(self.ev(rest[i], env, p), one)
            return go(0, pc)
        if h == "let": return self.then(self.ev(e[2], env, pc), lambda p, v: self.ev(e[3], {**env, str(e[1]): v}, p))
        if h == "do": return self.then(self.all(e[1:-1], env, pc), lambda p, _: self.ev(e[-1], env, p))
        if h == "fail": return self.then(self.ev(e[1], env, pc), lambda p, v: [(p, "fail", v)])
        if h == "try": return [(p, k, v) if k == "error" else (p, "is", A.Con(A.OK if k == "is" else A.ERR, [v])) for p, k, v in self.ev(e[1], env, pc)]
        if h == "nil": return value([])
        if h == "None": return value(A.Con("None", []))
        if h == "Some": return self.then(self.ev(e[1], env, pc), lambda p, v: [(p, "is", A.Con("Some", [v]))])
        if h == "match":
            def case(p, v):
                for _, pat, body in e[2:]:
                    if str(pat[0]) == v.ctor: return self.ev(body, {**env, **{str(b): x for b, x in zip(pat[1:], v.fields) if b != "_"}}, p)
                raise NotUnderstood("match")
            return self.then(self.ev(e[1], env, pc), case)
        if h == "field":
            return self.then(self.ev(e[1], env, pc), lambda p, v: [(p, "is", v.fields[[f for f, _ in A.TYPES[A.CTORS[v.ctor]][v.ctor]].index(str(e[2]))])])
        if h in self.mod.fns or h in A.CTORS:
            params = A.callee_params(self.mod, h)[0]
            es = [x for x, _ in A.resolve_args(e, params, "", h, allow_positional=True)]
            return self.then(self.all(es, env, pc), lambda p, vs: self.make(str(h), vs, p) if h in A.CTORS else self.call(str(h), vs, p))
        if h == "loop": return self.loop(e, env, pc)
        if h in ("forall", "exists"):
            def each(k, p, lo, hi):
                i = lo + k if isinstance(lo, int) else self.term("Int", f"(+ {lit(lo)} {k})")
                y, n = self.split(p, i < hi if isinstance(i, int) and isinstance(hi, int) else T("Bool", f"(< {lit(i)} {lit(hi)})"))
                out = [(n, "is", h == "forall")] if n is not None else []
                if y is None: return out
                if k > self.size + 1: self.cut = True; return out
                on, end = (lambda q: each(k + 1, q, lo, hi)), (lambda q: [(q, "is", h == "exists")])
                return out + self.then(self.ev(e[2], {**env, str(e[1][0]): i}, y), lambda q, c: self.fork(q, c, on, end) if h == "forall" else self.fork(q, c, end, on))
            return self.then(self.all(e[1][1:3], env, pc), lambda p, b: each(0, p, *b))
        if h in A.HOF or h in A.SPECIAL - {"list"}: raise NotUnderstood(str(h))
        return self.then(self.all(e[1:], env, pc), lambda p, vs: self.op(str(h), vs, p))

    def loop(self, e, env, pc):
        """The invariants are checked before every round, the measure whenever the loop goes on."""
        vs, cl = A.loop_parts(e, ""); part = lambda k: cl.get(k, (0, []))[1]; names = [str(v[0]) for v in vs]; dec = part("decreases")[0]
        if A.is_guess(dec): A.ensure_settled(self.mod); dec = A.loop_parts(e, "")[1]["decreases"][1][0]

        def round_(k, state, before, p):
            here = {**env, **state}

            def on(q):
                if k >= self.size + 1: self.cut = True; return []

                def measured(x, m):
                    good = m >= 0 if isinstance(m, int) else self.term("Bool", f"(>= {m.text} 0)")
                    if before is not None and not A.unchecked(dec): good = both([good, m < before if isinstance(m, int) and isinstance(before, int) else self.term("Bool", f"(< {lit(m)} {lit(before)})")])

                    def step(y, _):
                        outs = [(y, "is", here)]
                        for w, wx in part("with"): outs = self.then(outs, lambda z, en, w=w, wx=wx: [(a, j, {**en, str(w): v} if j == "is" else v) for a, j, v in self.ev(wx, en, z)])
                        return self.then(outs, lambda z, en: self.then(self.all(part("next"), en, z), lambda a, new: round_(k + 1, dict(zip(names, new)), m, a)))
                    return self.then(self.need(x, good, "E_DECREASES", None), step)
                return measured(q, 0) if A.unchecked(dec) else self.then(self.ev(dec, here, q), measured)
            return self.then(self.holds(part("invariant"), here, p, "E_INVARIANT"), lambda q, _: self.then(self.ev(part("until")[0], here, q), lambda x, c: self.fork(x, c, lambda y: self.ev(part("result")[0], here, y), on)))
        return self.then(self.all([v[2] for v in vs], env, pc), lambda p, init: round_(0, dict(zip(names, init)), None, p))

    def pick(self, pc, i, n):
        """The runs in which the Int i is 0, 1, ... n - 1, and the one in which it is none of these: [(conditions, number or None)]."""
        if isinstance(i, int): return [(pc, i if 0 <= i < n else None)]
        out = []
        for k in range(n):
            y, pc = self.split(pc, T("Bool", f"(= {i.text} {k})"))
            if y is not None: out.append((y, k))
            if pc is None: return out
        return [*out, (pc, None)]

    def op(self, h, a, pc):
        value = lambda v: [(pc, "is", v)]
        s = [sort_of(x) for x in a]; known = not any(isinstance(x, T) for x in a)
        if h == "list": return value(a)
        if h == "not": return value(no(a[0]))
        if h in ("=", "!="): c = self.same(*a); return value(c if h == "=" else no(c))
        if h in ("is_some", "is_none"): return value((a[0].ctor == "Some") == (h == "is_some"))
        if h == "unwrap_or": return value(a[0].fields[0] if a[0].ctor == "Some" else a[1])
        if h == "len" and isinstance(a[0], list): return value(len(a[0]))
        if h == "len" and s == ["Str"]: return value(len(a[0]) if known else T("Int", f"(str.len {lit(a[0])})"))
        if h in ("+", "cat", "concat") and all(isinstance(x, list) for x in a): return value(sum(a, []))
        if h == "push" and isinstance(a[0], list): return value([*a[0], a[1]])
        if h == "cons" and isinstance(a[1], list): return value([a[0], *a[1]])
        if h == "get" and isinstance(a[0], list):
            return [(p, "error", "E_REQUIRES") if k is None else (p, "is", a[0][k]) for p, k in self.pick(pc, a[1], len(a[0]))]
        if h == "set" and isinstance(a[0], list): return [(p, "error", "E_REQUIRES") if k is None else (p, "is", [*a[0][:k], a[2], *a[0][k + 1:]]) for p, k in self.pick(pc, a[1], len(a[0]))]
        if h == "slice" and isinstance(a[0], list):
            return [(q, "error", "E_REQUIRES") if i is None or j is None or i > j else (q, "is", a[0][i:j]) for p, i in self.pick(pc, a[1], len(a[0]) + 1) for q, j in ([(p, None)] if i is None else self.pick(p, a[2], len(a[0]) + 1))]
        if h == "last" and isinstance(a[0], list): return value(a[0][-1]) if a[0] else [(pc, "error", "E_REQUIRES")]
        if h == "pop" and isinstance(a[0], list): return value(a[0][:-1]) if a[0] else [(pc, "error", "E_REQUIRES")]
        if h in ("+", "concat") and set(s) == {"Str"}: return value("".join(a) if known else self.term("Str", f"(str.++ {' '.join(map(lit, a))})"))
        if h in ("<", "<=", ">", ">=") and s == ["Str", "Str"]:
            if h[0] == ">": a = a[::-1]
            return value((a[0] < a[1] if len(h) == 1 else a[0] <= a[1]) if known else self.term("Bool", f"({'str.<' if len(h) == 1 else 'str.<='} {lit(a[0])} {lit(a[1])})"))
        if not a or set(s) != {"Int"}: raise NotUnderstood(f"`{h}` on such values")
        if h in ("<", "<=", ">", ">="):
            return value({"<": a[0] < a[1], "<=": a[0] <= a[1], ">": a[0] > a[1], ">=": a[0] >= a[1]}[h] if known else self.term("Bool", f"({h} {lit(a[0])} {lit(a[1])})"))
        if h in ("+", "-", "*") and len(a) >= 2:
            outs = value(a[0])
            for y in a[1:]:
                outs = self.then(outs, lambda p, x, y=y: self.whole(p, {"+": lambda: x + y, "-": lambda: x - y, "*": lambda: x * y}[h]() if isinstance(x, int) and isinstance(y, int) else self.term("Int", f"({h} {lit(x)} {lit(y)})")))
            return outs
        if h in ("neg", "abs") and len(a) == 1:
            if known: return self.whole(pc, -a[0] if h == "neg" else abs(a[0]))
            return self.whole(pc, self.term("Int", f"(- {lit(a[0])})" if h == "neg" else f"(ite (< {lit(a[0])} 0) (- {lit(a[0])}) {lit(a[0])})"))
        if h in ("min", "max"):
            if known: return value(min(a) if h == "min" else max(a))
            if len(a) == 2: return value(self.term("Int", f"(ite ({'<=' if h == 'min' else '>='} {lit(a[0])} {lit(a[1])}) {lit(a[0])} {lit(a[1])})"))
        if h in ("fdiv", "quot", "rem", "div", "mod") and len(a) == 2: return self.then(self.need(pc, no(self.same(a[1], 0)), "E_REQUIRES", None), lambda p, _: self.divide(h, *a, p))
        raise NotUnderstood(f"`{h}`")

    def divide(self, h, a, b, pc):
        """`/` and `%` cut toward zero, `div` and `mod` down. SMT-LIB's own `div` and `mod` are only used for a positive divisor, where they round down."""
        if isinstance(a, int) and isinstance(b, int):
            q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
            v = {"fdiv": q, "quot": q, "rem": a - b * q, "div": a // b, "mod": a % b}[h]
            return [(pc, "error", "E_OVERFLOW")] if a == LO and b == -1 else [(pc, "is", v)]
        x, y = lit(a), lit(b); neg = lambda t: f"(- {t})"
        ax, ay = f"(ite (< {x} 0) {neg(x)} {x})", f"(ite (< {y} 0) {neg(y)} {y})" if isinstance(b, T) else str(abs(b))
        ax, ay = self.term("Int", ax).text, self.term("Int", ay).text
        if h in ("fdiv", "quot"): v = f"(ite (= (< {x} 0) (< {y} 0)) (div {ax} {ay}) (- (div {ax} {ay})))"
        elif h == "rem": v = f"(ite (< {x} 0) (- (mod {ax} {ay})) (mod {ax} {ay}))"
        elif h == "div": v = f"(ite (> {y} 0) (div {x} {ay}) (div {neg(x)} {ay}))"
        else: v = f"(ite (> {y} 0) (mod {x} {ay}) (- (mod {neg(x)} {ay})))"
        extreme = both([self.same(a, LO), self.same(b, -1)])
        return self.need(pc, no(extreme), "E_OVERFLOW", self.term("Int", v))

    def holds(self, rules, env, pc, error):
        """Conditions that are checked one after the other: "is" where all hold, `error` where one does not."""
        outs = [(pc, "is", None)]
        for r in rules: outs = self.then(outs, lambda p, _, r=r: self.then(self.ev(r, env, p), lambda q, c: self.need(q, c, error, None)))
        return outs

    def make(self, c, vs, pc):
        rules = A.INVS.get(c, ()); v = A.Con(c, vs)
        return self.then(self.holds(rules, {f: x for (f, _), x in zip(A.TYPES[A.CTORS[c]][c], vs)}, pc, "E_TYPE_INVARIANT"), lambda p, _: [(p, "is", v)]) if rules else [(pc, "is", v)]

    def call(self, name, vs, pc):
        fn = self.mod.fns[name]
        if self.active.count(name) > self.size: self.cut = True; return []
        if fn.effects - {"fail"}: raise NotUnderstood("the outside world")
        env = {p: v for (p, _), v in zip(fn.params, vs)}
        self.active.append(name)
        try:
            def due(i, p):  # does one of the conditions of `fails if` hold?
                if i == len(fn.fails): return [(p, "is", False)]
                def one(q, c):
                    y, n = self.split(q, c)
                    return ([(y, "is", True)] if y is not None else []) + (due(i + 1, n) if n is not None else [])
                return self.then(self.ev(fn.fails[i], env, p), one)

            def body(p, must_fail):
                out = []
                for q, k, v in self.ev(fn.body, env, p):
                    if k == "fail": out.append((q, "error", "E_FAILS") if fn.fails and not must_fail else (q, k, v))
                    elif k == "is" and must_fail: out.append((q, "error", "E_FAILS"))
                    elif k == "is": out += self.then(self.holds(fn.ensures, {**env, "result": v}, q, "E_ENSURES"), lambda x, _, v=v: [(x, "is", v)])
                    else: out.append((q, k, v))
                return out
            return self.then(self.then(self.holds(fn.requires, env, pc, "E_REQUIRES"), lambda p, _: due(0, p)), body)
        finally: self.active.pop()

    def inputs(self, t, inside=()):
        """All shapes of an unknown value of type t: (value, conditions)."""
        if t in ("Int", "Bool", "Str"):
            n = f"x{len(self.names)}"; self.names.append((n, t)); v = T(t, n)
            # no string has 2^62 characters or more, on any machine
            return [(v, (f"(<= {lit(LO)} {n} {lit(HI)})",) if t == "Int" else (f"(< (str.len {n}) {2**62})",) if t == "Str" else ())]
        if t == "Unit": return [(None, ())]
        if isinstance(t, tuple) and t[0] == "List":
            self.cut = True; out = []
            for n in range(self.size + 1):
                for parts in itertools.product(*[self.inputs(t[1], inside) for _ in range(n)]):
                    out.append(([v for v, _ in parts], tuple(x for _, p in parts for x in p)))
                    if len(out) > 200: raise TooMany("too many shapes of the inputs")
            return out
        if inside.count(t) >= self.size: self.cut = True; return []
        if A.ctors_of(t) is None: raise NotUnderstood(f"an input of type {A.tstr(t)}")
        sub = dict(zip(A.TARITY.get(t[1], []), t[2])) if t[0] == "Adt" else {}; out = []
        for c, fs in A.ctors_of(t).items():
            for parts in itertools.product(*[self.inputs(A.subst(sub, ft), (*inside, t)) for _, ft in fs]):
                vs, pc = [v for v, _ in parts], tuple(x for _, p in parts for x in p)
                out += [(v, q) for q, k, v in (self.make(c, vs, pc) if c in A.INVS else [(pc, "is", A.Con(c, vs))]) if k == "is"]  # a value that breaks its rules does not exist
                if len(out) > 200: raise TooMany("too many shapes of the inputs")
        return out


def ask(question, seconds, pipe):
    try:
        tm = cvc5.TermManager(); sol = cvc5.Solver(tm)
        for k, v in (("strings-exp", "true"), ("produce-models", "true"), ("tlimit-per", str(int(seconds * 1000)))): sol.setOption(k, v)
        p = cvc5.InputParser(sol); p.setStringInput(cvc5.InputLanguage.SMT_LIB_2_6, question, "question"); out = []
        while not (c := p.nextCommand()).isNull():
            out.append(c.invoke(sol, p.getSymbolManager()).strip())
            if out[-1].startswith(("unsat", "unknown")): break
        pipe.send("\n".join(x for x in out if x))
    except BaseException as e: pipe.send(f"error: {type(e).__name__}: {str(e)[:300]}")


def solve(question, seconds):
    here, there = multiprocessing.Pipe(False)
    p = multiprocessing.Process(target=ask, args=(question, seconds, there)); p.start(); there.close()
    try: r = here.recv() if here.poll(seconds * 2 + 5) else "unknown"
    except EOFError: r = "error: cvc5 crashed"
    p.kill(); p.join(); here.close(); return r


def read(answer):
    """{name: value} from what `get-value` prints."""
    out = {}
    for n, v in re.findall(r'\((x\d+) ("(?:[^"]|"")*"|\(- \d+\)|[^()\s]+)\)', answer):
        out[n] = v == "true" if v in ("true", "false") else A.Str(re.sub(r"\\u\{([0-9a-fA-F]+)\}", lambda m: chr(int(m[1], 16)), v[1:-1].replace('""', '"'))) if v[0] == '"' else int(v.strip("()").replace("- ", "-"))
    return out


def prove(mod, name, seconds=3):
    """("proved", None), ("bounded", None), ("refuted", arguments), ("unknown", why) or ("not understood", why)."""
    for size in (3, 2, 1):
        try: return prove_(mod, name, seconds, size)
        except TooMany as e: why = str(e)
        except NotUnderstood as e: return "not understood", str(e)
        except RecursionError: return "not understood", "nested too deep"
    return "not understood", why


def prove_(mod, name, seconds, size):
    fn = mod.fns[name]
    if fn.type_params: return "not understood", "a generic function"
    if fn.effects - {"fail"}: return "not understood", "the outside world"
    r = Run(mod, size); bad = []; shapes = [r.inputs(t) for _, t in fn.params]
    if len(list(itertools.islice(itertools.product(*shapes), 201))) > 200: raise TooMany("too many shapes of the inputs")
    for parts in itertools.product(*shapes):
        vs, pc = [v for v, _ in parts], tuple(x for _, p in parts for x in p); env = {p: v for (p, _), v in zip(fn.params, vs)}
        # an input is allowed if every `requires` holds
        for p, k, w in r.holds(fn.requires, env, pc, "not allowed"):
            if k == "is": bad += [(vs, q, x) for q, j, x in r.call(name, vs, p) if j == "error"]
            elif k == "error" and w != "not allowed": bad.append((vs, p, w))
        if len(bad) > RUNS: raise TooMany("too many runs")
    fine = "bounded" if r.cut else "proved"
    if not bad: return fine, None
    names = " ".join(n for n, _ in r.names)
    head = "(set-logic ALL)\n" + "".join(f"(declare-const {n} {'String' if t == 'Str' else t})\n" for n, t in r.names) + "\n".join(r.defs) + "\n"
    runs = "".join(f"(declare-const run{i} Bool)\n(assert (= run{i} (and true {' '.join(pc)})))\n" for i, (_, pc, _) in enumerate(bad))
    q = head + runs + f"(assert (or false {' '.join(f'run{i}' for i in range(len(bad)))}))\n(check-sat)\n" + (f"(get-value ({names} {' '.join(f'run{i}' for i in range(len(bad)))}))\n")
    a = solve(q, seconds)
    if a.startswith("unsat"): return fine, None
    if not a.startswith("sat"): return "unknown", a[:200]
    vals = read(a); on = re.findall(r"\(run(\d+) true\)", a)

    def fill(v): return vals[v.text] if isinstance(v, T) else A.Con(v.ctor, [fill(x) for x in v.fields]) if isinstance(v, A.Con) else [fill(x) for x in v] if isinstance(v, list) else v
    try: return "refuted", ([fill(v) for v in bad[int(on[0])][0]], bad[int(on[0])][2])
    except (KeyError, IndexError): return "unknown", f"an answer that could not be read: {a[:200]}"


def runs(mod, fn, args):
    """What the interpreter says about these arguments: "fine", "not allowed", "slow" or the error."""
    old = signal.signal(signal.SIGALRM, A._alarm)
    try:
        A.arm(2.0); it = A.Interp(mod)
        if not all(A.valid(mod, v) for v in args): return "not allowed"
        try:
            if not all(it.ev(r, {p: v for (p, _), v in zip(fn.params, args)}, "") for r in fn.requires): return "not allowed"
        except A.AxError as e: return e.d["code"]
        try: it.call(fn.name, args); return "fine"
        except A.AxFail: return "fine"
        except A.AxError as e: return e.d["code"]
    except A._Slow: return "slow"
    finally: A.disarm(); signal.signal(signal.SIGALRM, old)


def job(a):
    name, seconds, seed, sabotage = a
    try: mod, src = (A.load_file(name), None) if seed is None else module(seed)
    except A.AxError: return []
    if sabotage: spoil(sabotage)
    r = A.prove(mod, list(mod.fns)); out = []
    for f in r.get("functions", []):
        first = f["status"]
        if first == "skipped" or first in ("proved", "refuted") and not f.get("smt"): continue  # an exhaustive proof is only about the domain
        second, why = prove(mod, f["fn"], seconds); row = {"where": f"{name}:{f['fn']}", "first": first, "second": second}
        if second in ("not understood", "unknown"): row["why"] = why
        if second == "refuted":
            row["input"], row["says"] = [A.vshow(x) for x in why[0]], why[1]; row["run"] = runs(mod, mod.fns[f["fn"]], why[0])
        out.append({**row, "verdict": verdict(first, second, row.get("run"))})
    return out


FINE = ("agree", "agree up to a size", "no comparison")


def verdict(first, second, run):
    if second == "refuted" and run in ("fine", "not allowed"): return "THE SECOND PROVER IS WRONG"
    if first == "proved" and second == "refuted": return "FALSE PROOF" if run != "slow" else "FALSE PROOF, not run to its end"
    if first == "refuted" and second == "proved": return "THE SECOND PROVER IS WRONG"  # the first one has run its counterexample
    if first == "proved" and second == "bounded": return "agree up to a size"
    return "agree" if first == second and first in ("proved", "refuted") else "no comparison"


def module(seed):
    """The random programs of prove_data_fuzz; one of the strings is written like an escape of SMT-LIB."""
    import prove_data_fuzz as F
    src = F.program(seed)[0].replace('"(d"', '"\\\\u{61}"'); return A.load(src, surface=True), src


def spoil(name):
    """Break the first prover on purpose, to see that the comparison notices."""
    import axon_smt as S, prove_data_fuzz as F
    if getattr(S, "broken", None): return
    S.broken = True
    if name == "backslash": S.str_val = lambda s: S.z3.StringVal(s)  # the bug of v0.112
    else: F.SABOTAGE[name]()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*"); ap.add_argument("--random", type=int, default=0, help="also N random programs of prove_data_fuzz"); ap.add_argument("--no-examples", action="store_true")
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--seconds", type=float, default=3); ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1)); ap.add_argument("--sabotage", default=""); ap.add_argument("--rows", action="store_true", help="every function in the report")
    a = ap.parse_args(); t0 = time.time()
    if cvc5 is None:
        print(json.dumps({"ok": True, "compared": 0, "summary": "SKIPPED: nothing was compared: cvc5 is not installed"})); return 0
    files = a.files or ([] if a.no_examples else sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs")))
    todo = [(f, a.seconds, None, a.sabotage) for f in files] + [(f"random {s}", a.seconds, s, a.sabotage) for s in range(a.seed, a.seed + a.random)]
    with ProcessPoolExecutor(a.jobs) as ex: rows = [x for r in ex.map(job, todo, chunksize=1 if files else 8) for x in r]
    v = collections.Counter(x["verdict"] for x in rows); wrong = [x for x in rows if x["verdict"] not in FINE]
    table = collections.Counter((x["first"], x["second"]) for x in rows); agreed = [x for x in rows if x["verdict"].startswith("agree")]
    noticed = True
    if not a.sabotage and not a.files:
        with ProcessPoolExecutor(1) as ex: noticed = any(x["verdict"] == "FALSE PROOF" for x in ex.submit(job, ("examples/prove_soundness.axs", a.seconds, None, "backslash")).result())
    ok = not wrong and bool(agreed) and noticed
    print(json.dumps({"ok": ok, "notices_a_wrong_translation": noticed, "functions": len(rows), "agree": {**{k: sum(x["verdict"] == "agree" and x["first"] == k for x in agreed) for k in ("proved", "refuted")}, "proved, up to a size": v["agree up to a size"]}, "wrong": wrong[:12],
        "first_and_second": {f"{x} / {y}": n for (x, y), n in sorted(table.items())}, "why_not": dict(collections.Counter(x["why"][:60] for x in rows if "why" in x).most_common(14)), "seconds": round(time.time() - t0),
        **({"rows": rows} if a.rows else {}),
        "summary": (f"FAIL: {len(wrong)} contradictions ({', '.join(f'{n} {k}' for k, n in v.items() if k not in FINE)})" if wrong else "FAIL: the bug that was put back was not noticed" if not noticed else "OK: no contradiction" if agreed else "FAIL: nothing was compared") + f"; {len(agreed)} of {len(rows)} functions compared"}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
