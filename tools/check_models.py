#!/usr/bin/env python3
"""v0.112: `model`: does the search see every state, and does it say so only then?

1. Random transition systems (tables) as Axon programs. A search written here, over the tables, says what is reachable, what is wrong and how long the shortest
   way to it is; `test` has to agree, and with --cargo the compiled tests.
2. Fixed cases: errors on the way, limits, kinds of states, mistakes in the declaration, `diff`, `verify`, `mutate`, `evidence`, modules.

    python3 tools/check_models.py [--n 60] [--seed 0] [--cargo]
"""
import argparse, json, os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
AXON = os.path.join(ROOT, "axon.py")
FAILED, COUNT = [], [0]


def expect(name, ok, got=""):
    COUNT[0] += 1
    if not ok: FAILED.append(f"{name}: {str(got)[:400]}")


def axon(*args, cwd=None, env=None):
    p = subprocess.run([sys.executable, AXON, *args], capture_output=True, text=True, cwd=cwd, env={**os.environ, **(env or {})})
    try: return json.loads(p.stdout)
    except ValueError: return {"text": p.stdout, "stderr": p.stderr[-500:]}


def system(r):
    n = r.randint(1, 14)
    pick = lambda most: sorted({r.randrange(n) for _ in range(r.randint(0, most))})
    return {"n": n, "init": [r.randrange(n) for _ in range(r.randint(1, 3))], "next": [[pick(r.choice([1, 2, 3])) for _ in range(n)] for _ in range(r.randint(1, 3))],
            "bad": [pick(1) if r.random() < 0.4 else [] for _ in range(r.randint(0, 2))], "goal": pick(3) if r.random() < 0.5 else None,
            "ends": r.choice([None, list(range(n)), list(range(n)), pick(4)]), "limit": r.choice([None, None, None, r.randint(1, n)])}


def answer(m):
    """(status, number of states or None, length of the shortest trace or None), by layers and sets instead of a queue."""
    follow = lambda s: [t for f in m["next"] for t in f[s]]
    layers, seen = [set(m["init"])], set(m["init"])
    while layers[-1]:
        layers.append({t for s in layers[-1] for t in follow(s)} - seen); seen |= layers[-1]
    if m["limit"] and len(seen) > max(m["limit"], len(set(m["init"]))): return "limit", None, None
    wrong = [d for d, layer in enumerate(layers) if any(s in b for b in m["bad"] for s in layer)]
    # a state is looked at when it is found, its followers when it is its turn: a dead end in layer d is seen while layer d + 1 is being found
    stuck = [d for d, layer in enumerate(layers) if any(not follow(s) and s not in (m["ends"] or ()) for s in layer)]
    if wrong or stuck: return "failed", None, ({min(wrong)} if wrong else set()) | ({min(stuck)} if stuck else set())
    if m["goal"] is not None and not seen & set(m["goal"]): return "failed", len(seen), None
    return "passed", len(seen), None


def program(systems, r):
    out = ["module t"]
    for k, m in enumerate(systems):
        kind = r.choice(["int", "record", "pair", "text"])
        ty, st, num = {"int": ("Int", str, "s"), "record": (f"P{k}", lambda i: f"P{k}(at: {i}, odd: {str(i % 2 == 1).lower()})", "s.at"),
                       "pair": ("(Int, List<Int>)", lambda i: f"({i // 3}, [{i % 3}])", "(s.0 * 3 + s.1[0])"), "text": ("Str", lambda i: '"' + "a" * i + '"', "s.len()")}[kind]
        if kind == "record": out.append(f"type P{k} {{ at: Int, odd: Bool }}")
        row = lambda xs: "[" + ", ".join(map(st, xs)) + "]"
        for j, f in enumerate(m["next"]):
            out.append(f"fn n{k}_{j}(s: {ty}) -> List<{ty}> {{ match {num} {{ " + ", ".join(f"{i} => {row(x)}" for i, x in enumerate(f)) + ", _ => [] } }")
        among = lambda xs: "(" + " || ".join(f"{num} == {i}" for i in xs) + ")" if xs else "false"
        out += [f"model m{k} {{", f"  init {row(m['init'])}"] + [f"  next n{k}_{j}" for j in range(len(m["next"]))] + [f"  always |s| !{among(b)}" for b in m["bad"]]
        if m["goal"] is not None: out.append(f"  reaches |s| {among(m['goal'])}")
        if m["ends"] is not None: out.append(f"  ends |s| {among(m['ends'])}")
        if m["limit"]: out.append(f"  limit {m['limit']}")
        out.append("}")
    return "\n".join(out) + "\n"


