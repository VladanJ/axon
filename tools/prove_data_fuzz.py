#!/usr/bin/env python3
"""Is "proved" true for tuples, records, sum types, Option and lists of them? (v0.108)

Random functions over these types, with contracts that are right, almost right or random. Each is given to the SMT prover, and then run on many small inputs,
among them all that the numbers and lengths in the program make likely to matter. A violation is

  - "proved", and an input that meets `requires` breaks the contract or fails;
  - "refuted" with an input that is no value of its type or that breaks nothing.

tools/prove_fuzz.py does this for Int, Float, U64, Str and List<Int>.

usage: python3 tools/prove_data_fuzz.py [--seed S] [--count N] [--jobs N] [--timeout SECONDS PER SOLVER CALL] [--show]        exit 0 iff there is no violation;
AXON_ROOT=DIR tests another checkout; --sabotage NAME breaks the prover on purpose, to see that this tool notices (see SABOTAGE)."""
import argparse, collections, json, os, random, re, sys, time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402
import axon_smt as S  # noqa: E402

TYPES = """type P { x: Int, y: Int }
type Q { p: P, ok: Bool, tag: Str }
type Sh = Dot | Bar(n: Int) | Box(a: Int, b: Int)
type W<T> = Nil | One(v: T) | Two(l: T, r: Option<T>)
"""
RULES = [("y: Int }\ntype Q", "y: Int } invariant x <= y\ntype Q"), ("Bar(n: Int)", "Bar(n: Int) invariant n >= 0"), ("Box(a: Int, b: Int)", "Box(a: Int, b: Int) invariant a != b"),
         ("tag: Str }", "tag: Str } invariant p.x > 0 || ok")]  # v0.109: every second program has invariants
CTORS = {"P": [("P", ["Int", "Int"])], "Q": [("Q", ["P", "Bool", "Str"])], "Sh": [("Dot", []), ("Bar", ["Int"]), ("Box", ["Int", "Int"])],
         "W<Int>": [("Nil", []), ("One", ["Int"]), ("Two", ["Int", "Option<Int>"])], "W<P>": [("Nil", []), ("One", ["P"]), ("Two", ["P", "Option<P>"])],
         "Option<Int>": [("Some", ["Int"]), ("None", [])], "Option<P>": [("Some", ["P"]), ("None", [])], "Option<(Int, Int)>": [("Some", ["(Int, Int)"]), ("None", [])],
         "Option<Bool>": [("Some", ["Bool"]), ("None", [])], "Option<List<Int>>": [("Some", ["List<Int>"]), ("None", [])]}
TUPLES = {"(Int, Int)": ["Int", "Int"], "(Bool, Int)": ["Bool", "Int"], "(P, Option<Int>)": ["P", "Option<Int>"], "((Int, Int), Str)": ["(Int, Int)", "Str"], "(List<Int>, Int)": ["List<Int>", "Int"]}
FIELDS = {"P": [("x", "Int"), ("y", "Int")], "Q": [("p", "P"), ("ok", "Bool"), ("tag", "Str")], **{t: [(str(i), x) for i, x in enumerate(ts)] for t, ts in TUPLES.items()}}
LISTS = {"List<Int>": "Int", "List<P>": "P", "List<Option<Int>>": "Option<Int>", "List<(Int, Int)>": "(Int, Int)"}
DATA = list(CTORS) + list(TUPLES) + list(LISTS)


