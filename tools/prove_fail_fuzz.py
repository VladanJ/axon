#!/usr/bin/env python3
"""Is "proved" true for functions that may fail? (v0.111)

Random functions with `effects fail`, `fails if`, `fail(...)`, calls that pass a failure on and calls under `try`, with conditions and contracts that are right, almost
right or random. Each is given to the SMT prover and then run on many small inputs. A violation is

  - "proved", and an input that meets `requires` breaks a contract, fails where no `fails if` announces it, returns where one does, or goes wrong before it fails;
  - "refuted" with an input that breaks nothing.

usage: python3 tools/prove_fail_fuzz.py [--seed S] [--count N] [--jobs N] [--timeout SECONDS PER SOLVER CALL] [--show]        exit 0 iff there is no violation;
AXON_ROOT=DIR tests another checkout; --sabotage NAME breaks the prover on purpose, to see that this tool notices (see SABOTAGE)."""
import argparse, collections, json, os, random, re, sys, time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402
import axon_smt as S  # noqa: E402

TYPES = "type E = Low(n: Int) | High\ntype P { x: Int, y: Int } invariant x <= y\n"


class Gen:
    def __init__(self, r): self.r, self.n, self.helper = r, 0, None

    def new(self): self.n += 1; return f"v{self.n}"

    def num(self, env, d=0):
        r = self.r; xs = [x for x, t in env if t == "Int"]; k = r.random()
        if xs and k < 0.5 or d >= 2: return r.choice(xs) if xs and r.random() < 0.8 else str(r.choice([0, 1, 2, 3, 5]))
        if k < 0.6: return str(r.choice([0, 1, 2, 3, 5]))
        ps = [x for x, t in env if t == "P"]
        if ps and k < 0.7: return f"{r.choice(ps)}.{r.choice('xy')}"
        return f"({self.num(env, d + 1)} {r.choice('+-+-*/%')} {self.num(env, d + 1)})"

    def cond(self, env, d=0):
        r = self.r; k = r.random(); os_ = [x for x, t in env if t == "Option<Int>"]
        if os_ and k < 0.25: return f"{r.choice(os_)} == {r.choice(['None', 'Some(1)'])}"
        if d < 1 and k < 0.4: return f"({self.cond(env, d + 1)} {r.choice(['&&', '||'])} {self.cond(env, d + 1)})"
        return f"{self.num(env, 1)} {r.choice(['<', '<=', '==', '!=', '>', '>='])} {self.num(env, 1)}"

    def args(self, env):
        """Arguments of the helper, and what its conditions say about them."""
        out = {}
        for p, t in self.helper["ps"]:
            ks = [x for x, u in env if u == t]
            if t != "Int" and not ks: return None
            out[p] = self.r.choice(ks) if ks and self.r.random() < 0.75 else self.num(env, 1) if t == "Int" else ks[0]
        put = lambda x: re.sub(r"\b[abop]\b", lambda m: out.get(m.group(), m.group()), x)
        return f"g({', '.join(out.values())})", [f"({put(c)})" for c in self.helper["fails"]], " && ".join(f"({put(c)})" for c in self.helper["req"]) or "true"

    def body(self, env, typ, may, d=0):
        """Statements and a value. `self.due`: conditions over the parameters under which it fails, as far as they are known."""
        r = self.r; out, env = [], list(env); fail = lambda: "fail(" + (r.choice([f"Low({self.num(env, 1)})", "High"]) if typ == "E" else r.choice(['"no"', f'"no " + to_str({self.num(env, 1)})'])) + ")"
        for _ in range(r.choice([0, 1, 1, 2, 2, 3]) if d == 0 else r.choice([0, 0, 1])):
            k = r.random(); v = self.new()
            if k < 0.35 and may: c = self.cond(env); out.append(f"if {c} {{ {fail()} }}"); self.due.append(c)
            elif k < 0.5: out.append(f"let {v} = {self.num(env)}"); env.append((v, "Int"))
            elif self.helper and self.helper["may"] and k < 0.75 and may and self.helper["typ"] == typ:
                g = self.args(env)
                if not g: continue
                form = r.random()
                if form < 0.6: out.append(f"let {v} = {g[0]}"); self.due += g[1]; env.append((v, "Int"))
                elif form < 0.8: c = self.cond(env); out.append(f"let {v} = if {c} {{ {g[0]} }} else {{ {self.num(env)} }}"); self.due += [f"{c} && {x}" for x in g[1]]; env.append((v, "Int"))
                else: c = self.cond(env); out.append(f"let {v} = {c} && {g[0]} > {self.num(env, 1)}"); self.due += [f"{c} && {x}" for x in g[1]]
            elif self.helper and self.helper["may"]:
                g = self.args(env)
                if not g: continue
                bad = f"Err(Low(k)) => {r.choice(['k', '0', self.num(env, 1)])}, Err(High) => {self.num(env, 1)}" if self.helper["typ"] == "E" else f"Err(_) => {fail() if may and r.random() < 0.2 else self.num(env, 1)}"
                if "fail(" in bad: self.due += g[1]
                call = f"match try {g[0]} {{ Ok(w) => {r.choice(['w', 'w', self.num(env + [('w', 'Int')], 1)])}, {bad} }}"
                out.append(f"let {v} = {call}" if r.random() < 0.6 else f"let {v} = if {g[2]} {{ {call} }} else {{ {self.num(env, 1)} }}"); env.append((v, "Int"))
        os_ = [x for x, t in env if t == "Option<Int>"]; k = r.random()
        if os_ and k < 0.35:
            o = r.choice(os_); w = self.new(); none = fail() if may and r.random() < 0.6 else self.num(env)
            if "fail(" in none: self.due.append(f"{o} == None")
            out.append(f"match {o} {{ Some({w}) => {self.num(env + [(w, 'Int')])}, None => {none} }}")
        elif k < 0.6 and d == 0:
            c = self.cond(env); a, b = self.body(env, typ, may, 1), self.body(env, typ, may, 1); out.append(f"if {c} {{ {a} }} else {{ {b} }}")
        elif k < 0.65 and may: out.append(f"P({self.num(env, 1)}, {self.num(env, 1)}).x")
        else: out.append(self.num(env))
        return "\n  ".join(out)

    def fn(self, name, may):
        r = self.r; ps = [("a", "Int")] + r.sample([("b", "Int"), ("o", "Option<Int>"), ("p", "P")], r.randint(0, 2)); typ = r.choice(["E", "Str"]) if name == "g" or not self.helper or r.random() < 0.2 else self.helper["typ"]; self.due = []
        req = [f"{x} >= -9 && {x} <= 9" for x, t in ps if t == "Int" and r.random() < 0.85] + [f"match {x} {{ Some(q) => q >= -9 && q <= 9, None => true }}" for x, t in ps if t == "Option<Int>" and r.random() < 0.85] + [
            f"{x}.x >= -9 && {x}.y <= 9" for x, t in ps if t == "P" and r.random() < 0.85] + ([f"{ps[0][0]} != {r.randint(0, 3)}"] if r.random() < 0.25 else [])
        body = self.body(ps, typ, may); names = {x for x, _ in ps}
        fails = [c for c in dict.fromkeys(self.due) if not re.search(r"\b(v\d+|w|k)\b", c)] if may and r.random() < 0.75 else []
        if fails and r.random() < 0.2: fails[r.randrange(len(fails))] = self.cond(ps)
        if fails and r.random() < 0.1: fails.pop()
        k = r.random(); last = body.split("\n  ")[-1]
        ens = [f"result == {last}"] if "\n" in body and k < 0.4 and not re.search(r"\b(v\d+|w|k)\b|fail|try|if|match|[{}]", last) else [f"result == ({body})"] if "\n" not in body and not re.search("fail|try|g", body) and k < 0.8 else [
            f"result {r.choice(['<=', '>=', '!=', '=='])} {self.num(ps, 1)}"] if k < 0.8 else []
        if name == "g" and "\n" not in body and "fail" not in body and "try" not in body: ens = [f"result == ({body})"]
        head = f"fn {name}({', '.join(f'{p}: {t}' for p, t in ps)}) -> Int\n" + ("  effects fail" + (" E" if typ == "E" else "") + "\n" if may else "") + "".join(f"  requires {x}\n" for x in req) + "".join(f"  fails if {x}\n" for x in fails) + "".join(
            f"  ensures {x}\n" for x in ens)
        return head + "{ " + body + " }\n", {"ps": ps, "fails": fails, "req": req, "may": may, "typ": typ}