def cargo(d, src):
    axon("rust", src, os.path.join(d, "c"))
    p = subprocess.run(["cargo", "test", "-q", "--lib"], cwd=os.path.join(d, "c"), capture_output=True, text=True, env={**os.environ, "CARGO_TARGET_DIR": os.path.join(d, "target")})
    text = p.stdout + p.stderr
    if "error[" in text or "could not compile" in text: return None, text
    return set(re.findall(r"^    axon_tests::t_(\w+)$", text, re.M)), text


def random_systems(n, seed, rust):
    kinds = {}
    with tempfile.TemporaryDirectory() as d:
        def batch(b):
            r = random.Random(f"{seed}/{b}"); ms = [system(r) for _ in range(12)]
            src = os.path.join(d, f"t{b}.axs"); open(src, "w").write(program(ms, r))
            res = {t["test"]: t for t in axon("test", src, "--full").get("unit_tests", [])}
            os.mkdir(os.path.join(d, str(b))); return b, ms, res, cargo(os.path.join(d, str(b)), src) if rust and b < 6 else None
        with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool: batches = list(pool.map(batch, range(n)))
        for b, ms, res, compiled in batches:
            for k, m in enumerate(ms):
                want, states, way = answer(m); got = res.get(f"m{k}", {}); size = got.get("model", {}); name = f"random system {seed}/{b}/{k}"
                kinds[want] = kinds.get(want, 0) + 1
                if want == "limit":  # cut off: it may have met a mistake before, but it must not claim everything
                    expect(name, got.get("status") in ("passed", "failed", "incomplete") and size.get("complete") is False and size["states"] <= max(m["limit"], len(set(m["init"]))), got); continue
                expect(name, got.get("status") == want and (states is None or size.get("states") == states) and (way is None or len(got.get("trace", ())) - 1 in way)
                       and (want != "passed" or size.get("complete") is True), (want, states, way, got, m))
                for a, z in zip(got.get("trace", ()), got.get("trace", ())[1:]):  # every step of the trace is one of the system
                    expect(name + " trace", z.partition(":")[0] in {f"n{k}_{j}" for j in range(len(m["next"]))}, got)
            if compiled:
                bad, text = compiled
                expect(f"compiled systems {seed}/{b}", bad == {t for t, x in res.items() if x["status"] != "passed"}, (bad, {t for t, x in res.items() if x["status"] != "passed"}, text[-300:]))
    for want in ("passed", "failed", "limit"): expect(f"random systems with the answer '{want}'", kinds.get(want, 0) > n / 2, kinds)


COUNTER = """module c
type S { n: Int, up: Bool }
fn up(s: S) -> List<S> { if s.n < TOP { [S(n: s.n + 1, up: true)] } else { [] } }
fn down(s: S) -> List<S> { if s.n > 0 { [S(n: s.n - 1, up: false)] } else { [] } }
fn small(s: S) -> Bool { s.n <= 5 }
"""
MODEL = "model m { init [S(n: 0, up: false)]; next up; next down; always small }\n"


def one(src, *args, cmd="test", d=None, env=None):
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(d or t, "c.axs"); open(p, "w").write(src)
        return axon(cmd, p, *args, env=env)


