#!/usr/bin/env python3
"""`verify` tests again only what has a new hash, so a hash must change whenever something it depends on does, and only then (v0.103).

In every example one function, or one type, is changed at a time. Every function that reaches the change, directly or not, must get a new
hash, and every other function must keep its own. Until v0.100 a change could be missed in mutual recursion, until v0.102 seven types deep.
Then one parameter at a time gets the name of a function that has nothing to do with it: no hash may change, and nobody may count as a new
caller of that function. In v0.101 and v0.102 such a name could change hashes; `impact` and `context` always listed false callers.

usage: python3 tools/check_hash.py [--jobs N]      exit 0 iff everything holds
"""
import argparse, concurrent.futures as cf, glob, json, os, random, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A

MOST = 40  # functions and types changed per program


def types_in(x):
    """The declared types that a type or an expression mentions, by type name, constructor or field access."""
    if isinstance(x, str):
        s = str(x); return ({s} if s in A.TYPES else set()) | ({A.CTORS[s]} if s in A.CTORS else set())
    return set().union(*map(types_in, x)) if isinstance(x, (list, tuple)) else set()


def closure(start, edges):
    seen, todo = set(start), list(start)
    for x in todo:
        for y in edges(x):
            if y not in seen: seen.add(y); todo.append(y)
    return seen


def renamed(x, old, new, fn, inside):
    """`x` with the variable `old` called `new` (where `inside`), and the argument `:old` of calls to `fn` called `:new`."""
    if isinstance(x, A.Sym): return A.Sym(new) if inside and x == old else x
    if not isinstance(x, list): return x
    if x and x[0] == "field": return [x[0], renamed(x[1], old, new, fn, inside), *x[2:]]
    mine = bool(x) and isinstance(x[0], A.Sym) and x[0] == fn
    return [A.Sym(":" + new) if mine and isinstance(y, A.Sym) and y == ":" + old else renamed(y, old, new, fn, inside) for y in x]


def words(x): return [str(x)] if isinstance(x, A.Sym) else [w for y in x for w in words(y)] if isinstance(x, list) else []


def job(path):
    name, bad, n = os.path.relpath(path, HERE), [], 0
    try:
        mod = A.load_file(path)
        if A.Checker(mod).check() != set(mod.fns): return name, 0, []
    except (A.AxError, RecursionError): return name, 0, []
    rnd = random.Random(name)
    calls = {f: {m for k, m in A.fn_refs(g) if k == "fn" and m in mod.fns} for f, g in mod.fns.items()}
    old = {f: A.Hasher(mod).h(f) for f in mod.fns}
    if {f: A.Hasher(mod).h(f) for f in reversed(list(mod.fns))} != old: bad.append({"case": f"{name}: the order of asking matters"})
    inside = {t: set().union(*(types_in(ft) for fs in cs.values() for _, ft in fs)) if cs else set() for t, cs in A.TYPES.items()}
    uses = {f: closure(types_in([t for _, t in g.params]) | types_in(g.ret), lambda t: inside[t]) for f, g in mod.fns.items()}  # at least what the signature reaches
    # v0.109: a function that the invariants of a type call is part of the type, so of every function that takes or gives such values
    rules = {t: closure({m for c in cs for x in A.INVS.get(c, []) for k, m in A.refs(x, set()) if k == "fn" and m in mod.fns}, lambda y: calls[y]) for t, cs in A.TYPES.items()}
    for f in rnd.sample(sorted(mod.fns), min(MOST, len(mod.fns))):
        g = mod.fns[f]; body = g.body
        g.body = [A.Sym("do"), [A.Sym("show"), 123456789], body]; hs = A.Hasher(mod)  # another program text, whatever its value
        new = {x: hs.h(x) for x in mod.fns}; g.body = body; n += 1
        want = {x for x in mod.fns if any(y == f or any(f in rules[t] for t in uses[y]) for y in closure([x], lambda y: calls[y]))}; got = {x for x in mod.fns if new[x] != old[x]}
        if want != got: bad.append({"case": f"{name}: change of {f}", "missed": sorted(want - got)[:8], "changed without reason": sorted(got - want)[:8]})
    for t in rnd.sample(sorted(A.TYPES), min(MOST, len(A.TYPES))):
        cs = A.TYPES[t]; c = next(iter(cs))
        A.TYPES[t] = {**cs, c: [*cs[c], ("added__", "Int")]}; hs = A.Hasher(mod)
        new = {x: hs.h(x) for x in mod.fns}; A.TYPES[t] = cs; n += 1
        missed = [x for x in mod.fns if t in uses[x] and new[x] == old[x]]
        if missed: bad.append({"case": f"{name}: change of the type {t}", "missed": missed[:8]})
    for f in rnd.sample(sorted(mod.fns), min(MOST, len(mod.fns))):
        g = mod.fns[f]; mine = set(words([*g.requires, *g.ensures, *g.fails, g.body]))
        free = [x for x in sorted(mod.fns) if x != f and x not in mine and x not in dict(g.params) and ("fn", x) not in A.fn_refs(g)]
        if not g.params or not free: continue
        q, z = rnd.choice(g.params)[0], rnd.choice(free)
        if str(q) in mod.fns: continue
        keep = {x: (h.params, h.requires, h.ensures, h.fails, h.body) for x, h in mod.fns.items()}
        for x, h in mod.fns.items(): h.requires, h.ensures, h.fails, h.body = (renamed(e, q, z, f, x == f) for e in (h.requires, h.ensures, h.fails, h.body))
        g.params = [(A.Sym(z) if a == q else a, t) for a, t in g.params]; hs = A.Hasher(mod); n += 1
        wrong = sorted(x for x in mod.fns if hs.h(x) != old[x]); caller = ("fn", z) in A.fn_refs(g)
        for x, h in mod.fns.items(): h.params, h.requires, h.ensures, h.fails, h.body = keep[x]
        if wrong or caller: bad.append({"case": f"{name}: parameter {q} of {f} renamed to {z}", "changed without reason": wrong[:8], "false caller": caller})
    return name, n, bad