def pair(r):
    """A helper that says exactly when it fails, and a function that relies on it, in the four ways that there are; its contract is right, or one part of it is not."""
    g = Gen(r); two = r.random() < 0.6; env = [("a", "Int"), ("b", "Int")][:1 + two]; typ = r.choice(["", " E"]); lim = lambda ps: "".join(f"  requires {p} >= -9 && {p} <= 9\n" for p in ps)
    far = r.random() < 0.25  # the helper repeats what it requires, and the caller may not keep to it
    plain = lambda e: r.choice([x for x, _ in e] + ["1", "2"]) + r.choice([" + ", " - ", " * "]) + r.choice([x for x, _ in e] + ["1", "2"])
    c, v = f"{plain(env)} {r.choice(['<', '<=', '==', '>', '>='])} {r.randint(-3, 5)}", plain(env); bad = r.choice(['fail("no")', f'fail("no " + to_str({v}))'] if not typ else ["fail(High)", f"fail(Low({v}))"])
    helper = f"fn g({', '.join(f'{p}: Int' for p, _ in env)}) -> Int\n  effects fail{typ}\n{lim([p for p, _ in env])}  fails if {c}\n  ensures result == {v}\n" + ("  ensures a >= -9 && a <= 9\n" if far else "") + r.choice([f"{{ if {c} {{ {bad} }}\n  {v} }}\n", f"{{ if {c} {{ {bad} }} else {{ {v} }} }}\n",
        f"{{ let w = {v}\n  if !({c}) {{ return w }}\n  {bad} }}\n"])
    out = {p: r.choice(["x", "y", "3", "x", "y"]) for p, _ in env}; put = lambda s: "(" + re.sub(r"\b[ab]\b", lambda m: out[m.group()], s) + ")"
    call, cx, vx = f"g({', '.join(out.values())})", put(c), put(v); fenv = [("x", "Int"), ("y", "Int")]; e1, e2, d = plain(fenv + [("w", "Int")]), plain(fenv), f"x {r.choice(['<', '==', '>'])} {r.randint(-3, 5)}"
    e1x = "(" + re.sub(r"\bw\b", vx, e1) + ")"; way = r.randrange(4); wrong = r.choice(["", "", "", "clause", "value"]); near = lambda s: r.choice([f"({s}) + 1", e2])
    if way == 0: fails, val, body = [], f"if {cx} {{ {e2} }} else {{ {e1x} }}", f"match try {call} {{ Ok(w) => {e1}, Err(_) => {e2} }}"
    elif way == 1: fails, val, body = [cx], e1x, f"let w = {call}\n  {e1}"
    elif way == 2: fails, val, body = [f"{d} && {cx}"], f"if {d} {{ {e1x} }} else {{ {e2} }}", f"let u = if {d} {{ let w = {call}\n {e1} }} else {{ {e2} }}\n  u"
    else: fails, val, body = [d, cx], e1x, f"if {d} {{ {bad if v not in bad else 'fail(High)' if typ else chr(34).join(['fail(', 'no', ')'])} }}\n  let w = {call}\n  {e1}"
    if wrong == "clause" and fails: fails = [f"{fails[0]} && y != {r.randint(-3, 3)}", *fails[1:]] if r.random() < 0.5 else fails[1:] or ["x == 100"]
    if wrong == "value": val = near(val)
    head = f"fn f(x: Int, y: Int) -> Int\n" + (f"  effects fail{typ}\n" if way else "") + (lim("xy").replace("9", "99") if far else lim("xy")) + "".join(f"  fails if {x}\n" for x in fails) + f"  ensures result == ({val})\n"
    return TYPES + helper + head + "{ " + body + " }\n", fenv


