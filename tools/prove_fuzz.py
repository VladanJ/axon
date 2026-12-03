#!/usr/bin/env python3
"""Grammar-based prover fuzzer (ToDo R2, v0.68).

Generates small random functions over the SMT fragment, runs the SMT `prove` and the property
tester on each, and reports a violation whenever "proved" meets a property-test counterexample
(so the next R1-class bug is found by a tool, not a reviewer). Counterexamples whose code is
E_DEPTH are excluded: the interpreter's 3000-frame stack limit is a resource bound outside the
semantics (compiled Rust recurses deeper), not a contract failure.

usage: python3 tools/prove_fuzz.py --seed S --count N [--quick] [--timeout T]
exit 1 iff there are violations; the gate runs it with --quick (fixed seed).
"""
import argparse, random, sys, os, json, time

# AXON_ROOT lets the negative control run against another checkout (e.g. a v0.66 git worktree);
# otherwise the fuzzer imports the repo it lives in.
sys.path.insert(0, os.environ.get("AXON_ROOT")
                or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import axon as A  # noqa: E402
import axon_smt as S  # noqa: E402


def s(x): return A.Sym(x)


class Gen:
    """Typed expression generator; every expression is well-typed by construction."""

    def __init__(self, rnd, params, ret, helpers=()):
        self.rnd, self.params, self.ret = rnd, params, ret
        self.n = 0
        # ToDo R5/R17: names of the module's proved Int -> Int helpers (1-3, random contracts);
        # every Int expression position may call one (conditions, short-circuit operands,
        # branches, let values, loop clauses)
        self.helpers = list(helpers)

    def fresh(self, tag):
        self.n += 1
        return f"$g{tag}{self.n}"

    def pick(self, xs):
        return self.rnd.choice(xs)

    def param_of(self, t):
        cands = [n for n, pt in self.params if pt == t]
        return self.pick(cands) if cands else None

    def expr(self, t, d=0, loop_vars=(), fname=None):
        r = self.rnd
        deep = d >= 2
        ints = lambda d2: self.expr("Int", d2, loop_vars, fname)
        bools = lambda d2: self.expr("Bool", d2, loop_vars, fname)
        if t == "Int":
            n = self.param_of("Int")
            xs = self.param_of(("List", "Int"))
            st = self.param_of("Str")
            u = self.param_of("U64")
            base = [0, 1, 2, 3, 7, 100, -1]
            if n:
                base.append(s(n))
            if self.helpers and r.random() < 0.3:  # ToDo R5/R17: a call to a helper
                base.append([s(r.choice(self.helpers)), ints(d + 1)])
            if loop_vars and not deep:
                base.append(s(r.choice(list(loop_vars))))
            if xs:
                base.append(["len", s(xs)])
                if not deep:
                    base += [["get", s(xs), ints(d + 1)], ["len", ["slice", s(xs), 0, ints(d + 1)]]]
            if st:
                base.append(["len", s(st)])
            if u and not deep:
                base.append(["to_int", s(u)])
            if not deep:
                op = r.choice(["fdiv", "quot", "rem", "div", "mod", "+", "-", "*", "neg", "abs"])
                if op == "fdiv":
                    base.append(["fdiv", ints(d + 1), r.choice([ints(d + 1), 0])])
                elif op in ("quot", "rem", "div", "mod"):
                    base.append([op, ints(d + 1), r.choice([ints(d + 1), 0, -1])])
                elif op in ("+", "-", "*"):
                    base.append([op, ints(d + 1), ints(d + 1)])
                elif op == "neg":
                    base.append(["neg", ints(d + 1)])
                else:
                    base.append(["abs", ints(d + 1)])
                base.append(["if", bools(d + 1), ints(d + 1), ints(d + 1)])
                v = self.fresh("v")
                base.append(["let", s(v), ints(d + 1), ints(d + 1)])
            return r.choice(base)
        if t == "Bool":
            if deep:
                return r.choice([True, False])
            cands = []
            for ct in ("Int", "Str", "Float", "U64"):
                if ct != "Int" and self.param_of(ct) is None:
                    continue
                cands.append([r.choice(["=", "!=", "<", "<=", ">", ">="]),
                              self.expr(ct, d + 1, loop_vars, fname),
                              self.expr(ct, d + 1, loop_vars, fname)])
            f = self.param_of("Float")
            if f:  # the R1 list-of-Float equality shapes
                cands.append(["=", ["list", s(f)], ["list", ["neg", s(f)]]])
                cands.append(["=", ["list", ["-", s(f), s(f)]], ["list", ["-", s(f), s(f)]]])
            xs = self.param_of(("List", "Int"))
            if xs:
                cands.append(["=", ["len", s(xs)], ints(d + 1)])
            cands.append(["not", bools(d + 1)])
            cands.append(["and", bools(d + 1), bools(d + 1)])
            cands.append(["or", bools(d + 1), bools(d + 1)])
            return r.choice(cands)
        if t == "Str":
            n = self.param_of("Str")
            base = ["", "a", "ab", "x"]
            if n and not deep:
                base += [s(n), ["+", s(n), self.expr("Str", d + 1)]]
            return r.choice(base)
        if t == "Float":
            n = self.param_of("Float")
            base = [0.0, 1.0, 0.5]
            if n and not deep:
                base += [s(n), ["-", s(n), s(n)], ["neg", s(n)],
                         ["fdiv", s(n), r.choice([s(n), 0.0])]]
            if not deep:
                base.append(["to_float", ints(d + 1)])
            return r.choice(base)
        if t == "U64":
            n = self.param_of("U64")
            base = [A.U64(0), A.U64(1), A.U64(2)]
            if n and not deep:
                base += [s(n), ["+", s(n), A.U64(1)], ["*", s(n), s(n)]]
            if not deep:
                base.append(["to_u64", ints(d + 1)])
            return r.choice(base)
        if t == ("List", "Int"):
            n = self.param_of(("List", "Int"))
            if n:
                base = [s(n)]
                if not deep:
                    base += [["slice", s(n), 0, ints(d + 1)],
                             ["cons", ints(d + 1), s(n)],
                             ["push", s(n), ints(d + 1)]]
                return r.choice(base)
            return ["nil", s("Int")]
        raise AssertionError(t)


    def clean_int(self, d=0, loop_vars=()):
        """An Int expression without partial operations (the SMT's checked parts stay clean)."""
        r = self.rnd
        n = self.param_of("Int")
        base = [0, 1, 2, 3]
        if n:
            base.append(s(n))
        if loop_vars:
            base.append(s(r.choice(list(loop_vars))))
        if d < 2:
            base.append([r.choice(["+", "-", "*"]), self.clean_int(d + 1, loop_vars),
                         self.clean_int(d + 1, loop_vars)])
            base.append(["if", self.clean_bool(d + 1, loop_vars), self.clean_int(d + 1, loop_vars),
                         self.clean_int(d + 1, loop_vars)])
        return r.choice(base)

    def clean_bool(self, d=0, loop_vars=()):
        r = self.rnd
        if d >= 2:
            return r.choice([True, False])
        n = self.param_of("Int")
        xs = self.param_of(("List", "Int"))
        cands = []
        if n:
            cands += [["<", s(n), self.clean_int(d + 1, loop_vars)], [">=", s(n), 0]]
        if xs:
            cands.append(["=", ["len", s(xs)], 0])
        cands += [True, False, ["not", self.clean_bool(d + 1, loop_vars)]]
        return r.choice(cands)

    # ---- whole-function shapes ----

    def int_body(self, fname):
        """An Int body: plain, recursive (structural over List<Int> or Int), or a loop."""
        kind = self.rnd.random()
        xs = self.param_of(("List", "Int"))
        ni = self.param_of("Int")
        if kind < 0.2 and xs:
            return self.rec_body(fname, xs, list_based=True)
        if kind < 0.38 and ni:
            return self.rec_body(fname, ni, list_based=False)
        if kind < 0.62:
            return self.loop_body()
        return self.expr("Int", 0, (), fname)

    def rec_body(self, fname, dec_param, list_based):
        if list_based:
            dec_arg = ["slice", s(dec_param), 1, ["len", s(dec_param)]]
            cond = ["=", ["len", s(dec_param)], 0]
        else:
            dec_arg = ["-", s(dec_param), 1]
            cond = ["=", s(dec_param), 0]
        rec = [s(fname)]
        for n, t in self.params:  # in parameter order (ToDo R17: the decrease argument went first)
            if n == dec_param:
                rec.append(dec_arg)
            elif t == "Int" and self.rnd.random() < 0.6:  # extra arguments: the R1 `rec_arg` class
                rec.append(self.rnd.choice([s(n), ["fdiv", s(n), 0], ["quot", s(n), 0]]))
            else:
                rec.append(s(n))
        # the step IS the recursive call: no arithmetic on its result, so no overflow obligations
        # distract from the attack — the partial operation sits in an extra ARGUMENT only
        return ["if", cond, self.clean_int(0, ()), rec]

    def loop_body(self):
        """A loop; sometimes with a `with` binding (the R1 with_div class) and a `let` in front."""
        i = self.fresh("i")
        n = self.param_of("Int")
        bound = s(n) if n else 10
        invs = self.rnd.sample([[">=", s(i), 0], ["<=", s(i), bound]], self.rnd.randint(1, 2))
        nxt = ["+", s(i), self.rnd.choice([1, 2])]
        if self.helpers and self.rnd.random() < 0.3:  # ToDo R17: a call inside the loop body
            nxt = ["+", s(i), ["abs", [s(self.rnd.choice(self.helpers)), s(i)]]]
        plain_nxt = nxt  # the `result` clause cannot see a `with` binding
        clauses = [["vars", [s(i), s("Int"), self.rnd.choice([0, 1])]], ["invariant"] + invs,
                   ["decreases", ["-", bound, s(i)]],
                   ["until", ["not", ["<", s(i), bound]]], ["next", nxt]]
        if self.helpers and self.rnd.random() < 0.2:  # ToDo R17: a call in the loop condition
            clauses[3] = ["until", ["not", ["<", [s(self.rnd.choice(self.helpers)), s(i)], bound]]]
        if self.rnd.random() < 0.5:
            d = self.fresh("d")
            wx = self.rnd.choice([["fdiv", 100, ["-", s(i), s(i)]],
                                  ["fdiv", 100, ["-", bound, bound]]])
            clauses.append(["with", [s(d), wx]])
            nxt = ["if", [">", s(d), 0], nxt, nxt]
            clauses[-2] = ["next", nxt]
        clauses.append(["result", self.rnd.choice([s(i), plain_nxt])])
        body = ["loop"] + clauses
        if self.rnd.random() < 0.4:  # the R1 let_before_loop class
            k = self.fresh("k")
            v = self.rnd.choice([["fdiv", 100, bound], ["quot", 100, bound]])
            body = ["let", s(k), v, body]
        return body

    def cond_loops_body(self):
        """Both branches are loops, condition contains a partial op (the R1 cond_loops class)."""
        i, j = self.fresh("i"), self.fresh("j")
        n = self.param_of("Int")
        bound = s(n) if n else 10
        cond = [">", self.rnd.choice([["fdiv", 100, bound], ["quot", 100, bound]]), -1]

        def branch(v):
            return ["loop", ["vars", [s(v), s("Int"), 0]], ["invariant", [">=", s(v), 0]],
                    ["decreases", ["-", bound, s(v)]], ["until", ["not", ["<", s(v), bound]]],
                    ["next", ["+", s(v), 1]], ["result", s(v)]]
        return ["if", cond, branch(i), branch(j)]  # ToDo R17: the return was missing until v0.78


def attack_template(rnd, params):
    """One of the six R1 shapes verbatim (parameter names adjusted) — the v0.66 backend falsely
    proved every one, so these are the negative control's guaranteed finds; later reviews added
    the guarded-call (v0.76), self-call-under-&& and argument-overflow (v0.78) shapes. Returns
    (ret, body, op, e, requires, helper, source) or None when the parameters do not fit; `helper`
    is "restate"/"exact_free" when the template needs that kind of helper `g`."""
    xs = next((n for n, t in params if t == ("List", "Int")), None)
    ni = next((n for n, t in params if t == "Int"), None)
    fl = next((n for n, t in params if t == "Float"), None)
    fits = []
    if xs and ni:
        fits.append(0)  # rec_arg
    if ni:
        fits += [1, 2, 3]  # with_div, let_before_loop, cond_loops
        fits += [6, 7]  # guarded_call, if_call (review of v0.75: callee contracts assumed unguarded)
        fits += [8, 9]  # R14: self-call under &&; F15: a call whose argument can overflow
    if fl:
        fits += [4, 5]  # list_zero, nan_list2
    if not fits:
        return None
    kind = rnd.choice(fits)
    if kind == 6:  # guarded_call: g(n) runs only when n is in g's domain; the else-branch is wrong
        body = ["if", ["and", [">=", s(ni), -100], ["<=", s(ni), 100], ["=", ["g", s(ni)], s(ni)]],
                0, s(ni)]
        return "Int", body, ">=", 0, [], "restate", "template guarded_call"
    if kind == 7:  # if_call: the call is in one branch of a value-level `if` inside a `let`
        body = ["let", s("$t"), ["if", ["and", [">=", s(ni), -100], ["<=", s(ni), 100]],
                                 ["-", ["g", s(ni)], s(ni)], s(ni)], s("$t")]
        return "Int", body, ">=", 0, [], "restate", "template if_call"
    if kind == 8:  # R14: the self-call runs only under `&&`; the contract is random
        args = [["-", s(ni), 1] if n == ni else s(n) for n, _ in params]
        body = ["if", ["=", s(ni), 0], 0,
                ["if", ["and", [">=", s(ni), 2], [">=", ["f"] + args, 0]], 1, 0]]
        op, e = rnd.choice([(">=", 0), (">=", 1), ("<=", 1), ("=", 0), ("<", 1)])
        return "Int", body, op, e, [[">=", s(ni), 0], ["<", s(ni), 1000]], None, "template self_call_and"
    if kind == 9:  # F15: g's exact contract must not discharge the overflow check of n + 1
        return "Int", ["g", ["+", s(ni), 1]], "=", s("result"), [], "exact_free", "template arg_overflow_call"
    if kind == 0:  # rec_arg: the extra argument is poisoned, the step is the bare call
        args = [["slice", s(xs), 1, ["len", s(xs)]] if n == xs else ["fdiv", s(ni), 0] if n == ni
                else s(n) for n, _ in params]  # in parameter order (R17: was fixed to (xs, ni))
        body = ["if", ["=", ["len", s(xs)], 0], 0, ["f"] + args]
        return "Int", body, "=", s("result"), [], None, "template rec_arg"
    if kind == 1:  # with_div
        i = "$i"
        body = ["loop", ["vars", [s(i), s("Int"), 0]],
                ["invariant", ["<=", 0, s(i)], ["<=", s(i), s(ni)]],
                ["decreases", ["-", s(ni), s(i)]],
                ["until", ["not", ["<", s(i), s(ni)]]],
                ["with", [s("$d"), ["fdiv", s(ni), ["-", s(i), s(i)]]]],
                ["next", ["if", [">", s("$d"), 0], ["+", s(i), 1], ["+", s(i), 1]]],
                ["result", s(i)]]
        return "Int", body, "=", s("result"), [[">=", s(ni), 0], ["<", s(ni), 1000]], None, "template with_div"
    if kind == 2:  # let_before_loop
        i = "$i"
        body = ["let", s("$k"), ["fdiv", 100, s(ni)],
                ["loop", ["vars", [s(i), s("Int"), 0]],
                 ["invariant", ["<=", 0, s(i)], ["<=", s(i), s(ni)]],
                 ["decreases", ["-", s(ni), s(i)]],
                 ["until", ["not", ["<", s(i), s(ni)]]],
                 ["next", ["if", [">", s("$k"), 0], ["+", s(i), 1], ["+", s(i), 1]]],
                 ["result", s(i)]]]
        return "Int", body, "=", s("result"), [[">=", s(ni), 0], ["<", s(ni), 1000]], None, "template let_before_loop"
    if kind == 3:  # cond_loops

        def branch(v):
            return ["loop", ["vars", [s(v), s("Int"), 0]],
                    ["invariant", ["<=", 0, s(v)], ["<=", s(v), s(ni)]],
                    ["decreases", ["-", s(ni), s(v)]],
                    ["until", ["not", ["<", s(v), s(ni)]]],
                    ["next", ["+", s(v), 1]], ["result", s(v)]]
        body = ["if", [">", ["fdiv", 100, s(ni)], -1], branch("$i"), branch("$j")]
        return "Int", body, "=", s("result"), [[">=", s(ni), 0], ["<", s(ni), 1000]], None, "template cond_loops"
    if kind == 4:  # list_zero: [x] == [neg(x)] holds for x = 0.0 in Python, `!result` is false
        body = ["=", ["list", s(fl)], ["list", ["neg", s(fl)]]]
        return "Bool", body, "=", ["not", s("result")], [["=", s(fl), 0.0]], None, "template list_zero"
    # nan_list2: [x-x] == [x-x] is false for x = inf in Python (two distinct NaNs), `result` is false
    body = ["=", ["list", ["-", s(fl), s(fl)]], ["list", ["-", s(fl), s(fl)]]]
    return "Bool", body, "=", s("result"), [["=", s(fl), s(fl)]], None, "template nan_list2"



def render_form(x, head=False):
    """Print one core form as source text (the reviewer's reproducers loaded from .axs text).
    The generator writes heads and string literals as plain Python strings: a plain string is a
    head (operator, function) in head position and a string literal anywhere else (ToDo R17:
    until v0.78 literals were printed bare and became unbound names; so were `True`/`False`,
    `!=` and `(u64 N)`, which core does not have — 59% of all generated functions were invalid)."""
    if isinstance(x, list):
        if len(x) == 3 and x[0] == "!=":
            x = ["not", ["=", x[1], x[2]]]
        return "(" + " ".join(render_form(v, i == 0) for i, v in enumerate(x)) + ")"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, A.U64):
        return f"{int(x)}u64"
    if isinstance(x, A.Str) or (isinstance(x, str) and not isinstance(x, A.Sym) and not head):
        return json.dumps(str(x))
    return str(x)


