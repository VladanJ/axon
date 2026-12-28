"""Behavioural diff (`axon.py diff`): what did an edit change?

Two versions of a module are loaded side by side. For every function whose content hash changed, both
versions run on the same inputs, and the smallest input on which they disagree is reported. Contracts,
tests and domains are compared separately: an edit that makes a check pass by weakening it must be
visible as such.

A sample is not a proof: the answer for a function without a found difference is
"no_difference_found" with the number of cases, never "equivalent".

usage: axon.py diff OLD NEW [FN...] [--cases N] [--seconds S] [--spec-gate]
       axon.py diff FILE --rev REV [FN...]        (OLD is FILE at git revision REV)
"""
import contextlib, io, json, os, random, shutil, signal, subprocess, tempfile, time

import axon as A
import axon_world
from axon import Sym, Str

CASES, FN_SECONDS, SHRINK_SECONDS, CASE_SECONDS = 300, 10.0, 5.0, 1.0


class World:
    """One version of a module together with the type tables its values refer to. The tables are
    module globals in axon.py, so running code of a version means installing its tables first."""
    active = None

    def __init__(self, path, edit=None):
        """`edit` (used by tools/check_diff.py) replaces the loaded module, e.g. by a mutant."""
        World.active = None
        self.mod = A.load_file(path)
        if edit is not None: self.mod = edit(self.mod)
        self.tables = [(g, dict(g)) for g in (A.TYPES, A.CTORS, A.TARITY, A.INVS, A.INV_MOD, A.SURFACE)]
        ck = A.Checker(self.mod)
        self.good, self.errors = ck.check(), ck.errors
        World.active = self
        self.deep, self.flat = A.Hasher(self.mod), ByName(self.mod)

    def use(self):
        if World.active is not self:
            for g, saved in self.tables:
                g.clear(); g.update(saved)
            World.active = self
        return self

    def text(self, e):
        self.use()
        return A.undecorate(A.src_of(e), self.mod)


class ByName(A.Hasher):
    """The content hash of a function's own text: callees by name instead of by content, so an edit is
    told apart from a change inherited from a callee."""

    def h(self, name): return "name:" + str(name)

    def own(self, name): return A.Hasher.h(self, name)


# ---------------------------------------------------------------- matching the two versions

def align(old, new, w0, w1):
    """(permutation, reason): new parameter i receives the value of old parameter perm[i]. Parameters are
    matched by name when both versions use the same names, by position otherwise."""
    if len(old.params) != len(new.params):
        return None, f"the number of parameters changed ({len(old.params)} -> {len(new.params)})"
    names = [p for p, _ in old.params]
    if set(names) == {p for p, _ in new.params}:
        perm = [names.index(p) for p, _ in new.params]
    else:
        perm = list(range(len(names)))
    o, n = signature(old, w0), signature(new, w1)
    for i, j in enumerate(perm):
        if n[0][i] != o[0][j]:
            return None, f"the type of parameter '{new.params[i][0]}' changed ({o[0][j][0]} -> {n[0][i][0]})"
    if o[1] != n[1]:
        return None, f"the return type changed ({o[1][0]} -> {n[1][0]})"
    return perm, None


def signature(fn, w):
    """Types as (text, content hash): a type that kept its name but changed its fields is a change."""
    w.use()
    inst = {tp: "Int" for tp in getattr(fn, "type_params", None) or []}
    ty = lambda t: (A.tstr(A.subst(inst, t)), w.deep.ty(A.subst(inst, t)))
    w.deep.plain = True  # v0.109: with another invariant the values still have the same shape, so the versions can be compared where both accept the value
    try: return [ty(t) for _, t in fn.params], ty(fn.ret)
    finally: w.deep.plain = False


def why_not_runnable(fn, w):
    if any(A.has_fn(t) for _, t in fn.params) or A.has_fn(fn.ret):
        return "takes or returns a function: compared through its callers"
    if "ffi" in fn.effects and not A.ffi_runnable(w.mod, fn): return "calls a Rust-only extern"
    if "io" in fn.effects and reaches_builtin(w.mod, fn, {"open"}): return "reads files"
    return None