def fixed(rust):
    c = COUNTER.replace("TOP", "5"); r = one(c + MODEL)
    expect("every state", r.get("ok") and r.get("models") == [{"model": "m", "status": "passed", "searched": "every reachable state: 10 states, 18 steps, depth 6"}], r)
    expect("summary", "1/1 models hold" in r.get("summary", ""), r)
    r = one(COUNTER.replace("TOP", "6") + MODEL)["failed_tests"][0]
    expect("shortest trace", r["trace"][-1] == "up: (S 6 true)" and len(r["trace"]) == 7 and r["why"] == "`always small` does not hold in the last state" and r["path"] == "test:m" and r["line"] == 6, r)
    r = one(COUNTER.replace("TOP", "200000").replace("s.n <= 5", "s.n >= 0") + MODEL.replace("always small", "always small; limit 50"))
    expect("a limit is not every state", r.get("ok") and r["models"][0]["searched"].startswith("not every state, stopped at the limit: 50 states"), r)
    r = one(COUNTER.replace("TOP", "200000").replace("s.n <= 5", "s.n >= 0") + MODEL.replace("always small", "always small; reaches |s| s.n == 60; limit 50"))
    expect("reaches beyond the limit is open", not r.get("ok") and r["summary"].startswith("INCOMPLETE") and r["failed_tests"][0]["status"] == "incomplete", r)
    import axon_model  # no limit in the model: the search gives up at its own, and has not passed
    import axon as A
    for what, change in (("states", ("LIMIT", 40)), ("seconds", ("SECONDS", 0.05))):
        old = getattr(axon_model, change[0]); setattr(axon_model, *change)
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "c.axs"); open(p, "w").write(COUNTER.replace("TOP", "200000").replace("s.n <= 5", "s.n >= 0") + MODEL)
            mod = A.load_file(p); A.Checker(mod).check(); got = [axon_model.run_model(mod, n, e) for n, e, _ in mod.tests][0]
        setattr(axon_model, change[0], old)
        expect(f"too many {what}", got["status"] == "incomplete" and not got["model"]["complete"] and "fix" in got, got)
    old, axon_model.SECONDS = axon_model.SECONDS, 0.2  # a step that never ends
    mod = A.load("module t\nfn spin(n: Int) -> List<Int> { var on = true\n while on { on = n < 9 }\n [n] }\nmodel m { init [1]; next spin }\n", surface=True)
    A.Checker(mod).check(); got = [axon_model.run_model(mod, n, e) for n, e, _ in mod.tests][0]; axon_model.SECONDS = old
    expect("a step that never ends", got["status"] == "incomplete" and not got["model"]["complete"], got)
    # errors on the way are found with the way to them
    r = one(c.replace("fn up(s: S) -> List<S> {", "fn up(s: S) -> List<S> requires s.n < 3 {") + MODEL)["failed_tests"][0]
    expect("a broken contract has a trace", r["status"] == "error" and r["error"]["code"] == "E_REQUIRES" and r["trace"][-1] == "up: (S 3 true)" and "`up` stops" in r["why"], r)
    r = one(COUNTER.replace("TOP", "9").replace("up: Bool }", "up: Bool } invariant n <= 7") + MODEL.replace("always small", ""))["failed_tests"][0]
    expect("a broken invariant of a type has a trace", r["status"] == "error" and r["error"]["code"] == "E_TYPE_INVARIANT" and r["trace"][-1] == "up: (S 7 true)", r)
    r = one(c.replace("{ s.n <= 5 }", "{ ?? }") + MODEL)
    expect("a hole is incomplete", r["summary"].startswith("INCOMPLETE") and r["failed_tests"][0]["status"] == "incomplete", r)
    r = one(c + "model m { init [S(n: 0, up: false)]; next up; always small }\n")["failed_tests"][0]
    expect("a dead end", "stuck" in r["why"] and not r["model"]["complete"] and "ends" in r["fix"] and r["trace"][-1] == "up: (S 5 true)", r)
    r = one(c + "model m { init [S(n: 0, up: false)]; next up; ends |s| s.n == 5 }\n"); expect("an allowed end", r.get("ok"), r)
    r = one(c + "model m { init [S(n: 0, up: false)]; next up; ends |s| s.n == 5; reaches |s| s.n == 7 }\n"); expect("reaches is not reached", "no reachable state" in r["failed_tests"][0]["why"], r)
    # kinds of states
    for what, init, nxt, count in (("Float 0.0 and -0.0", "[0.0, -0.0]", "|x| [x]", 2), ("tuples", "[(1, true)]", "|p| [(p.1 && p.0 == 1, p.0)].map(|(b, i)| (i, !b))", 2), ("lists", "[[1, 2, 3]]", "|xs| [xs.slice(1, 3).push(xs[0])]", 3),
                                   ("texts", '["ab"]', "|t| [t.reverse()]", 2), ("options", "[Some(1), None]", "|o| [o, None]", 2), ("U64", "[250u64]", "|u| [(u + 1u64) % 256u64]", 256), ("doubled initial states", "[1, 1, 1]", "|x| [x]", 1)):
        r = one(f"module t\nmodel m {{\n  init {init}\n  next {nxt}\n}}\n"); expect(f"states: {what}", f"state: {count} state" in json.dumps(r.get("models")), r)
    # mistakes in the declaration
    for what, m, code, text in (
            ("no next", "model m { init [1] }", "E_FORM", "no `next`"), ("no init", "model m { next |x| [x] }", "E_FORM", "no `init`"), ("two ends", "model m { init [1]; next |x| [x]; ends |x| true; ends |x| false }", "E_FORM", "one `ends`"),
            ("unknown clause", "model m { init [1]; next |x| [x]; never |x| false }", "E_SYNTAX", "always"), ("init is no list", "model m { init 1; next |x| [x] }", "E_TYPE", "list of the states"), ("init of unknown type", "model m { init []; next |x| [x] }", "E_TYPE", "list of the states"),
            ("next is no list", "model m { init [1]; next |x| x + 1 }", "E_TYPE", "List"), ("always is no Bool", "model m { init [1]; next |x| [x]; always |x| x }", "E_TYPE", "Bool"), ("an expression", "model m { init [1]; next |x| [x]; always 1 == 1 }", "E_TYPE", "|s|"),
            ("wrong state", "fn f(s: Str) -> Bool { true }\nmodel m { init [1]; next |x| [x]; always f }", "E_TYPE", "Str"), ("effects", "fn f(s: Int) -> List<Int> effects random { [random_int(1, 2)] }\nmodel m { init [1]; next f }", "E_EFFECT", "random"),
            ("limit", "model m { init [1]; next |x| [x]; limit 0 }", "E_FORM", "limit"), ("two on a line", "model m { init [1] next |x| [x] }", "E_SYNTAX", ""), ("not closed", "model m {\n init [1]\n next |x| [x]\n", "E_SYNTAX", "")):
        r = one("module t\n" + m + "\n", cmd="check"); es = r.get("errors", [])
        expect(f"mistake: {what}", len(es) == 1 and es[0]["code"] == code and text in json.dumps(es[0]) and "line" in es[0], es)
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "c.ax"); open(p, "w").write("(module c) (test m (model :init (list 1) :next (lambda (x) (list (- 3 x))))) (test n (and true (model :init (list 1) :next (lambda (x) (list x)))))")
        es = axon("check", p).get("errors", []); expect("core: a model inside an expression", [e["code"] for e in es] == ["E_FORM"] and "item of its own" in es[0]["message"], es)
        open(p, "w").write("(module c) (test m (model :init (list 1) :next (lambda (x) (list (- 3 x)))))"); r = axon("test", p); expect("core form", "2 states" in json.dumps(r.get("models")), r)
    r = one("module t\nfn model(model: Int) -> Int requires model < 9 && model > 0 { let next = model + 1\n next }\nfn ends(init: Int) -> Int { init }\ntest a: model(1) == 2 && ends(3) == 3\n"); expect("`model`, `next` and `ends` stay names", r.get("ok"), r)
    # the other commands
    text = one(c + MODEL, cmd="render").get("text", ""); expect("render", "model m {\n  init [S(n=0, up=false)]\n  next up\n  next down\n  always small\n}" in text, text[-300:])
    r = one(c + MODEL, cmd="evidence"); expect("evidence", "1/1 models hold" in r["summary"] and "every reachable state" in r["models"][0]["searched"], r)
    h = one(c, cmd="check").get("functions"); expect("a model changes no hash", h == one(c + MODEL, cmd="check").get("functions") and h, h)
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "c.axs"); open(p, "w").write(c + MODEL); r1 = axon("verify", p); r2 = axon("verify", p)
        open(p, "w").write(c.replace("s.n < 5", "s.n < 6") + MODEL); r3 = axon("verify", p); r4 = axon("verify", p)
        expect("verify", r1.get("ok") and r2.get("ok") and not r3.get("ok") and not r4.get("ok"), (r1, r2, r3, r4))
        old, new = os.path.join(t, "old.axs"), os.path.join(t, "new.axs")
        open(old, "w").write(c + MODEL); open(new, "w").write(c + MODEL.replace("always small", "always |s| true")); r = axon("diff", old, new)
        expect("diff shows a changed model", "always" in json.dumps(r) and "small" in json.dumps(r) and '"m"' in json.dumps(r), r)
        open(new, "w").write(c); r = axon("diff", old, new); expect("diff shows a removed model", '"removed"' in json.dumps(r) and '"m"' in json.dumps(r), r)
        open(os.path.join(t, "lib.axs"), "w").write("module lib\n" + c.split("\n", 1)[1].replace("fn ", "pub fn ") + MODEL)
        open(p, "w").write("module c\nimport lib\nmodel far { init [lib.S(n: 0, up: true)]; next lib.up; next |s| lib.down(s); always lib.small }\n"); r = axon("test", p)
        expect("models over imported functions", r.get("ok") and "11 states, 19 steps" in json.dumps(r), r)
    r = one(c + "model m { init [S(n: 0, up: false)]; next up; next down; always small; reaches |s| s.n == 5 }\n", cmd="mutate"); r0 = one(c, cmd="mutate"); expect("mutate: a model kills mutants", r.get("killed", 0) >= r0.get("killed", 99) + 5, (r0, r))
    if rust:
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "c.axs"); top = COUNTER.replace("TOP", "6")
            open(p, "w").write(top + MODEL + "model ok { init [S(n: 0, up: false)]; next up; next down }\nmodel cut { init [S(n: 0, up: false)]; next up; next down; limit 4 }\nmodel open { init [S(n: 0, up: false)]; next up; next down; reaches |s| s.n == 6; limit 4 }\n"
                               "model zero { init [0.0, -0.0]; next |x| [x]; limit 2 }\nmodel dead { init [1]; next |x| if x == 1 { [2] } else { [] } }\ntest plain: small(S(n: 1, up: true))\n")
            bad, text = cargo(t, p); expect("compiled models", bad == {"m", "open", "dead"}, (bad, text[-600:]))
            res = {x["test"] for x in axon("test", p, "--full")["unit_tests"] if x["status"] != "passed"}; expect("the interpreter agrees", res == {"m", "open", "dead"}, res)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=30); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--cargo", action="store_true"); a = ap.parse_args()
    random_systems(a.n, a.seed, a.cargo); fixed(a.cargo)
    print(json.dumps({"ok": not FAILED, "summary": f"{'FAIL' if FAILED else 'OK'}: {COUNT[0] - len(FAILED)}/{COUNT[0]} checks of models", "failures": FAILED[:10]}, indent=1))
    return 1 if FAILED else 0


if __name__ == "__main__": sys.exit(main())