def gen_fn(rnd, idx):
    """One random well-typed function with a random (usually wrong) contract."""
    ret = rnd.choice(["Int", "Int", "Int", "Int", "Bool", "Bool", "U64", "Float", "Str", "Str"])
    params = []
    pool = ["Int", "Int", ("List", "Int"), "Int", "Str", "Float", "U64", "Int"]
    for k in range(rnd.randint(1, 3)):
        params.append((chr(ord("a") + k), rnd.choice(pool)))
    # ToDo R17: 1-3 proved helpers with random contract strength. A helper whose ensures
    # restates its requires leaks the callee's domain into the caller if a call's contract is
    # assumed where the call does not run (the v0.75 review), an exact contract on an argument
    # that can overflow is the F15 shape, a weaker or absent ensures leaves the result open.
    helpers = [rand_helper(rnd, "g" if k == 0 else f"g{k + 1}")
               for k in range(rnd.randint(1, 3))] if rnd.random() < 0.4 else []
    fname = "f"
    tpl = attack_template(rnd, params)
    source = "grammar"
    if tpl is not None and rnd.random() < 0.22:
        ret, body, op, e, requires, need, source = tpl
        if need == "restate":  # templates 6/7 rely on g(x) == x and the restated domain
            helpers = [{"name": "g", "bound": 100, "c": 0, "kind": "restate"}] + helpers[1:]
        elif need == "exact_free":  # template 9: g(x) == x without requires
            helpers = [{"name": "g", "bound": None, "c": 0, "kind": "exact"}] + helpers[1:]
    else:
        g = Gen(rnd, params, ret, [h["name"] for h in helpers])
        body, op, e, requires = gen_random(rnd, ret, params, g, fname)
    forms = [[s("module"), s("fuzz")]]

    def core_t(t):  # the core spelling of a type: (List Int), not a Python tuple
        return [s("List"), s("Int")] if t == ("List", "Int") else s(t)
    pclause = [s("params")] + [[s(pn), core_t(pt)] for pn, pt in params]
    forms.append([s("fn"), s(fname), pclause, [s("returns"), s(ret)],
                  [s("requires")] + requires, [s("ensures"), [op, s("result"), e]],
                  [s("body"), body]])
    for h in helpers:  # ToDo R5/R17: helpers with true contracts, proved before `f`
        forms.append(helper_form(h))
    src = "\n".join(render_form(f) for f in forms)
    return src, params, ret, source