def reaches_builtin(mod, fn, names):
    seen, todo = {fn.name}, [fn]

    def heads(e):
        if isinstance(e, list) and e:
            if isinstance(e[0], Sym): yield str(e[0])
            for x in e: yield from heads(x)
    while todo:
        f = todo.pop()
        hs = set(heads(f.body))
        if hs & names: return True
        for m in hs & set(mod.fns) - seen:
            seen.add(m); todo.append(mod.fns[m])
    return False


# ---------------------------------------------------------------- inputs

def literals(e, ints, strs):
    if isinstance(e, bool) or isinstance(e, A.U64): return
    if isinstance(e, int): ints.update(x for x in (e - 1, e, e + 1) if A.I64_MIN <= x <= A.I64_MAX)
    elif isinstance(e, Str): strs.add(str(e))
    elif isinstance(e, list):
        for x in e: literals(x, ints, strs)


class Inputs:
    """Random inputs, biased toward the constants of the changed code: `x > 100` -> `x >= 100` differs at
    one value only, which uniform sampling would miss."""

    def __init__(self, exprs, rnd):
        ints, strs = set(), set()
        for e in exprs: literals(e, ints, strs)
        self.ints, self.rnd = sorted(ints), rnd
        self.strs = sorted(strs | {str(i) for i in ints if abs(i) < 10**6})  # text that is parsed as a number

    def value(self, t, depth=0):
        r = self.rnd
        if t == "Int" and self.ints and r.random() < 0.5: return r.choice(self.ints)
        if t == "Str" and self.strs and r.random() < 0.6:
            return "".join(r.choice(self.strs + ["", "a", "1", " "]) for _ in range(r.choice([1, 1, 2, 3])))
        if isinstance(t, tuple) and t[0] == "List":
            out = []
            for _ in range(r.choice([0, 1, 2, 3, 5, 8])):
                out.append(r.choice(out) if out and r.random() < 0.2 else self.value(t[1], depth + 1))
            return out
        if isinstance(t, tuple) and t[0] == "Option":
            return A.SOME(self.value(t[1], depth + 1)) if r.random() < 0.7 else A.NONE()
        if isinstance(t, tuple) and t[0] == "Adt":
            v = A.gen(t, r, depth)  # chooses the constructor and bounds recursive types
            sub = dict(zip(A.TARITY.get(t[1], []), t[2]))
            return A.Con(v.ctor, [self.value(A.subst(sub, ft), depth + 1) if ft in ("Int", "Str") else fv
                                  for (_, ft), fv in zip(A.TYPES[t[1]][v.ctor], v.fields)])
        return A.gen(t, r, depth)

    def param(self, name, t, domains):
        ds = [d[name] for d in domains if name in d]
        if ds and t in ("Int", ("List", "Int")):
            lo, hi = min(d[0] for d in ds), max(d[1] for d in ds)
            one = lambda: self.rnd.choice([x for x in self.ints if lo <= x <= hi] + [lo, hi, self.rnd.randint(lo, hi)])
            return one() if t == "Int" else [one() for _ in range(self.rnd.choice([0, 1, 2, 3, 5, 8]))]
        return self.value(t)


def test_inputs(w, name):
    """The arguments that literal calls of `name` in the unit tests use."""
    w.use()
    out, fn = [], w.mod.fns[name]
    if getattr(fn, "type_params", None): return []  # the tests may use other type arguments than Int

    def walk(e):
        if not isinstance(e, list) or not e: return
        if e[0] == name:
            try:
                args = [x for x, _ in A.resolve_args(e, fn.params, "", name, allow_positional=True)]
                if all(A.is_literal(x) for x in args): out.append([A.Interp(w.mod).ev(x, {}, "") for x in args])
            except (A.AxError, A.AxFail, KeyError): pass
        for x in e[1:]: walk(x)
    for _, e, _ in w.mod.tests: walk(e)
    return out


# ---------------------------------------------------------------- running one case

def admits(w, fn, args):
    w.use()
    env = {p: v for (p, _), v in zip(fn.params, args)}
    A.arm(CASE_SECONDS)
    try: return (not A.INVS or all(A.valid(w.mod, v) for v in args)) and all(A.Interp(w.mod).ev(r, env, "") for r in fn.requires)
    except (A.AxError, A.AxFail, A._Slow): return False
    finally: A.disarm()