class Gen:
    def __init__(self, r): self.r, self.n, self.helper, self.rules = r, 0, None, False

    def new(self): self.n += 1; return f"v{self.n}"

    def reads(self, t, env):
        """Paths of fields to a value of type t."""
        out, todo = [], [(x, xt, 0) for x, xt in env]
        while todo:
            e, et, d = todo.pop()
            if et == t: out.append(e)
            if d < 2: todo += [(f"{e}.{f}", ft, d + 1) for f, ft in FIELDS.get(et, [])]
        return out

    def ex(self, t, env, d=0):
        r = self.r; known = self.reads(t, env)
        if self.helper and self.helper[2] == t and d < 4 and r.random() < 0.4:
            c = self.call(env)
            if c: return f"if {c[1]} {{ {c[0]} }} else {{ {self.ex(t, env, d + 1)} }}" if c[1] and r.random() < 0.7 else c[0]
        if known and r.random() < (0.45 if d < 2 else 0.85): return r.choice(known)
        if d < 3 and r.random() < 0.3: return self.branch(t, env, d)
        if t == "Int":
            k = r.random(); lists = [x for l in LISTS for x in self.reads(l, env)]
            if d >= 3 or k < 0.3: return str(r.choice([0, 1, 2, 3, 5]))
            if k < 0.45 and lists: return f"{r.choice(lists)}.len()"
            if k < 0.52 and self.reads("List<Int>", env): return f"{r.choice(self.reads('List<Int>', env))}[{r.choice(['0', self.ex('Int', env, d + 1)])}]"
            return f"({self.ex('Int', env, d + 1)} {r.choice(['+', '-', '+', '-', '*', '/', '%'])} {self.ex('Int', env, d + 1)})"
        if t == "Bool":
            k = r.random()
            if d >= 3: return r.choice(["true", "false"])
            if k < 0.45: return f"({self.ex('Int', env, d + 1)} {r.choice(['<', '<=', '==', '!=', '>', '>='])} {self.ex('Int', env, d + 1)})"
            if k < 0.75: u = r.choice([x for _, x in env] + ["Option<Int>", "(Int, Int)"]); return f"({self.ex(u, env, d + 1)} {r.choice(['==', '!='])} {self.ex(u, env, d + 1)})"
            if k < 0.85: return f"!({self.ex('Bool', env, d + 1)})"
            return f"({self.ex('Bool', env, d + 1)} {r.choice(['&&', '||'])} {self.ex('Bool', env, d + 1)})"
        if t == "Str": return r.choice(['""', '"a"', '"b c"', '"(d"'])
        if self.rules and t in ("P", "Sh") and d < 4 and r.random() < 0.75:  # mostly values that keep the rules, some for reasons that the solver has to see
            a, b = self.ex("Int", env, d + 1), self.ex("Int", env, d + 1); k = r.random()
            if t == "P": return f"P({a}, {a})" if k < 0.2 else f"if {a} <= {b} {{ P({a}, {b}) }} else {{ P({b}, {a}) }}" if k < 0.8 else f"P({a}, {a} + {r.randint(0, 3)})"
            return "Dot" if k < 0.2 else f"if {a} >= 0 {{ Bar({a}) }} else {{ Dot }}" if k < 0.5 else f"Bar({r.randint(0, 5)})" if k < 0.7 else f"if {a} == {b} {{ Dot }} else {{ Box({a}, {b}) }}"
        if t in CTORS:
            c, fs = r.choice(CTORS[t]) if d < 4 else min(CTORS[t], key=lambda x: len(x[1])); return c + (f"({', '.join(self.ex(f, env, d + 1) for f in fs)})" if fs else "")
        if t in TUPLES: return f"({', '.join(self.ex(x, env, d + 1) for x in TUPLES[t])})"
        el = LISTS[t]; k = r.random()
        if d >= 3: return r.choice(known) if known else f"[{self.ex(el, env, d + 1)}]"
        if known and k < 0.3: return f"{r.choice(known)}.push({self.ex(el, env, d + 1)})"
        if known and k < 0.45: return f"{r.choice(known)}[{r.choice(['0', '1', self.ex('Int', env, d + 1)])}..]"
        if k < 0.6: return f"({self.ex(t, env, d + 1)} + {self.ex(t, env, d + 1)})"
        return f"[{', '.join(self.ex(el, env, d + 1) for _ in range(r.randint(1, 2)))}]"

    def call(self, env):
        """A call of the helper with values that are there, and its `requires` for them."""
        hn, hp, _, lim = self.helper; args = {}
        for p, u in hp:
            ks = self.reads(u, env)
            if not ks: return None
            args[p] = self.r.choice(ks)
        return f"{hn}({', '.join(args.values())})", " && ".join(re.sub(r"(?<![\w.])[abxy]\b", lambda m: args[m.group()], f"({x})") for x in lim)

    def branch(self, t, env, d):
        r = self.r; data = [(e, u) for u in CTORS if len(CTORS[u]) > 1 for e in self.reads(u, env)]
        if data and r.random() < 0.75:
            e, u = r.choice(data); arms = []
            for c, fs in CTORS[u]:
                vs = [(self.new(), f) for f in fs]
                arms.append(c + (f"({', '.join(v for v, _ in vs)})" if vs else "") + " => " + self.ex(t, env + vs, d + 1))
            return f"match {e} {{ {', '.join(arms)} }}"
        if r.random() < 0.2: v = self.new(); u = r.choice(["Int", *DATA]); return f"if {self.ex('Bool', env, 2)} {{ let {v} = {self.typed(u, env, d + 1)}\n {self.ex(t, env + [(v, u)], d + 1)} }} else {{ {self.ex(t, env, d + 1)} }}"
        return f"if {self.ex('Bool', env, d + 1)} {{ {self.ex(t, env, d + 1)} }} else {{ {self.ex(t, env, d + 1)} }}"

    def typed(self, t, env, d):
        """A value whose type does not depend on its place."""
        ks = self.reads(t, env); return self.r.choice(ks) if ks else self.ex(t, env, max(d, 2)) if t not in CTORS else f"({self.ex(t, env, max(d, 2))})"

    def loop(self, t, env):
        """A loop that changes a value of type t."""
        r = self.r; i, v = self.new(), self.new(); more = env + [(i, "Int"), (v, t)]
        inv = " && ".join([f"{i} >= 0", f"{i} <= 3"] + ([self.ex("Bool", more, 2)] if r.random() < 0.4 else []))
        return f"var {i} = 0\n var {v}: {t} = {self.ex(t, env, 1)}\n while {i} < 3 invariant {inv} {{ {v} = {self.ex(t, more, 1)}\n {i} += 1 }}\n {self.ex(t, more, 2) if r.random() < 0.3 else v}"

    def contract(self, t, env, body):
        """Its variables may have the names of variables of the body, of parameters of the helper and of fields."""
        n, self.n = self.n, self.r.choice([0, self.n]); e = self.contract_(t, env, body); self.n = max(n, self.n); return e

    def contract_(self, t, env, body):
        r = self.r; k = r.random()
        if k < 0.35 and "\n" not in body: return f"result == {body}" if not body.startswith(("match", "if")) else f"result == ({body})"
        if k < 0.5: return f"result == {self.ex(t, env, 1)}"
        return self.ex("Bool", env + [("result", t)] * 2, 0)

    def fn(self, name, helper=None):
        r = self.r; ps = [(c, r.choice(["Int", "Int", *DATA])) for c in r.sample("abxy", r.randint(1, 3))]; t = r.choice(["Int", "Bool", *DATA, *DATA]); env = list(ps)
        lim = [f"{e} >= -9 && {e} <= 9" for e in self.reads("Int", ps) if r.random() < 0.8] + [f"{e}.len() > {r.randint(0, 1)}" for l in LISTS for e in self.reads(l, ps) if r.random() < 0.6]
        for e, u in [(e, u) for u in CTORS if len(CTORS[u]) > 1 and u not in ("Option<Bool>", "Option<List<Int>>") for e in self.reads(u, ps)]:
            arms = [(c, [self.new() for _ in fs], fs) for c, fs in CTORS[u]]
            if r.random() < 0.8: lim.append(f"match {e} {{ " + ", ".join(c + (f"({', '.join(vs)})" if vs else "") + " => " + (" && ".join(f"{q} >= -9 && {q} <= 9" for q in self.reads("Int", list(zip(vs, fs)))) or r.choice(["true", "true", "false"])) for c, vs, fs in arms) + " }")
        pre = ""
        if helper and r.random() < 0.3:
            hn, hp, ht, _ = helper; v = self.new(); pre = f"let {v} = {hn}({', '.join(self.ex(x, ps, 2) for _, x in hp)})\n "; env.append((v, ht))
        body = self.loop(t, env) if r.random() < 0.15 and name == "f" else self.ex(t, env, 0 if name == "f" else 1)
        if not pre and name == "f" and r.random() < 0.2:  # structural recursion
            n = next((p for p, u in ps if u == "Int"), None); l = next((p for p, u in ps if u in LISTS), None)
            if n or l:
                rec = f"{name}({', '.join(f'{p} - 1' if p == n else f'{p}[1..]' if p == l and not n else p for p, _ in ps)})"; v = self.new()
                if n: lim.append(f"{n} >= 0 && {n} <= 9")
                else: lim = [x for x in lim if not x.startswith(f"{l}.len")]
                body = f"if {f'{n} == 0' if n else f'{l}.len() == 0'} {{ {self.ex(t, env, 1)} }} else {{ let {v} = {rec}\n {self.ex(t, env + [(v, t)], 2)} }}"
        ens = [f"result == ({body})"][:r.random() < 0.8] + [x for x in lim if r.random() < 0.5] if name == "g" else [self.contract(t, env if not pre else ps, body if not pre else "\n") for _ in range(r.randint(1, 2))]
        head = f"fn {name}({', '.join(f'{p}: {u}' for p, u in ps)}) -> {t}\n" + "".join(f"  requires {x}\n" for x in lim) + "".join(f"  ensures {x}\n" for x in ens)
        return head + "{ " + pre + body + " }\n", ps, t, lim