def program(seed):
    if seed % 3 == 0: return pair(random.Random(seed))
    g = Gen(random.Random(seed)); src = TYPES
    if g.r.random() < 0.8: s, g.helper = g.fn("g", True); src += s
    s, f = g.fn("f", g.r.random() < 0.65 or not g.helper); return src + s, f["ps"]


def small(t, r):
    if t == "Int": return r.choice([0, 1, -1, 2, 3, r.randint(-9, 9), r.randint(-12, 12) * r.choice([1, 1, 8]), 2**63 - 1, -2**63][:9 if r.random() < 0.15 else 7])
    if t == "P": return A.Con("P", sorted([small("Int", r), small("Int", r)]))
    return A.Con("None", []) if r.random() < 0.3 else A.Con("Some", [small("Int", r)])


def wrap(name, change): old = getattr(S.SMT, name); setattr(S.SMT, name, lambda self, *a, **k: change(self, old, *a, **k))


def silent(self, f, cond, what):
    return f(self, S.z3.BoolVal(True) if what.startswith("fails if:") else cond, what)


def never(self, f, h, e, caught=False):
    n = len(self.alive); v = f(self, h, e, caught)
    if len(self.alive) > n: self.call_assume.append(self.alive.pop())  # taken for true everywhere, also before the call
    return v


def swapped(self, f, h, e, caught=False):
    v = f(self, h, e, caught)
    return S.z3.If(S.z3.Not(v.arg(0)), v.arg(1), v.arg(2)) if caught and v is not None and S.z3.is_app_of(v, S.z3.Z3_OP_ITE) else v


def dead(self, f, e, want):
    v = f(self, e, want); self.alive[-1:] = [S.z3.BoolVal(False)] if v is not None else self.alive[-1:]  # as if it failed whatever the guard says
    return v