def outcome(w, fn, args, seed):
    """(kind, text) of a call: a value, a declared failure or an error code; plus what it did outside: (printed,
    files written). `seed` decides how the simulated world answers, the same for both versions."""
    w.use()
    out, world = io.StringIO(), axon_world.Seeded(seed)
    A.arm(CASE_SECONDS)
    try:
        r = ("value", A.vshow(A._flat(A.Interp(w.mod, out=out, world=world).call(fn.name, list(args)))))
    except A.AxFail as f: r = ("fail", f"fail({A.vshow(A._flat(f.value))})")
    except A.AxError as e: r = ("error", e.d["code"])
    except RecursionError: r = ("error", "E_DEPTH")
    except A._Slow: r = ("slow", "")
    finally: A.disarm()
    did = (out.getvalue(), world.changes())
    return r + ((did,) if any(did) else ())


def shown(o):
    text = o[1] if len(o[1]) <= 400 else o[1][:400] + "..."
    if len(o) == 2: return text
    return {"result": text, **({"printed": o[2][0][:400]} if o[2][0] else {}), **({"wrote": list(o[2][1][:10])} if o[2][1] else {})}


def smaller(t, v):
    """Like axon.shrink_value, but shrinking every element of a list, not only the first."""
    if isinstance(t, tuple) and t[0] == "List":
        yield from A._shrink_list(v)
        for i in range(min(len(v), 8)):
            for e in smaller(t[1], v[i]): yield v[:i] + [e] + v[i + 1:]
    else:
        yield from A.shrink_value(t, v)


def minimize(args, types, still):
    """Greedy structural shrinking of `args` while `still(args)` holds."""
    deadline, improved = time.time() + SHRINK_SECONDS, True
    while improved and time.time() < deadline:
        improved = False
        for i, t in enumerate(types):
            for c in smaller(t, args[i]):
                if time.time() >= deadline: return args
                cand = args[:i] + [c] + args[i + 1:]
                if still(cand):
                    args, improved = cand, True
                    break
            if improved: break
    return args


def compare(name0, name1, w0, w1, changed, cases, seconds):
    """Run both versions of one function on the same inputs."""
    f0, f1 = w0.mod.fns[name0], w1.mod.fns[name1]
    for w, f in ((w0, f0), (w1, f1)):
        if f.name not in w.good: return {"status": "not_compared", "reason": "does not type-check"}
        why = why_not_runnable(f, w)
        if why: return {"status": "not_compared", "reason": why}
    perm, why = align(f0, f1, w0, w1)
    if perm is None: return {"status": "not_compared", "reason": why}
    old_args = lambda args: [args[perm.index(j)] for j in range(len(perm))]
    exprs = []
    for w, f in ((w0, f0), (w1, f1)):
        w.use()
        calls, _ = A.call_graph(w.mod)
        for n in A.reach(calls, f.name):
            if n == f.name or n in changed: exprs += [w.mod.fns[n].body, *w.mod.fns[n].requires]
    seeds = [[a[j] for j in perm] for a in test_inputs(w0, name0)] + test_inputs(w1, name1)
    w1.use()
    inst = {tp: "Int" for tp in getattr(f1, "type_params", None) or []}
    types = [A.subst(inst, t) for _, t in f1.params]
    names = [p for p, _ in f1.params]
    dom0 = {names[i]: f0.domain[f0.params[j][0]] for i, j in enumerate(perm) if f0.params[j][0] in f0.domain}
    rnd = random.Random(0)
    gen = Inputs(exprs, rnd)
    ran = differ = slow = tried = 0
    first, narrowed, widened = None, None, None
    deadline = time.time() + seconds

    def both(args):
        a0 = old_args(args)
        ok0, ok1 = admits(w0, f0, a0), admits(w1, f1, args)
        if not (ok0 and ok1): return ok0, ok1, None, None
        seed = " ".join(A.vshow(a) for a in args)
        return True, True, outcome(w0, f0, a0, seed), outcome(w1, f1, args, seed)
    while ran < cases and tried < cases * 20 and time.time() < deadline:
        w1.use()
        args = seeds.pop(0) if seeds else [gen.param(p, t, (dom0, f1.domain)) for p, t in zip(names, types)]
        tried += 1
        ok0, ok1, o0, o1 = both(args)
        if ok0 != ok1:
            if ok0 and narrowed is None: narrowed = args
            if ok1 and widened is None: widened = args
        if o0 is None: continue
        slow += "slow" in (o0[0], o1[0])
        if o0[0] == o1[0] == "slow":
            if slow >= 3: break
            continue
        ran += 1
        if o0 != o1:
            differ += 1
            if first is None: first = (args, o0, o1)
            if slow >= 3: break  # one version hangs where the other does not: more cases add only time
        if not types: break  # no parameters: one case is all there is
    show_args = lambda args: {A.undecorate(p, w1.mod): A.dshow(v) for p, v in zip(names, args)}
    res = {"status": "no_difference_found", "cases": ran}
    if first is not None:
        args, o0, o1 = first
        kinds = (o0[0], o1[0])

        def still(c):
            _, _, x, y = both(c)
            w1.use()
            return x is not None and x != y and (x[0], y[0]) == kinds
        w1.use()
        args = minimize(args, types, still)
        _, _, x, y = both(args)
        if x is not None and x != y: o0, o1 = x, y
        w1.use()
        label = lambda o: "still running after %g s" % CASE_SECONDS if o[0] == "slow" else shown(o)
        res = {"status": "changed", "input": show_args(args), "old": label(o0), "new": label(o1),
               "differs": f"{differ}/{ran}"}
    elif ran == 0:
        res = {"status": "not_compared",
               "reason": "every case was too slow" if slow else "no generated input satisfies both preconditions"}
    elif ran < min(cases, 30) and types:
        res["warning"] = f"only {ran} of {tried} generated inputs were usable: this says little"
    w1.use()
    for key, args, now in (("now_rejected", narrowed, False), ("now_accepted", widened, True)):
        if args is None: continue

        def still_gate(c, now=now):
            r = admits(w0, f0, old_args(c)) != now and admits(w1, f1, c) == now
            w1.use()
            return r
        res[key] = show_args(minimize(args, types, still_gate))
    return res