def chain(r):
    """v0.115: one value after the other, near the ends of Int, through helpers that promise something (`g`) and helpers that do not (`h`). What a later call
    promises must not prove that an earlier value fits: no program of `Gen` was wrong because of that in 45 versions."""
    k = lambda: r.choice([1, 1, 2, 3, 10]); step = lambda x: f"{x} {r.choice('+-')} {k()}" if r.random() < 0.8 else f"{x} * {r.choice([2, 3, -1])}" if r.random() < 0.7 else f"{x} / {r.choice([-1, 2])}"
    lim = r.choice(["", "", "  requires x >= 0\n"])
    src = f"fn g(x: Int) -> Int\n{lim}  ensures {r.choice(['result == x', 'result == x', 'result >= x', 'result <= x'])}\n{{ x }}\n"
    src += f"fn h(x: Int) -> Int {{ {r.choice([f'let y = {step(chr(120))}{chr(10)} g(y)', 'g(x)', step('x'), f'if x > {k()} {{ g(x) }} else {{ {step(chr(120))} }}'])} }}\n"
    ps = [(c, "Int") for c in "ab"[:r.randint(1, 2)]]; vs, body = [c for c, _ in ps], ""
    call = lambda: f"{r.choice('gggh')}({r.choice(vs[-2:])})"
    for i in range(r.randint(1, 4)):
        x = r.choice(vs[-2:]); e = r.choice([step(x), step(x), call(), call(), f"if {x} > {k()} {{ {call()} }} else {{ {step(x)} }}", f"{call()} - {x}"])
        body += f"let v{i} = {e}\n "; vs.append(f"v{i}")
    req = "".join(f"  requires {q}\n" for c, _ in ps for q in [r.choice(["", "", f"{c} >= 0", f"{c} >= -100 && {c} <= 100", f"{c} <= 9000000000000000000"])] if q)
    last = r.choice([vs[-1], call(), step(vs[-1])])
    return f"{src}fn f({', '.join(f'{c}: Int' for c, _ in ps)}) -> Int\n{req}  ensures {r.choice(['true', 'true', 'g(result) == result' if not lim else 'result == result', f'result != {k()} || true'])}\n{{ {body}{last} }}\n", ps