def same_text():
    """`size(x)` calls the parameter `size` or, if the parameter has another name, the function. Both had the same hash until v0.102, and `diff` said
    "no semantic change" for an edit from one to the other."""
    import axon_diff as D
    src = open(os.path.join(HERE, "examples", "local_names.axs")).read(); a = "pub fn through(size: Fn"; bad = []
    if src.count(a) != 1: return 0, [{"case": "examples/local_names.axs has no function `through`"}]
    with tempfile.TemporaryDirectory(prefix="axon-hash-") as d:
        p, q = os.path.join(d, "p.axs"), os.path.join(d, "q.axs")
        open(p, "w").write(src); open(q, "w").write(src.replace(a, "pub fn through(f: Fn"))
        h, g = ((lambda m: {f: A.Hasher(m).h(f) for f in m.fns})(A.load_file(x)) for x in (p, q))
        if h["through"] != h["through_f"]: bad.append({"case": "local_names: the name of a parameter that is called changes the hash"})
        if h["through"] == g["through"]: bad.append({"case": "local_names: calling the parameter and calling the function have the same hash"})
        if "through" not in json.dumps(D.diff(p, q)): bad.append({"case": "local_names: diff does not mention a function that now calls something else"})
    return 3, bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--jobs", type=int, default=4); a = ap.parse_args()
    fs = sorted(f for p in ("examples/**/*.axs", "examples/**/*.ax", "maintenance/axon/app.axs") for f in glob.glob(os.path.join(HERE, p), recursive=True))
    with cf.ProcessPoolExecutor(a.jobs) as ex: res = list(ex.map(job, fs))
    bad, n, k = [b for r in res for b in r[2]], sum(r[1] for r in res), sum(r[1] > 0 for r in res)
    m, more = same_text(); n += m; bad += more
    print(json.dumps({"ok": not bad and n > 0, "failures": bad[:20], "summary": (f"FAIL: {len(bad)} of " if bad else "OK: ") + f"{n} changes in {k} programs"
                      + (" have the wrong effect on hashes" if bad else " give a new hash to exactly the functions that reach them; renamed parameters to none")}, indent=1))
    return 0 if not bad and n else 1


if __name__ == "__main__":
    sys.exit(main())