# ---------------------------------------------------------------- contracts

def conjuncts(xs):
    out = []
    for x in xs:
        out += conjuncts(x[1:]) if isinstance(x, list) and x and x[0] == "and" else [x]
    return out


class Spec:
    """The contracts of one function in both versions, compared clause by clause."""

    def __init__(self, w0, f0, w1, f1):
        self.w0, self.f0, self.w1, self.f1 = w0, f0, w1, f1
        self.perm, _ = align(f0, f1, w0, w1)

    def clauses(self, w, f, kind):
        w.use()
        sc = {}
        for i, (p, _) in enumerate(f.params):
            sc[p] = f"$p{self.perm[i] if self.perm and f is self.f1 else i}"
        if kind == "ensures": sc["result"] = "$r"
        w.deep.tparams = w.flat.tparams = getattr(f, "type_params", None) or []
        return {json.dumps(w.deep.c(x, sc, f.name)): x for x in (f.fails if kind == "fails" else conjuncts(getattr(f, kind)))}

    def compare(self, kind):
        c0, c1 = self.clauses(self.w0, self.f0, kind), self.clauses(self.w1, self.f1, kind)
        if c0.keys() == c1.keys(): return None
        gone, came = [k for k in c0 if k not in c1], [k for k in c1 if k not in c0]
        entry = {"fn": self.f1.name, "clause": kind, "removed": [self.w0.text(c0[k]) for k in gone],
                 "added": [self.w1.text(c1[k]) for k in came]}
        if set(entry["removed"]) & set(entry["added"]):
            entry["note"] = "the text is the same, but a function it calls changed"
        keeps, w_weak = self.implies(kind, 1, c1, c0, gone)  # new => old: nothing was given up
        holds, w_strong = self.implies(kind, 0, c0, c1, came)  # old => new
        strong, weak = ("strengthened", "weakened") if kind == "ensures" else ("narrowed", "widened")
        entry["verdict"] = {(True, True): "equivalent", (True, False): strong, (False, True): weak,
                            (True, None): f"equivalent or {strong}", (False, False): "different",
                            (False, None): f"{weak} or different", (None, False): f"{strong} or different",
                            (None, True): f"equivalent or {weak}"}.get((keeps, holds), "changed, review it")
        if kind == "ensures" and w_weak: entry["now_allowed"] = w_weak
        if kind == "requires" and w_strong: entry["now_rejected"] = w_strong
        entry["safe"] = (keeps if kind == "ensures" else holds) is True
        return entry

    def compare_fails(self):
        """v0.111: `fails if` promises both that it fails and that it does not, so any other condition is another promise."""
        f0, f1 = self.f0, self.f1; c0, c1 = self.clauses(self.w0, f0, "fails"), self.clauses(self.w1, f1, "fails")
        if c0.keys() == c1.keys(): return None
        entry = {"fn": f1.name, "clause": "fails if", "removed": [self.w0.text(x) for k, x in c0.items() if k not in c1], "added": [self.w1.text(x) for k, x in c1.items() if k not in c0]}
        if not c0 or not c1: return {**entry, "verdict": "weakened" if c0 else "strengthened", "safe": not c0}
        due = lambda s: [Sym("or"), *(c1 if s else c0).values()]; seen = None
        if self.perm is not None and not any(A.has_fn(t) for _, t in f1.params):
            inst = {tp: "Int" for tp in getattr(f1, "type_params", None) or []}; types = [A.subst(inst, t) for _, t in f1.params]; names = [n for n, _ in f1.params]
            self.w1.use(); gen = Inputs([*c0.values(), *c1.values(), f1.body, f0.body], random.Random(1)); end = time.time() + 3.0

            def other(args):
                if any(self.holds(s, f.requires, args, None) is not True for s, f in ((0, f0), (1, f1))): return False
                a, b = self.holds(0, [due(0)], args, None), self.holds(1, [due(1)], args, None); self.w1.use(); return None not in (a, b) and a != b
            for _ in range(1500):
                if seen or time.time() > end: break
                args = [gen.param(n, t, (f1.domain,)) for n, t in zip(names, types)]
                if other(args): args = minimize(args, types, other); seen = {**{A.undecorate(n, self.w1.mod): A.dshow(v) for n, v in zip(names, args)}, "now": "fails" if self.holds(1, [due(1)], args, None) else "does not fail"}
        if seen: return {**entry, "verdict": "different", "example": seen, "safe": False}
        same = self.proved("requires", 1, [*f0.requires, *f1.requires], [[Sym("="), due(0), due(1)]])
        return {**entry, "verdict": "equivalent" if same else "changed, review it", "safe": same}

    def implies(self, kind, side, p, q, missing):
        """Does clause set p (of version `side`) imply clause set q (of the other version)?
        (True, None) by subset or by proof, (False, witness) by an example, (None, None) if unknown."""
        if not missing: return True, None
        if self.perm is None: return None, None
        wit = self.witness(kind, side, list(p.values()), [q[k] for k in missing])
        if wit: return False, wit
        return (True, None) if self.proved(kind, side, list(p.values()), [q[k] for k in missing]) else (None, None)

    def env(self, side, args, result):
        """The environment of version `side` for arguments in new parameter order."""
        f = self.f1 if side else self.f0
        vals = args if side else [args[self.perm.index(j)] for j in range(len(self.perm))]
        return {**{n: v for (n, _), v in zip(f.params, vals)}, "result": result}

    def holds(self, side, xs, args, result):
        w = (self.w1 if side else self.w0).use()
        A.arm(CASE_SECONDS)
        try: return all(A.Interp(w.mod).ev(x, self.env(side, args, result), "") for x in xs)
        except (A.AxError, A.AxFail, A._Slow): return None
        finally: A.disarm()

    def witness(self, kind, side, p, q):
        w1, f1 = self.w1.use(), self.f1
        inst = {tp: "Int" for tp in getattr(f1, "type_params", None) or []}
        types = [A.subst(inst, t) for _, t in f1.params]
        ret = A.subst(inst, f1.ret)
        if any(A.has_fn(t) for t in [*types, ret]): return None
        names = [n for n, _ in f1.params]
        gen = Inputs([*p, *q, f1.body, self.f0.body], random.Random(1))
        pre = [(0, self.f0.requires), (1, f1.requires)] if kind == "ensures" else []

        def good(args, result):
            r = (all(self.holds(s, xs, args, result) is True for s, xs in pre)
                 and self.holds(side, p, args, result) is True and self.holds(1 - side, q, args, result) is False)
            self.w1.use()
            return r
        deadline = time.time() + 4.0
        for _ in range(1500):
            if time.time() > deadline: return None
            args = [gen.param(n, t, (f1.domain,)) for n, t in zip(names, types)]
            results = [None]
            if kind == "ensures":
                results = [gen.value(ret)]
                if all(self.holds(s, xs, args, None) is True for s, xs in pre):
                    self.w1.use()  # near misses of a real result: most contracts reject random values
                    A.arm(CASE_SECONDS)
                    try: real = A._flat(A.Interp(self.w1.mod, out=io.StringIO(), world=axon_world.for_input(args)).call(f1.name, list(args)))
                    except (A.AxError, A.AxFail, A._Slow, RecursionError): real = None
                    finally: A.disarm()
                    if real is not None or ret == "Unit":
                        results += [real] + [c for _, c in zip(range(12), smaller(ret, real))]
                self.w1.use()
            for r in results:
                if not good(args, r): continue
                args = minimize(args, types, lambda c: good(c, r))
                if kind == "ensures": r = minimize([r], [ret], lambda c: good(args, c[0]))[0]
                out = {A.undecorate(n, w1.mod): A.dshow(v) for n, v in zip(names, args)}
                return {**out, "result": A.dshow(r)} if kind == "ensures" else out
        return None

    def proved(self, kind, side, p, q):
        """p => q by the SMT backend: a synthetic function that requires p and returns q must always
        return true. Both clause sets must mean the same in one version, so every function they
        mention has to be unchanged."""
        import axon_smt
        if axon_smt.z3 is None or [n for n, _ in self.f0.params] != [n for n, _ in self.f1.params]: return False
        pre = [*self.f0.requires, *self.f1.requires] if kind == "ensures" else []
        fns = set()
        for x in (*p, *q, *pre): A.refs(x, fns)
        names = {n for k, n in fns if k == "fn"}
        for n in names & (set(self.w0.mod.fns) | set(self.w1.mod.fns)):
            if self.w0.mod.fns.get(n) is None or self.w1.mod.fns.get(n) is None: return False
            self.w0.use(); h0 = self.w0.deep.h(n)
            self.w1.use(); h1 = self.w1.deep.h(n)
            if h0 != h1: return False
        w, res = self.w1.use(), "result$v"

        def ren(e):
            if isinstance(e, Sym): return Sym(res) if e == "result" else e
            return [ren(x) for x in e] if isinstance(e, list) else e
        both = lambda xs: True if not xs else ren(xs[0]) if len(xs) == 1 else [Sym("and")] + [ren(x) for x in xs]
        extra = [(res, self.f1.ret)] if kind == "ensures" else []
        fn = A.Fn(**{**self.f1.__dict__, "name": "spec$implies", "params": [*self.f1.params, *extra], "ret": "Bool",
                     "effects": set(), "fail_type": None, "fails": [], "domain": {}, "requires": [ren(x) for x in (*pre, *p)],
                     "ensures": [[Sym("="), Sym("result"), True]], "body": both(q)})
        m = A.copy_module(w.mod, {**w.mod.fns, fn.name: fn})
        try: return axon_smt.z3_prove(fn, m)[0] == "proved"
        except Exception: return False  # an unsupported construct is "unknown", never "implied"