def program(seed):
    if seed % 5 == 4: return chain(random.Random(seed))
    g = Gen(random.Random(seed)); src, helper = TYPES, None; g.rules = seed % 2 == 1
    if g.rules:
        for a, b in RULES: assert a in src; src = src.replace(a, b)
    if g.r.random() < 0.4: h, ps, t, lim = g.fn("g"); src += h; helper = ("g", ps, t, lim)
    g.helper = helper; f, ps, _, _ = g.fn("f", helper); return src + f, ps


def small(t, r, d=0, edge=0.15):
    """A small value of a type of this file."""
    if t == "Int": return r.choice([0, 1, -1, 2, 3, r.randint(-9, 9), r.randint(-9, 9), 2**63 - 1, -2**63][:9 if r.random() < edge else 7])
    if t == "Bool": return r.random() < 0.5
    if t == "Str": return A.Str(r.choice(["", "a", "b c", "(d"]))
    if t in LISTS: return [small(LISTS[t], r, d + 1) for _ in range(r.choice([0, 1, 1, 2, 3]))]
    if t in TUPLES: return A.Con(f"Tuple__{len(TUPLES[t])}", [small(x, r, d + 1) for x in TUPLES[t]])
    c, fs = r.choice(CTORS[t]); return A.Con(c, [small(x, r, d + 1) for x in fs])


