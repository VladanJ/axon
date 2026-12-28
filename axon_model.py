"""Search every state that a small model can reach (v0.112).

    model lights {                          (test lights (model :init (list (Lights ...))
      init [Lights(red: true, cars: 0)]                         :next switch :next arrive
      next switch                                               :always safe
      next arrive                                               :ends off))
      always safe
    }

The search is breadth first, so the way to a mistake is as short as possible. The answer never claims more than was looked at: "every reachable state" only
if the search came to its end.
"""
import time
from collections import deque

import axon as A

LIMIT = 100_000    # states, if the model gives no `limit`
SECONDS = 60.0     # then the search gives up: incomplete, never passed
SHOWN = 24         # steps of a trace that are printed

KINDS = ("init", "next", "always", "reaches", "ends", "limit")


def is_model(e): return isinstance(e, list) and bool(e) and e[0] == "model" and isinstance(e[0], A.Sym)


def clauses(e, path="?"):
    """[(kind, expression, position)] of `(model :kind EXPR ...)`."""
    out = []
    for i in range(1, len(e), 2):
        k = str(e[i])[1:] if A.is_kw(e[i]) else None
        if k not in KINDS or i + 1 >= len(e):
            raise A.AxError("E_FORM", "(model :init STATES :next F ... [:always P ...] [:reaches P ...] [:ends P] [:limit N])", f"{path}/{i}")
        out.append((k, e[i + 1], i + 1))
    for k in ("init", "ends", "limit"):
        if sum(c[0] == k for c in out) > 1: raise A.AxError("E_FORM", f"a model has one `{k}`", path, fix="join them: `ends |s| a(s) || b(s)`" if k == "ends" else None)
    for k, why in (("init", "`init [STATE, ...]`: the states it starts in"), ("next", "`next F`: a function from a state to the list of the states that can follow")):
        if not any(c[0] == k for c in out): raise A.AxError("E_FORM", f"the model has no `{k}`", path, fix=f"add {why}")
    for k, x, i in out:
        if k == "limit" and not (type(x) is int and 0 < x <= 10_000_000): raise A.AxError("E_FORM", "`limit` is a number of states, 1 to 10000000", f"{path}/{i}")
    return out


def label(x, k, n):
    """How a trace names a function of the model: by its name, or `next 2` for the second one if it is a lambda."""
    return str(x) if isinstance(x, A.Sym) else f"{k} {n}"


def clause(k, n):
    """How a message names a clause: `always safe`, `always 2`."""
    return f"`{n}`" if n.startswith(k + " ") else f"`{k} {n}`"


def key(v):
    """Equal keys: the same state. Numbers of different types never stand in the same place of two states."""
    if isinstance(v, A.Con): return (v.ctor, *map(key, v.fields))
    if isinstance(v, A.Rope): v = v._flatten()
    if isinstance(v, list): return tuple(map(key, v))
    return repr(v) if isinstance(v, float) else v  # 0.0 and -0.0 are equal and behave differently; nan is one state