# ---------------------------------------------------------------- the whole module

def diff_rules(w0, w1):
    """The invariants of types that exist in both versions (v0.109). One that is gone or reads differently is a weaker or another rule until somebody has looked at it."""
    def canon(w):
        w.use(); out = {}
        for tn, cs in A.TYPES.items():
            w.deep.tparams = A.TARITY.get(tn, []); w.deep.tvar = {p: ("Var", f"$t{i}") for i, p in enumerate(w.deep.tparams)}
            out[tn] = {json.dumps([c, w.deep.c(y, {f: A.Slot(f"$p{i}", False) for i, (f, _) in enumerate(fs)}, "")]): w.text(y)
                       for c, fs in cs.items() for x in A.INVS.get(c, ()) for y in conjuncts([x])}
        w.deep.tparams, w.deep.tvar = (), {}
        return out
    r0, r1 = canon(w0), canon(w1); out = []
    for tn in r0:
        if tn not in r1 or r0[tn].keys() == r1[tn].keys(): continue
        gone, came = [r0[tn][k] for k in r0[tn] if k not in r1[tn]], [r1[tn][k] for k in r1[tn] if k not in r0[tn]]
        out.append({"type": tn, "clause": "invariant", "removed": gone, "added": came, "verdict": "strengthened" if not gone else "weakened" if not came else "changed, review it", "safe": not gone,
                    **({"note": "the text is the same, but a function it calls changed"} if set(gone) & set(came) else {})})
    return out