def unguarded(self, h, e, f=S.SMT.call_val):
    n = len(self.call_assume); v = f(self, h, e)
    self.call_assume[n:] = [x.arg(1) for x in self.call_assume[n:]]
    return v


def strict(self, v, when, out, f=S.SMT.rules_of):
    f(self, v, when, out); d = S.data_of(v)
    if d is not None and d.t[1:2] == ("P",): x, y = d.fields("P", v); out.append(x < y)


SABOTAGE = {  # name -> what to break
    "assume_unguarded": lambda: setattr(S.SMT, "call_val", unguarded),  # the bug of v0.75: what a helper promises was taken for true where it is not called
    "no_guard_obligations": lambda: setattr(S.SMT, "obligation", lambda self, cond, what, o=S.SMT.obligation: o(self, S.z3.BoolVal(True), what)),
    "names": lambda: setattr(S, "subst", lambda e, new, used=None: A._subst_many(e, new)),  # variables, fields and cases with one name were mixed up
    "tests": lambda: setattr(S.Data, "is_", lambda self, c, v, f=S.Data.is_: S.z3.BoolVal(True) if c == self.ctors[0][0] else f(self, c, v)),
    "fields": lambda: setattr(S.Data, "fields", lambda self, c, v, f=S.Data.fields: (lambda xs: xs[::-1] if len({x.sort() for x in xs}) == 1 else xs)(f(self, c, v))),
    "bounds": lambda: setattr(S, "bounds", lambda v, lengths=True, b=S.bounds: [*b(v, lengths), *([v >= 0] if S.z3.is_int(v) else [])]),
    "rules_not_shown": lambda: setattr(S.SMT, "construct", S.SMT.construct_),  # v0.109: a value that breaks its invariant
    "rules_too_strong": lambda: setattr(S.SMT, "rules_of", strict),  # `x < y` taken for granted where the invariant is `x <= y`
    "too_early": lambda: setattr(S.SMT, "promise", lambda self, when, facts: self.call_assume.append(S.z3.Implies(S.z3.And(*when), S.z3.And(*facts)))),  # v0.70 to v0.114
    "callee": lambda: setattr(S.SMT, "bool", lambda self, e, b=S.SMT.bool: S.z3.BoolVal(True) if e == A.Sym("result") else b(self, e)),
}