def loud(self, f, cond, what):
    live, self.alive = self.alive, [] if not what.startswith("fails if:") else self.alive
    try: return f(self, cond, what)
    finally: self.alive = live


def loose(self, f, h, e, caught=False):
    n = len(self.call_assume); v = f(self, h, e, caught)
    self.call_assume[n:] = [S.z3.And(*[y.arg(1) if S.z3.is_implies(y) else y for y in (x.arg(1).children() if S.z3.is_and(x.arg(1)) else [x.arg(1)])]) if S.z3.is_implies(x) else x for x in self.call_assume[n:]]
    return v


SABOTAGE = {  # name -> what to break
    "clause_unchecked": lambda: wrap("obligation", silent),  # nobody proves that `fails if` is true, and callers rely on it
    "never_fails": lambda: wrap("call_val", never),  # a call that may fail is taken to return
    "swapped": lambda: wrap("call_val", swapped),  # Ok and Err exchanged
    "dead_code": lambda: wrap("fail", dead),  # after `if c { fail(..) }` nothing is checked any more
    "loose_facts": lambda: wrap("call_val", loose),  # what a helper promises for its result is used where it failed or was not called
}


def limits(): S.z3.set_param("memory_max_size", 1500)


def job(a):
    seed, timeout, sabotage, samples = a
    if sabotage and not getattr(S, "broken", None): SABOTAGE[sabotage](); S.broken = True
    src, ps = program(seed); res = {"seed": seed, "src": src}
    try:
        m = A.load(src, surface=True); c = A.Checker(m); c.check()
        if c.errors: return {**res, "status": "invalid", "why": c.errors[0]["code"] + " " + c.errors[0]["message"][:90]}
    except A.AxError as e: return {**res, "status": "invalid", "why": e.d["code"] + " " + e.d["message"][:90]}
    proved = set()
    try:
        if "g" in m.fns and S.z3_prove(m.fns["g"], m, timeout=timeout)[0] == "proved": proved.add("g")
        fn = m.fns["f"]; st, cex = S.z3_prove(fn, m, timeout=timeout, proved=proved)
    except Exception as e: return {**res, "status": "crash", "why": f"{type(e).__name__}: {e}"}
    res.update(status=st, may="fail" in fn.effects, clause=bool(fn.fails), tries="try " in src)
    if st == "unknown": return {**res, "why": str(cex)[:70]}
    r = random.Random(seed); names = [n for n, _ in fn.params]
    if st == "refuted":
        ok, _ = S._replay_fails(fn, m, cex)
        return res if ok else {**res, "status": "violation", "why": f"refuted by an input that breaks nothing: {cex}"}
    held = failed = 0
    for _ in range(samples):
        args = [small(t, r) for _, t in ps]; it = A.Interp(m)
        try:
            if not all(it.ev(q, dict(zip(names, args)), "") for q in fn.requires): continue
        except A.AxError: continue
        held += 1
        try: it.call("f", args)
        except A.AxFail: failed += 1
        except A.AxError as e: return {**res, "status": "violation", "why": f"proved, but {[A.vshow(x) for x in args]} gives {e.d['code']}: {e.d['message'][:120]}"}
    return {**res, "held": held, "failed": failed}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--count", type=int, default=1200); ap.add_argument("--timeout", type=float, default=1)
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1)); ap.add_argument("--samples", type=int, default=300); ap.add_argument("--sabotage", choices=list(SABOTAGE)); ap.add_argument("--show", action="store_true")
    a = ap.parse_args(); t0 = time.time()
    if S.z3 is None: print(json.dumps({"ok": True, "summary": "skipped: z3 is not installed"})); return 0
    with ProcessPoolExecutor(a.jobs, initializer=limits) as ex: rs = list(ex.map(job, [(a.seed + i, a.timeout, a.sabotage, a.samples) for i in range(a.count)], chunksize=8))
    n = collections.Counter(r["status"] for r in rs); why = collections.Counter(r["status"] + ": " + r["why"] for r in rs if r["status"] in ("invalid", "unknown", "crash"))
    bad = [r for r in rs if r["status"] in ("violation", "crash")]; good = [r for r in rs if r["status"] == "proved"]
    print(json.dumps({"ok": not bad, "summary": f"{'FAIL' if bad else 'OK'}: {len(bad)} violations in {a.count - n['invalid']} functions with failures: {n['proved']} proved ({sum(bool(r['failed']) for r in good)} of them failed on some input, "
                      f"{sum(r['clause'] for r in good)} with `fails if`), {n['refuted']} refuted, {n['unknown']} unknown", "invalid": n["invalid"], "secs": round(time.time() - t0, 1),
                      "reasons": dict(why.most_common(40 if a.show else 8)), "failures": bad[:20 if a.show else 5]}, indent=1))
    return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