def rand_helper(rnd, name):
    bound = rnd.choice([10, 100, 1000, None])
    return {"name": name, "bound": bound, "c": rnd.choice([0, 1, 2]) if bound else 0,
            "kind": rnd.choice(["exact", "weaker", "restate", "none"] if bound else
                               ["exact", "weaker", "none"])}


def helper_form(h):
    """`fn NAME(x: Int) -> Int requires -B <= x <= B ensures ... { x + c }` with a TRUE contract:
    exact (result == x + c), weaker (result >= x), restate (exact plus the requires again) or
    none (no ensures: proved = total)."""
    x, b, c = s("x"), h["bound"], h["c"]
    req = [[">=", x, -b], ["<=", x, b]] if b else []
    body = ["+", x, c] if c else x
    ens = {"exact": [["=", s("result"), body]], "weaker": [[">=", s("result"), x]],
           "restate": [["=", s("result"), body]] + req, "none": []}[h["kind"]]
    return [s("fn"), s(h["name"]), [s("params"), [x, s("Int")]], [s("returns"), s("Int")],
            [s("requires")] + req, [s("ensures")] + ens, [s("body"), body]]


def gen_random(rnd, ret, params, g, fname):
    """The grammar-generated (non-template) branch of gen_fn."""
    attacker, dec = False, None
    if ret == "Bool" and rnd.random() < 0.35 and g.param_of("Float"):
        f = g.param_of("Float")
        body = rnd.choice([["=", ["list", s(f)], ["list", ["neg", s(f)]]],
                           ["=", ["list", ["-", s(f), s(f)]], ["list", ["-", s(f), s(f)]]]])
        attacker = True
        shape2 = body[1][1] == ["-", s(f), s(f)]
        op, e = ("=", s("result")) if shape2 else ("=", ["not", s("result")])
    elif ret == "Int" and rnd.random() < 0.55:
        kind = rnd.random()
        xs = g.param_of(("List", "Int"))
        ni = g.param_of("Int")
        if kind < 0.22 and xs:
            body = g.rec_body(fname, xs, list_based=True)
            dec = (xs, "list")
        elif kind < 0.4 and ni:
            body = g.rec_body(fname, ni, list_based=False)
            dec = (ni, "int")
        elif kind < 0.78:
            body = g.loop_body()
        else:
            body = g.cond_loops_body()
        attacker = True
        op, e = "=", s("result")
    else:
        body = g.expr(ret, 0, (), fname)
        op = rnd.choice(["=", "!=", "<", "<=", ">", ">="])
        e = body if rnd.random() < 0.15 else g.expr(ret, 0, (), fname)
    if attacker and rnd.random() < 0.4:
        op = rnd.choice(["=", "!=", "<", "<=", ">", ">="])
        e = g.expr(ret, 0, (), fname)
    if ret == "Bool" and op not in ("=", "!="):  # Bool has no order (ToDo R17)
        op = rnd.choice(["=", "!="])
    requires = []
    if attacker and rnd.random() < 0.9:
        # bound ONLY the decrease parameter (when it is an Int): requires referencing the other
        # arguments would be substituted with the poisoned recursive-call argument and the SMT
        # would legitimately catch it — the R1 rec_arg class needs the poison unseen
        if dec is not None and dec[1] == "int":
            requires += [[">=", s(dec[0]), 0], ["<", s(dec[0]), 1000]]
        else:
            ni = g.param_of("Int")
            if ni:
                requires += [[">=", s(ni), 0], ["<", s(ni), 1000]]
    elif rnd.random() < 0.25:
        ni = g.param_of("Int")
        xs = g.param_of(("List", "Int"))
        f = g.param_of("Float")
        if ni:
            requires.append(rnd.choice([[">=", s(ni), 0], ["<", s(ni), 1000],
                                        [">", ["fdiv", 100, s(ni)], -1]]))
        elif xs:
            requires.append([">=", ["len", s(xs)], 0])
        elif f:
            requires.append(["=", s(f), s(f)])
    return body, op, e, requires