def limits():
    """No worker may fill the memory: a solver call that needs more than that ends as unknown."""
    S.z3.set_param("memory_max_size", 1500)


def job(a):
    seed, timeout, sabotage, samples = a
    if sabotage and not getattr(S, "broken", None): SABOTAGE[sabotage](); S.broken = True
    src, ps = program(seed); res = {"seed": seed, "src": src}
    try:
        m = A.load(src, surface=True)
        c = A.Checker(m); c.check()
        if c.errors: return {**res, "status": "invalid", "why": c.errors[0]["code"] + " " + c.errors[0]["message"][:90]}
    except A.AxError as e: return {**res, "status": "invalid", "why": e.d["code"] + " " + e.d["message"][:90]}
    proved = set()
    try:
        if "g" in m.fns and S.z3_prove(m.fns["g"], m, timeout=timeout)[0] == "proved": proved.add("g")
        fn = m.fns["f"]; st, cex = S.z3_prove(fn, m, timeout=timeout, proved=proved)
    except Exception as e: return {**res, "status": "crash", "why": f"{type(e).__name__}: {e}"}
    res["status"] = st
    if st == "unknown": return {**res, "why": str(cex)[:70]}
    r = random.Random(seed)
    if st == "refuted":
        ok, _ = S._replay_fails(fn, m, cex)
        return res if ok else {**res, "status": "violation", "why": f"refuted by an input that breaks nothing: {cex}"}
    for name in ["f", *proved]:
        fn = m.fns[name]; types = ps if name == "f" else [(n, A.tstr(t)) for n, t in fn.params]; held = 0
        if name != "f": continue
        for _ in range(samples):
            args = [small(t, r, edge=0.6 if a[0] % 5 == 4 else 0.15) for _, t in types]
            if not all(A.valid(m, x) for x in args): continue
            it = A.Interp(m); env = dict(zip([n for n, _ in fn.params], args))
            try:
                if not all(it.ev(q, env, "") for q in fn.requires): continue
            except A.AxError: continue
            held += 1
            try: it.call("f", args)
            except A.AxError as e: return {**res, "status": "violation", "why": f"proved, but {[A.vshow(x) for x in args]} gives {e.d['code']}: {e.d['message'][:80]}"}
        res["held"] = held
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--count", type=int, default=600); ap.add_argument("--timeout", type=float, default=1)
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1)); ap.add_argument("--samples", type=int, default=400); ap.add_argument("--sabotage", choices=list(SABOTAGE)); ap.add_argument("--show", action="store_true")
    a = ap.parse_args(); t0 = time.time()
    if S.z3 is None: print(json.dumps({"ok": True, "summary": "skipped: z3 is not installed"})); return 0
    with ProcessPoolExecutor(a.jobs, initializer=limits) as ex: rs = list(ex.map(job, [(a.seed + i, a.timeout, a.sabotage, a.samples) for i in range(a.count)], chunksize=4))
    n = collections.Counter(r["status"] for r in rs); why = collections.Counter(r["status"] + ": " + r["why"] for r in rs if r["status"] in ("invalid", "unknown", "crash"))
    bad = [r for r in rs if r["status"] in ("violation", "crash")]; tried = sum(1 for r in rs if r["status"] == "proved" and r.get("held", 0) >= 5)
    print(json.dumps({"ok": not bad, "summary": f"{'FAIL' if bad else 'OK'}: {len(bad)} violations in {a.count - n['invalid']} functions over tuples, records, sum types and lists: {n['proved']} proved "
                      f"({tried} of them then run on 5 to {a.samples} inputs), {n['refuted']} refuted, {n['unknown']} unknown", "invalid": n["invalid"], "secs": round(time.time() - t0, 1),
                      "reasons": dict(why.most_common(40 if a.show else 8)), "failures": bad[:20 if a.show else 5]}, indent=1))
    return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