def diff_tests(w0, w1):
    def canon(w):
        w.use()
        replay = {n: os.path.basename(t) for n, t in w.mod.traces.items()}
        return {n: (json.dumps([w.flat.c(e, {}, ""), code, replay.get(n)]), e, code) for n, e, code in w.mod.tests}
    t0, t1 = canon(w0), canon(w1)
    text = lambda w, t: (f"fails {t[2]}: " if t[2] else "") + w.text(t[1])
    return {"removed": [{"test": n, "was": text(w0, t0[n])} for n in t0 if n not in t1],
            "changed": [{"test": n, "old": text(w0, t0[n]), "new": text(w1, t1[n])}
                        for n in t0 if n in t1 and t0[n][0] != t1[n][0]],
            "added": [n for n in t1 if n not in t0]}


def diff(old_path, new_path, names=(), cases=CASES, seconds=FN_SECONDS, spec_gate=False):
    w0 = World(old_path)
    w1 = World(new_path)
    A.CURRENT["mod"] = w1.mod
    f0, f1 = w0.mod.fns, w1.mod.fns
    w0.use(); h0 = {n: w0.deep.h(n) for n in f0}; o0 = {n: w0.flat.own(n) for n in f0}
    w1.use(); h1 = {n: w1.deep.h(n) for n in f1}; o1 = {n: w1.flat.own(n) for n in f1}
    unknown = [n for n in names if n not in f1 and n not in f0]
    if unknown:
        raise A.AxError("E_USAGE", f"unknown function '{unknown[0]}'", fix=A.suggest(unknown[0], f1))
    gone, came = [n for n in f0 if n not in f1], [n for n in f1 if n not in f0]
    renamed, pairs = [], [(n, n) for n in f1 if n in f0]
    for n in list(gone):  # same content under another name
        m = next((m for m in came if h1[m] == h0[n]), None)
        if m: renamed.append({"old": n, "new": m}); gone.remove(n); came.remove(m)
    changed0 = {n for n in f0 if h0[n] != h1.get(n)}
    changed1 = {n for n in f1 if h1[n] != h0.get(n)}
    edited = {n for n, _ in pairs if o0[n] != o1[n]}
    calls, callers = A.call_graph(w1.mod)
    wanted = lambda n: not names or n in names
    functions, contracts, domains = [], [], []
    old_handler = signal.signal(signal.SIGALRM, A._alarm)
    try:
        for a, b in sorted(pairs, key=lambda p: (p[1] not in edited, list(f1).index(p[1]))):
            if h0[a] == h1[b] or not wanted(b): continue
            r = compare(a, b, w0, w1, changed0 | changed1, cases, seconds)
            entry = {"fn": b, "edited": b in edited, **r}
            if b in edited:
                dep = sorted(A.reach(callers, b) - {b})
                if dep: entry["affects"] = dep
            else:
                entry["via"] = sorted((A.reach(calls, b) - {b}) & (edited | set(came)))
            functions.append(entry)
        for a, b in pairs:
            if h0[a] == h1[b] or not wanted(b): continue
            s = Spec(w0, f0[a], w1, f1[b])
            contracts += [c for c in (s.compare("requires"), s.compare("ensures"), s.compare_fails()) if c]
            w1.use()
        for a, b in pairs:
            if f0[a].domain != f1[b].domain and wanted(b):
                d0, d1 = f0[a].domain, f1[b].domain
                inside = all(p in d0 and d0[p][0] >= d1[p][0] and d0[p][1] <= d1[p][1] for p in d1)
                domains.append({"fn": b, "old": {p: f"{lo}..{hi}" for p, (lo, hi) in d0.items()},
                                "new": {p: f"{lo}..{hi}" for p, (lo, hi) in d1.items()}, "safe": inside})
    finally:
        A.disarm(); signal.signal(signal.SIGALRM, old_handler)
    tests = diff_tests(w0, w1)
    w1.use()
    lost = [n for n in gone if f0[n].contracts()]
    contracts += diff_rules(w0, w1)
    w1.use()
    risks = ([f"{c['clause']} of '{c.get('fn') or c['type']}': {c['verdict']}" for c in contracts if not c["safe"]]
             + [f"test '{t['test']}' removed" for t in tests["removed"]]
             + [f"test '{t['test']}' changed" for t in tests["changed"]]
             + [f"domain of '{d['fn']}' narrowed" for d in domains if not d["safe"]]
             + [f"'{n}' and its contract removed" for n in lost])
    beh = [f["fn"] for f in functions if f["status"] == "changed"]
    same = sum(f["status"] == "no_difference_found" for f in functions)
    skipped = sum(f["status"] == "not_compared" for f in functions)
    said = [{(a.get("fn"), a["text"]) for a in A.assumptions(w.mod)} for w in (w0, w1)]
    row = lambda xs: [{**({"fn": f} if f else {}), "text": t} for f, t in sorted(xs, key=str)]
    assumed = {k: row(v) for k, v in (("added", said[1] - said[0]), ("removed", said[0] - said[1])) if v}
    if not (functions or gone or came or renamed or contracts or domains or any(tests.values()) or assumed):
        summary = "OK: no semantic change"
    else:
        summary = (f"{len(edited)} edited; behaviour changed in {len(beh)}" + (f" ({', '.join(beh)})" if beh else "")
                   + f", no difference found in {same}, {skipped} not compared; "
                   + (f"SPEC: {len(risks)} to review" if risks else "spec not weakened"))
    ok = not w1.errors and not (spec_gate and risks)
    out = {"summary": summary if ok else "FAIL: " + summary.removeprefix("OK: ") + (f"; the new version has {len(w1.errors)} errors" if w1.errors else ""), "ok": ok, "errors": w1.errors, "functions": functions,
           "contracts": contracts, "domains": domains, "tests": {k: v for k, v in tests.items() if v},
           "assumptions": assumed, "spec_review": risks, "added": came, "removed": gone, "renamed": renamed}
    return {k: v for k, v in out.items() if v or k in ("ok", "summary")}