def _symify(x):
    """Core forms need Sym heads; the generator builds them with plain strings for brevity."""
    if isinstance(x, list):
        out = [_symify(v) for v in x]
        if out and isinstance(out[0], str) and not isinstance(out[0], A.Sym):
            out[0] = s(out[0])
        return out
    return x



def _why(invalid, err):
    import re
    msg = re.sub(r"'[^']*'|\d+", "_", str(err.get("message", "")))[:70]
    k = f"{err.get('code')}: {msg}"
    invalid[k] = invalid.get(k, 0) + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--timeout", type=int, default=5)
    a = ap.parse_args()
    if a.count is None:
        a.count = 500 if a.quick else 20000
    rnd = random.Random(a.seed)
    counts = {"generated": 0, "invalid": 0, "proved": 0, "refuted": 0, "unknown": 0,
              "violations": 0, "errors": 0}
    violations, errors, t0 = [], [], time.time()
    invalid = {}  # ToDo R17: why generated functions were discarded (code: message stem -> count)
    by_source = {}  # violations per generator source (a named attack template, or the grammar)
    for i in range(a.count):
        src, params, ret, source = gen_fn(rnd, i)
        try:
            mod = A.load(src)
            ck = A.Checker(mod)
            ck.check()
            if ck.errors:
                counts["invalid"] += 1
                _why(invalid, ck.errors[0])
                continue
        except A.AxError as e:
            counts["invalid"] += 1
            _why(invalid, e.d)
            continue
        counts["generated"] += 1
        fn = mod.fns["f"]
        proved, skip = set(), False
        for hn in sorted(n for n in mod.fns if n != "f"):  # ToDo R5/R17: helpers first
            try:
                gst, gcx = S.z3_prove(mod.fns[hn], mod, timeout=a.timeout)
            except Exception as e:
                counts["errors"] += 1
                skip = True
                break
            if gst == "proved":
                proved.add(hn)
        if skip:
            continue
        try:
            st, cex = S.z3_prove(fn, mod, timeout=a.timeout, proved=proved)
        except Exception as e:  # a crash is a finding (G12), not a violation
            counts["errors"] += 1
            if len(errors) < 5:
                errors.append({"idx": i, "error": f"{type(e).__name__}: {e}",
                               "body": str(fn.body)[:300], "ensures": str(fn.ensures[0])[:200]})
            continue
        counts[st] += 1
        if st != "proved":
            continue
        bad = None
        for seed in (0, 1):
            r = A._prop_test(mod, fn, 40, seed)
            if r["status"] == "counterexample":
                err = r.get("error") or {}
                code = err.get("code") if isinstance(err, dict) else None
                # E_DEPTH is the interpreter's 3000-frame stack limit, a resource bound outside
                # the semantics (compiled Rust recurses deeper); the oracle is semantic soundness
                if code == "E_DEPTH":
                    continue
                bad = r.get("input")
                break
        if bad is not None:
            counts["violations"] += 1
            by_source[source] = by_source.get(source, 0) + 1
            violations.append({"idx": i, "source": source, "params": [(n, A.tstr(t)) for n, t in params],
                               "ret": A.tstr(ret), "input": bad, "body": str(fn.body)[:400]})
    counts["secs"] = round(time.time() - t0, 1)
    print(json.dumps({"summary": f"{'FAIL' if violations else 'OK'}: {counts['violations']} violations "
                                 f"over {counts['generated']} checked functions "
                                 f"({counts['proved']} proved, {counts['refuted']} refuted, "
                                 f"{counts['unknown']} unknown, {counts['invalid']} invalid, "
                                 f"{counts['errors']} errors), seed={a.seed}",
                      "ok": not violations, "counts": counts,
                      "invalid_share": round(counts["invalid"] / max(1, a.count), 3),
                      "invalid_reasons": dict(sorted(invalid.items(), key=lambda kv: -kv[1])[:15]),
                      "violations_by_source": by_source,
                      "violations": violations[:20], "errors": errors}, indent=2))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