def search(it, e, path):
    """{"status": passed | failed | error | incomplete, "model": {states, steps, depth, complete}, ...} of a model."""
    fs = {k: [] for k in KINDS}
    for k, x, i in clauses(e, path): fs[k].append((label(x, k, len(fs[k]) + 1), x, f"{path}/{i}"))
    limit = fs["limit"][0][1] if fs["limit"] else LIMIT
    value = {k: [(n, it.ev(x, {}, p), p) for n, x, p in fs[k]] for k in ("next", "always", "reaches", "ends")}
    states, came, depth, seen, todo, steps = [], [], [], {}, deque(), 0
    missing = {n for n, _, _ in value["reaches"]}
    start = time.time()

    def result(status, complete=False, **more):
        return {"status": status, "model": {"states": len(states), "steps": steps, "depth": max(depth, default=0), "complete": complete}, **more}

    def trace(i):
        out = []
        while i is not None: out.append(f"{came[i][1]}: {A.vshow(states[i], 40)}"); i = came[i][0]
        out.reverse()
        return out if len(out) <= SHOWN else out[:4] + [f"... {len(out) - SHOWN} more"] + out[4 - SHOWN:]

    def add(s, parent, by):
        """The report of a mistake in a state that is seen for the first time, or None."""
        k = key(s)
        if k in seen: return None
        i = seen[k] = len(states)
        states.append(s); came.append((parent, by)); depth.append(0 if parent is None else depth[parent] + 1); todo.append(i)
        for n, f, p in value["always"]:
            if not run(f, i, n, p): return result("failed", why=f"{clause('always', n)} does not hold in the last state", trace=trace(i))
        for n, f, p in value["reaches"]:
            if n in missing and run(f, i, n, p): missing.discard(n)
        return None

    class Broken(Exception): pass

    def run(f, i, n, p):
        try: return it.apply(f, [states[i]], p)
        except A.AxError as err: raise Broken(result("error", why=f"`{n}` stops with an error in the last state", trace=trace(i), error=err.d))

    def full():
        return len(states) >= limit

    try:
        for s in it.ev(fs["init"][0][1], {}, fs["init"][0][2]):
            bad = add(s, None, "init")
            if bad: return bad
        if not states: return result("failed", why="`init` is empty: there is nothing to look at")
        while todo:
            if time.time() - start > SECONDS or A._FIRED[0]:
                return result("incomplete", why=f"stopped after {SECONDS:g} s", fix=f"make the state smaller, or write `limit {max(100, len(states) // 200 * 100)}` if a search that stops there is enough")
            i, followers = todo.popleft(), 0
            for n, f, p in value["next"]:
                for s in run(f, i, n, p):
                    followers += 1; steps += 1
                    if full() and key(s) not in seen:
                        if not fs["limit"]:
                            return result("incomplete", why=f"more than {LIMIT} states", fix="make the state smaller, or write `limit N` if a search that stops there is enough")
                        todo.appendleft(i)  # not finished
                        if missing: return result("incomplete", why=f"{clause('reaches', sorted(missing)[0])}: not found in the first {limit} states", fix="raise `limit`, or make the state smaller")
                        return result("passed")
                    bad = add(s, i, n)
                    if bad: return bad
            if not followers and not any(run(f, i, n, p) for n, f, p in value["ends"]):
                return result("failed", why="the last state is stuck: no `next` leads out of it", trace=trace(i),
                              fix="if the model may stop here, say so: `ends |s| ...`" if not value["ends"] else None)
    except Broken as b: return b.args[0]
    except A._Slow:
        return result("incomplete", why=f"stopped after {SECONDS:g} s", fix="a function of the model may not end; or make the state smaller")
    if missing: return result("failed", True, why=f"{clause('reaches', sorted(missing)[0])}: no reachable state is like this")
    return result("passed", True)


def report(r):
    """A finished model in one entry, for `test` and `evidence`."""
    return {"model": r["test"], "status": r["status"], **({"searched": said(r["model"])} if r["status"] == "passed" else {})}


def render(name, e, rx):
    return [f"model {name} {{"] + [f"  {k} {rx(x)}" for k, x, _ in clauses(e)] + ["}"]


def said(m):
    """What a finished search may claim."""
    size = f"{m['states']} state{'s' * (m['states'] != 1)}, {m['steps']} step{'s' * (m['steps'] != 1)}, depth {m['depth']}"
    return ("every reachable state: " if m["complete"] else "not every state, stopped at the limit: ") + size


def run_model(mod, name, e):
    """The report entry of a model, in the form of a unit test's."""
    import signal
    import axon_world
    old = signal.signal(signal.SIGALRM, A._alarm)
    A.arm(SECONDS + 1)
    try: r = search(A.Interp(mod, world=axon_world.Calm()), e, f"test:{name}")
    finally: A.disarm(); signal.signal(signal.SIGALRM, old)
    if r.get("error", {}).get("code") == "E_HOLE": r["status"] = "incomplete"
    return {"test": name, **{k: v for k, v in r.items() if v is not None}}