@contextlib.contextmanager
def at_revision(path, rev):
    """The file at a git revision, in a temporary tree with every other Axon module of that revision
    (imports resolve next to the importing file or in the working directory)."""
    path = os.path.abspath(path)

    def git(*args, **kw):
        p = subprocess.run(["git", *args], cwd=os.path.dirname(path), capture_output=True, **kw)
        if p.returncode:
            raise A.AxError("E_USAGE", f"git {args[0]}: {p.stderr.decode(errors='replace').strip()}",
                            fix="--rev needs a file in a git repository and a revision that has it")
        return p.stdout
    root = os.path.realpath(git("rev-parse", "--show-toplevel").decode().strip())
    rel = os.path.relpath(os.path.realpath(path), root).replace(os.sep, "/")
    commit = git("rev-parse", "--verify", "--end-of-options", rev + "^{commit}").decode().strip()
    files = [f for f in git("ls-tree", "-r", "-z", "--name-only", "--full-tree", commit).decode().split("\0")
             if f.endswith((".ax", ".axs"))]
    if rel not in files:
        raise A.AxError("E_USAGE", f"'{rel}' does not exist at {rev}", fix="compare two files: diff OLD NEW")
    d, here = tempfile.mkdtemp(prefix="axon-diff-"), os.getcwd()
    try:
        for f in files:
            dst = os.path.join(d, *f.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as fh: fh.write(git("show", f"{commit}:{f}"))
        yield os.path.join(d, *rel.split("/"))
    finally:
        os.chdir(here)
        shutil.rmtree(d, ignore_errors=True)


def cli(argv):
    usage = "usage: diff OLD NEW [FN...] | diff FILE --rev REV [FN...]  [--cases N] [--seconds S] [--spec-gate]"
    opts, pos, i = {"--rev": None, "--cases": CASES, "--seconds": FN_SECONDS}, [], 0
    gate = False
    try:
        while i < len(argv):
            a = argv[i]
            if a in opts:
                opts[a] = type(opts[a] or "")(argv[i + 1]); i += 2; continue
            if a == "--spec-gate": gate = True
            elif a.startswith("--"): raise ValueError(a)
            else: pos.append(a)
            i += 1
        if len(pos) < (1 if opts["--rev"] else 2): raise ValueError("files")
    except (ValueError, IndexError):
        raise A.AxError("E_USAGE", usage) from None
    kw = {"cases": opts["--cases"], "seconds": opts["--seconds"], "spec_gate": gate}
    if opts["--rev"]:
        with at_revision(pos[0], opts["--rev"]) as old:
            return diff(old, pos[0], pos[1:], **kw)
    return diff(pos[0], pos[1], pos[2:], **kw)
