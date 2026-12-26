#!/usr/bin/env python3
"""Translate small Python functions to Axon, and keep a translation only if the tests of the Python function pass in Axon.

This makes training data for a language that nobody has written yet. The types come from running the Python code on its tests. What has no direct
counterpart (dicts, classes, sorting by a key, ...) is refused, not imitated: the data should show the code that one would write in Axon.

Python code from a dataset only runs if it passes an allow-list of syntax and names (no imports, no attributes with `_`, no files), with limits on time and memory.
"""
import ast, copy, json, os, re, sys, tempfile, time

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class No(Exception): """This cannot be translated; the text says why."""


# ------------------------------------------------------------------ running Python, and the types that show

SAFE = {n: getattr(__builtins__, n) if hasattr(__builtins__, n) else __builtins__[n] for n in
        "abs all any bool chr enumerate filter float int isinstance len list map max min ord range reversed round sorted str sum tuple zip ValueError TypeError IndexError Exception".split()}
NODES = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.While, ast.If, ast.Raise, ast.Expr, ast.Pass,
         ast.Break, ast.Continue, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Lambda, ast.IfExp, ast.ListComp, ast.GeneratorExp, ast.comprehension, ast.Compare, ast.Call, ast.keyword,
         ast.JoinedStr, ast.FormattedValue, ast.Constant, ast.Attribute, ast.Subscript, ast.Name, ast.List, ast.Tuple, ast.Slice, ast.expr_context, ast.boolop, ast.operator, ast.unaryop, ast.cmpop)


def check(tree):
    for n in ast.walk(tree):
        if not isinstance(n, NODES): raise No(f"python: {type(n).__name__}")
        if isinstance(n, ast.Attribute) and (n.attr.startswith("_") or n.attr in ("format", "format_map")): raise No("python: attribute")
        if isinstance(n, ast.Name) and n.id.startswith("__"): raise No("python: name")


def typ(v):
    if v is None: return "None"
    if isinstance(v, bool): return "Bool"
    if isinstance(v, int):
        if not -2**63 <= v < 2**63: raise No("a number beyond Int")
        return "Int"
    if isinstance(v, float): return "Float"
    if isinstance(v, str): return "Str"
    if isinstance(v, (list, range)):
        t = "?"
        for x in v[:200]: t = join(t, typ(x))
        return ("L", t)
    if isinstance(v, tuple): return ("T", *map(typ, v))
    raise No(f"a value of type {type(v).__name__}")


def join(a, b):
    if a == b or b == "?": return a
    if a == "?": return b
    if "None" in (a, b):
        t = b if a == "None" else a
        return t if isinstance(t, tuple) and t[0] == "O" else ("O", t)
    if isinstance(a, tuple) and a[0] == "O": return ("O", join(a[1], b[1] if isinstance(b, tuple) and b[0] == "O" else b))
    if isinstance(b, tuple) and b[0] == "O": return join(b, a)
    if {a, b} == {"Int", "Float"}: return "Float"
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and len(a) == len(b): return (a[0], *(join(x, y) for x, y in zip(a[1:], b[1:])))
    raise No("a variable with values of different types")


def show_type(t):
    if isinstance(t, str):
        if t in ("?", "None"): raise No("an unknown type")
        return t
    if t[0] == "L": return f"List<{show_type(t[1])}>"
    if t[0] == "O": return f"Option<{show_type(t[1])}>"
    if len(t) < 3: raise No("a tuple of fewer than two values")
    return "(" + ", ".join(map(show_type, t[1:])) + ")"


class TooLong(Exception): pass


def observe(tree, name, tests, budget=200000):
    """Run the function on the tests: ([(args, result)] where it is right, {function: {variable: type}}, {function: result type})."""
    env = {"__builtins__": SAFE}
    exec(compile(tree, "<sol>", "exec"), env)
    if not callable(env.get(name)): raise No("the tested function is missing")
    var, ret, good, left, late = {}, {}, [], [budget], time.monotonic() + 30

    def trace(frame, event, arg):
        if frame.f_code.co_filename != "<sol>": return None
        f = frame.f_code.co_name; left[0] -= 1
        if left[0] < 0 or time.monotonic() > late: raise TooLong()
        if not f.startswith("<"):
            seen = var.setdefault(f, {})
            for k, v in frame.f_locals.items():
                if not k.startswith("."): seen[k] = join(seen.get(k, "?"), typ(v)) if not isinstance(v, (zip, map, filter, enumerate, reversed)) else "?"
            if event == "return": ret[f] = join(ret.get(f, "?"), typ(arg))
        return trace
    for args, want in tests:
        a = copy.deepcopy(args)
        sys.settrace(trace)
        try: got = env[name](*a)
        except (ValueError, TypeError, IndexError, ZeroDivisionError, RecursionError, AttributeError, OverflowError, NameError): got = No
        finally: sys.settrace(None)
        if got is not No and same(got, want): good.append((args, got))
    return good, var, ret


def same(a, b):
    if isinstance(a, bool) != isinstance(b, bool): return False
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= 1e-9 * max(1, abs(a), abs(b))
    if isinstance(a, (list, tuple)): return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(same, a, b))
    return type(a) is type(b) and a == b


# ------------------------------------------------------------------ expressions

RESERVED = set("""break continue decreases doc domain effects else ensures exists fn for forall if in invariant let match module requires return test type var while
true false true_ result""".split())  # as a variable
NO_FN = RESERVED | set("""and cat code codes concat cons div do fail field last len list loop max min mod not or pop print push range set shl show shr slice to_float to_int to_u64 unit abs all any
chars contains count ends_with filter find fold is_none is_some join lower map parse_int position reverse sort split starts_with str_from_code sum to_str trim unwrap_or upper""".split())
ATOM, UNARY, MUL, ADD, CMP, AND, OR, LOW = 9, 8, 7, 6, 5, 3, 2, 0
HELPERS = {
    "power": "fn power(base: Int, exponent: Int) -> Int\nrequires exponent >= 0\n{\n    var out = 1\n    for i in 0..exponent { out *= base }\n    out\n}",
    "replace_all": "fn replace_all(s: Str, old: Str, new: Str) -> Str\nrequires old != \"\"\n{ s.split(old).join(new) }",
    "sum_floats": "fn sum_floats(xs: List<Float>) -> Float { xs.fold(0.0, |acc, x| acc + x) }",
    "largest": "fn largest(xs: List<Int>) -> Int\nrequires xs.len() > 0\n{ xs.fold(xs[0], |a, b| max(a, b)) }",
    "smallest": "fn smallest(xs: List<Int>) -> Int\nrequires xs.len() > 0\n{ xs.fold(xs[0], |a, b| min(a, b)) }",
    "largest_float": "fn largest_float(xs: List<Float>) -> Float\nrequires xs.len() > 0\n{ xs.fold(xs[0], |a, b| max(a, b)) }",
    "smallest_float": "fn smallest_float(xs: List<Float>) -> Float\nrequires xs.len() > 0\n{ xs.fold(xs[0], |a, b| min(a, b)) }",
    "zip_lists": "fn zip_lists<A, B>(xs: List<A>, ys: List<B>) -> List<(A, B)> { range(min(xs.len(), ys.len())).map(|i| (xs[i], ys[i])) }",
    "indexed": "fn indexed<T>(xs: List<T>) -> List<(Int, T)> { range(xs.len()).map(|i| (i, xs[i])) }",
    "split_words": "fn split_words(s: Str) -> List<Str> { s.split(\" \").filter(|w| w != \"\") }",
}


def quote(s):
    if any(ord(c) < 32 and c not in "\n\t" for c in s): raise No("a control character")
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def p(x, at): return x[0] if x[2] >= at else f"({x[0]})"


class Fn:
    def __init__(self, prog, node):
        self.prog, self.node, self.types = prog, node, dict(prog.var.get(node.name, {}))
        self.ret, self.name, self.nonneg, self.ro = prog.ret.get(node.name, "?"), {}, set(), {}
        self.under, self.plain_for, self.in_for = 0, False, False
        a = node.args
        if a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or a.defaults or node.decorator_list: raise No("parameters with defaults or stars")
        self.params, taken = [x.arg for x in a.args], set()
        for v in [*self.params, *self.types]: self.fresh(v, taken)

    def fresh(self, v, taken=None):
        if v in self.name: return self.name[v]
        taken = set(self.name.values()) if taken is None else taken
        n = "_" if v == "_" and "_" not in taken else re.sub(r"^_+", "", v) or "k"
        if n[0].isupper(): n = n.lower()
        while n in RESERVED or n in taken or n in self.prog.fns.values() or n in HELPERS: n += "_" if n in RESERVED and not n.endswith("_") else "2"
        self.name[v] = n; taken.add(n); return n

    # ---- types and conversions
    def to(self, x, t):
        """The expression as a value of the type t."""
        code, have, _ = x
        if have == t or t in ("?", None): return x
        if have == "?" or t == "None": raise No("an unknown type")
        if isinstance(t, tuple) and t[0] == "O" and not (isinstance(have, tuple) and have[0] == "O"):
            return ("None", t, ATOM) if have == "None" else (f"Some({self.to(x, t[1])[0]})", t, ATOM)
        if have == "Int" and t == "Float":
            return (code + ".0", t, x[2]) if re.fullmatch(r"-?\d+", code) else (f"to_float({code})", t, ATOM)
        if isinstance(t, tuple) and isinstance(have, tuple) and t[0] == have[0] == "L":
            if have[1] == "?" or code == "[]": return (code, t, x[2])
        if hasattr(x, "items_") and isinstance(t, tuple) and t[0] == x.t[0]:
            ts = t[1:] if t[0] == "T" else [t[1]] * len(x.items_)
            if len(ts) == len(x.items_):
                parts = [self.to(y, u)[0] for y, u in zip(x.items_, ts)]
                return ("(" + ", ".join(parts) + ")" if t[0] == "T" else "[" + ", ".join(parts) + "]", t, ATOM)
        raise No(f"{have} where {t} is needed")

    def num(self, a, b):
        """Two numbers as the same type."""
        t = join(a[1], b[1])
        if t not in ("Int", "Float"): raise No(f"arithmetic on {t}")
        return self.to(a, t), self.to(b, t), t

    def cond(self, e):
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            x = e.operand
            if isinstance(x, (ast.Name, ast.Subscript)):
                c, t, k = self.ex(x)
                if t == "Int": return (f"{p((c, t, k), ADD)} == 0", "Bool", CMP)
                if t == "Str" or isinstance(t, tuple) and t[0] == "L": return (f"{p((c, t, k), ATOM)}.len() == 0", "Bool", CMP)
                if isinstance(t, tuple) and t[0] == "O": return (f"is_none({c})", "Bool", ATOM)
            return ("!" + p(self.cond(x), UNARY), "Bool", UNARY)
        if isinstance(e, ast.BoolOp):
            k = AND if isinstance(e.op, ast.And) else OR
            return ((" && " if k == AND else " || ").join(p(self.cond(v), k + 1 if k == AND else CMP) if not (k == OR and isinstance(v, ast.BoolOp)) else f"({self.cond(v)[0]})"
                                                          for v in e.values), "Bool", k)
        x = self.ex(e); c, t, k = x
        if t == "Bool": return x
        if t == "Int": return (f"{p(x, ADD)} != 0", "Bool", CMP)
        if t == "Str" or isinstance(t, tuple) and t[0] == "L": return (f"{p(x, ATOM)}.len() > 0", "Bool", CMP)
        raise No(f"{t} as a condition")

    def pos(self, e):
        """Is this Int surely not negative? Then `/` and `%` mean the same as in Python."""
        if isinstance(e, ast.Constant): return isinstance(e.value, int) and e.value >= 0
        if isinstance(e, ast.Name): return e.id in self.nonneg
        if isinstance(e, ast.Call): return isinstance(e.func, ast.Name) and e.func.id in ("len", "abs", "ord")
        if isinstance(e, ast.BinOp): return isinstance(e.op, (ast.Add, ast.Mult, ast.FloorDiv, ast.Mod)) and self.pos(e.left) and self.pos(e.right)
        return False

    # ---- expressions: (code, type, how tightly it binds)
    def ex(self, e, want=None):
        f = getattr(self, "x_" + type(e).__name__, None)
        if not f: raise No(f"expression {type(e).__name__}")
        x = f(e, want) if type(e).__name__ in ("List", "IfExp", "Call", "BinOp", "ListComp", "Tuple") else f(e)
        return self.to(x, want) if want is not None else x

    def x_Constant(self, e):
        v = e.value
        if isinstance(v, bool): return ("true" if v else "false", "Bool", ATOM)
        if v is None: return ("None", "None", ATOM)
        if isinstance(v, int): typ(v); return (str(v), "Int", ATOM)
        if isinstance(v, float):
            s = repr(v)
            if not re.fullmatch(r"\d+\.\d+", s): raise No("a float literal")
            return (s, "Float", ATOM)
        if isinstance(v, str): return (quote(v), "Str", ATOM)
        raise No("a constant")

    def x_Name(self, e):
        if e.id in self.ro: return (self.name[e.id], self.ro[e.id], ATOM)
        if e.id not in self.types: raise No(f"the name {e.id}")
        if e.id not in self.name: self.fresh(e.id)
        return (self.name[e.id], self.types[e.id], ATOM)

    def x_List(self, e, want=None):
        t = want[1] if isinstance(want, tuple) and want[0] == "L" else None
        xs = [self.ex(x) for x in e.elts]
        if t is None:
            t = "?"
            for x in xs: t = join(t, x[1])
        return ("[" + ", ".join(self.to(self.ex(y, t if isinstance(y, (ast.List, ast.Tuple)) else None), t)[0] for y in e.elts) + "]", ("L", t), ATOM)

    def x_Tuple(self, e, want=None):
        ts = want[1:] if isinstance(want, tuple) and want[0] == "T" and len(want) == len(e.elts) + 1 else [None] * len(e.elts)
        xs = [self.ex(x, t) for x, t in zip(e.elts, ts)]
        if len(xs) < 2: raise No("a tuple of fewer than two values")
        return ("(" + ", ".join(x[0] for x in xs) + ")", ("T", *(x[1] for x in xs)), ATOM)

    def x_BoolOp(self, e): return self.cond(e)

    def x_UnaryOp(self, e):
        if isinstance(e.op, ast.Not): return self.cond(e)
        x = self.ex(e.operand)
        if not isinstance(e.op, ast.USub) or x[1] not in ("Int", "Float"): raise No("an operator")
        return ("-" + p(x, ATOM), x[1], UNARY)

    def x_IfExp(self, e, want=None):
        a, b = self.ex(e.body, want), self.ex(e.orelse, want)
        t = want or join(a[1], b[1])
        return (f"if {self.cond(e.test)[0]} {{ {self.to(a, t)[0]} }} else {{ {self.to(b, t)[0]} }}", t, LOW)

    def x_BinOp(self, e, want=None):
        op, a, b = e.op, self.ex(e.left), self.ex(e.right)
        lt = lambda t, k: isinstance(t, tuple) and t[0] == k
        if isinstance(op, ast.Add):
            if a[1] == b[1] == "Str": return (f"{p(a, ADD)} + {p(b, MUL)}", "Str", ADD)
            if lt(a[1], "L") and lt(b[1], "L"):
                t = want or join(a[1], b[1])
                return (f"{p(self.ex(e.left, t), ADD)} + {p(self.ex(e.right, t), MUL)}", t, ADD)
        if isinstance(op, ast.Mult) and (a[1] == "Str" or lt(a[1], "L")):
            if b[1] != "Int": raise No("repetition")
            if a[1] == "Str": return (f'range({b[0]}).map(|_| {a[0]}).join("")', "Str", ATOM)
            if isinstance(e.left, ast.List) and len(e.left.elts) == 1:
                t = want if lt(want, "L") else a[1]
                return (f"range({b[0]}).map(|_| {self.ex(e.left.elts[0], t[1])[0]})", t, ATOM)
            raise No("repetition")
        if isinstance(op, ast.Div):
            a, b = self.to(a, "Float"), self.to(b, "Float"); return (f"{p(a, MUL)} / {p(b, UNARY)}", "Float", MUL)
        if isinstance(op, ast.Pow):
            if a[1] == "Int" and b[1] == "Int":
                if isinstance(e.right, ast.Constant) and e.right.value == 2 and a[2] == ATOM and len(a[0]) < 12: return (f"{a[0]} * {a[0]}", "Int", MUL)
                self.prog.need("power"); return (f"power({a[0]}, {b[0]})", "Int", ATOM)
            if a[1] == "Float" and isinstance(e.right, ast.Constant) and e.right.value == 2 and a[2] == ATOM: return (f"{a[0]} * {a[0]}", "Float", MUL)
            raise No("a power")
        a, b, t = self.num(a, b)
        for o, s, k in ((ast.Add, "+", ADD), (ast.Sub, "-", ADD), (ast.Mult, "*", MUL)):
            if isinstance(op, o): return (f"{p(a, k)} {s} {p(b, k + 1)}", t, k)
        if t == "Int" and isinstance(op, (ast.FloorDiv, ast.Mod)):
            s, f = ("/", "div") if isinstance(op, ast.FloorDiv) else ("%", "mod")
            if self.pos(e.left) and self.pos(e.right): return (f"{p(a, MUL)} {s} {p(b, UNARY)}", t, MUL)
            return (f"{f}({a[0]}, {b[0]})", t, ATOM)
        for o, s in ((ast.BitAnd, "&"), (ast.BitOr, "|"), (ast.BitXor, "^"), (ast.LShift, "<<"), (ast.RShift, ">>")):
            if isinstance(op, o) and t == "Int": return (f"({p(a, ATOM)} {s} {p(b, ATOM)})", t, ATOM)
        raise No(f"operator {type(op).__name__} on {t}")

    def x_Compare(self, e):
        out, left = [], e.left
        for op, right in zip(e.ops, e.comparators): out.append(self.compare(left, op, right)); left = right
        return out[0] if len(out) == 1 else (" && ".join(p(x, CMP) for x in out), "Bool", AND)

    def compare(self, l, op, r):
        if isinstance(op, (ast.In, ast.NotIn)):
            neg = isinstance(op, ast.NotIn)
            if isinstance(r, ast.Tuple): r = ast.List(elts=r.elts, ctx=r.ctx)
            b = self.ex(r)
            a = self.ex(l, b[1][1]) if isinstance(b[1], tuple) and b[1][0] == "L" else self.ex(l, "Str")
            if b[1] != "Str" and b[1][0] != "L": raise No("in")
            c = f"{p(b, ATOM)}.contains({a[0]})"
            return ("!" + c, "Bool", UNARY) if neg else (c, "Bool", ATOM)
        if isinstance(r, ast.Constant) and r.value is None:
            a = self.ex(l)
            if not (isinstance(a[1], tuple) and a[1][0] == "O"): raise No("comparison with None")
            return (f"is_{'none' if isinstance(op, (ast.Is, ast.Eq)) else 'some'}({a[0]})", "Bool", ATOM)
        sym = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}.get(type(op))
        if not sym: raise No("is")
        if sym in ("==", "!=") and isinstance(l, ast.BinOp) and isinstance(l.op, ast.Mod) and isinstance(r, ast.Constant) and r.value == 0:  # the sign does not matter for zero
            a, b, t = self.num(self.ex(l.left), self.ex(l.right))
            if t == "Int": return (f"{p(a, MUL)} % {p(b, UNARY)} {sym} 0", "Bool", CMP)
        a, b = self.ex(l), self.ex(r); t = join(a[1], b[1])
        if sym not in ("==", "!=") and t not in ("Int", "Float", "Str"): raise No(f"order of {t}")
        if t == "Bool" and isinstance(r, ast.Constant): return a if r.value == (sym == "==") else ("!" + p(a, UNARY), "Bool", UNARY)
        a, b = self.ex(l, t), self.ex(r, t)
        return (f"{p(a, ADD)} {sym} {p(b, ADD)}", "Bool", CMP)

    def x_JoinedStr(self, e):
        parts = []
        for v in e.values:
            if isinstance(v, ast.Constant): parts.append(quote(v.value)); continue
            if v.format_spec or v.conversion != -1: raise No("a format")
            parts.append(p(self.text(self.ex(v.value)), MUL))
        return (" + ".join(parts) or '""', "Str", ADD if len(parts) > 1 else ATOM)

    def text(self, x):
        if x[1] == "Str": return x
        if x[1] != "Int": raise No(f"{x[1]} as text")
        return (f"to_str({x[0]})", "Str", ATOM)

    def x_Attribute(self, e): raise No("an attribute")

    def x_Subscript(self, e):
        a, i = self.ex(e.value), e.slice
        obj = p(a, ATOM); t = a[1]
        if not (t == "Str" or isinstance(t, tuple) and t[0] in "LT"): raise No("an index into something else")
        n = lambda k: f"{obj}.len() - {k}"
        if isinstance(t, tuple) and t[0] == "T":
            if not (isinstance(i, ast.Constant) and isinstance(i.value, int) and 0 <= i.value < len(t) - 1): raise No("an index into a tuple")
            return (f"{obj}.{i.value}", t[1 + i.value], ATOM)
        neg = lambda x: x.operand.value if isinstance(x, ast.UnaryOp) and isinstance(x.op, ast.USub) and isinstance(x.operand, ast.Constant) and isinstance(x.operand.value, int) else None
        if isinstance(i, ast.Slice):
            if i.step is not None:
                if i.lower is None and i.upper is None and neg(i.step) == 1: return (f"{obj}.reverse()", t, ATOM)
                raise No("a slice with a step")
            if i.lower is None and i.upper is None: return a
            if not isinstance(e.value, ast.Name) and (neg(i.lower) or neg(i.upper)): raise No("a negative index into an expression")
            side = lambda x: "" if x is None else n(neg(x)) if neg(x) else p(self.ex(x, "Int"), ADD)
            return (f"{obj}[{side(i.lower)}..{side(i.upper)}]", t, ATOM)
        if neg(i) and not isinstance(e.value, ast.Name): raise No("a negative index into an expression")
        return (f"{obj}[{n(neg(i)) if neg(i) else self.ex(i, 'Int')[0]}]", "Str" if t == "Str" else t[1], ATOM)

    # ---- comprehensions
    def bind(self, target, t):
        """The variables of a comprehension: their pattern in Axon, and what to undo later."""
        old = dict(self.ro), dict(self.name), set(self.nonneg)
        def one(x, t):
            if isinstance(x, ast.Name):
                self.name.pop(x.id, None) if x.id in self.types else None
                base, taken = x.id, set(old[1].values()) | set(self.name.values())
                self.name.pop(x.id, None); n = self.fresh(x.id, set(self.name.values()) | (taken if base in old[1] else set())); self.ro[x.id] = t; return n
            if isinstance(x, ast.Tuple) and isinstance(t, tuple) and t[0] == "T" and len(t) == len(x.elts) + 1: return "(" + ", ".join(map(one, x.elts, t[1:])) + ")"
            raise No("a target")
        return one(target, t), old

    def seq(self, e):
        """What a loop runs over: (code, type of the elements)."""
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "range":
            a = [self.ex(x, "Int")[0] for x in e.args]
            if len(a) < 3: return f"range({', '.join(a)})", "Int"
            k = e.args[2]
            if isinstance(k, ast.UnaryOp) and isinstance(k.operand, ast.Constant) and k.operand.value == 1:
                lo, hi = e.args[1], e.args[0]
                plus = lambda x: str(x.value + 1) if isinstance(x, ast.Constant) else "0" if isinstance(x, ast.UnaryOp) and isinstance(x.operand, ast.Constant) and x.operand.value == 1 \
                    else self.ex(x.left)[0] if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Sub) and isinstance(x.right, ast.Constant) and x.right.value == 1 else p(self.ex(x), ADD) + " + 1"
                return f"range({plus(lo)}, {plus(hi)}).reverse()", "Int"
            if isinstance(k, ast.Constant) and k.value > 1:
                z = f"i % {k.value} == 0" if a[0] == "0" else f"(i - {a[0]}) % {k.value} == 0"
                v = self.fresh("step"); return f"range({a[0]}, {a[1]}).filter(|{v}| {re.sub(chr(92) + 'bi' + chr(92) + 'b', v, z)})", "Int"
            raise No("a range")
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "enumerate" and len(e.args) == 1:
            c, t = self.seq(e.args[0])
            if self.in_for: return f"{c}.enumerate()", ("T", "Int", t)
            self.prog.need("indexed"); return f"indexed({c})", ("T", "Int", t)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "zip" and len(e.args) == 2:
            (a, t), (b, u) = map(self.seq, e.args); self.prog.need("zip_lists"); return f"zip_lists({a}, {b})", ("T", t, u)
        if isinstance(e, ast.GeneratorExp): x = self.comp(e)
        else: x = self.ex(e if not isinstance(e, ast.Tuple) else ast.List(elts=e.elts, ctx=e.ctx))
        if x[1] == "Str": return p(x, ATOM) + ("" if self.plain_for else ".chars()"), "Str"
        if isinstance(x[1], tuple) and x[1][0] == "L" and x[1][1] != "?": return p(x, ATOM), x[1][1]
        raise No("a loop over something else")

    def comp(self, e, ending=None, want=None):
        """[elt for x in xs if c] as xs.filter(..).map(..); `ending` = any, all, count takes the element as a condition."""
        if len(e.generators) != 1: raise No("two generators")
        g = e.generators[0]
        code, t = self.seq(g.iter); pat, old = self.bind(g.target, t)
        if isinstance(g.iter, ast.Call) and getattr(g.iter.func, "id", "") == "range" and isinstance(g.target, ast.Name): self.nonneg.add(g.target.id)
        try:
            cs = [self.cond(c) for c in g.ifs]
            c = " && ".join(p(x, CMP) if len(cs) > 1 else x[0] for x in cs)
            if ending == "count": return (f"{code}.count(|{pat}| {c})", "Int", ATOM)
            if c: code = f"{code}.filter(|{pat}| {c})"
            if ending: return (f"{code}.{ending}(|{pat}| {self.cond(e.elt)[0]})", "Bool", ATOM)
            if isinstance(e.elt, ast.Name) and isinstance(g.target, ast.Name) and e.elt.id == g.target.id: return (code, ("L", t), ATOM)
            x = self.ex(e.elt, want)
            return (f"{code}.map(|{pat}| {x[0]})", ("L", x[1]), ATOM)
        finally: self.ro, self.name, self.nonneg = old

    def x_ListComp(self, e, want=None): return self.comp(e, want=want[1] if isinstance(want, tuple) and want[0] == "L" else None)

    # ---- calls
    def x_Call(self, e, want=None):
        f, a = e.func, e.args
        if any(isinstance(x, ast.Starred) for x in a): raise No("a star")
        kw = {k.arg: k.value for k in e.keywords}
        if isinstance(f, ast.Attribute):
            if kw: raise No("a keyword")
            return self.method(f, a)
        if not isinstance(f, ast.Name): raise No("a call")
        n = f.id
        if n in self.prog.fns and n not in self.types:
            g = self.prog.nodes[n]; ts = [self.prog.var.get(n, {}).get(x.arg, "?") for x in g.args.args]
            if len(ts) != len(a) or kw: raise No("a call with defaults")
            return (f"{self.prog.fns[n]}({', '.join(self.ex(x, t)[0] for x, t in zip(a, ts))})", self.prog.ret.get(n, "?"), ATOM)
        gen = isinstance(a[0], (ast.GeneratorExp, ast.ListComp)) if a else False
        if n == "sorted" and len(a) == 1:
            r = kw.pop("reverse", None)
            if kw or r is not None and not isinstance(r, ast.Constant): raise No("sorting by a key")
            c, t = self.seq(a[0])
            if t not in ("Int", "Str"): raise No(f"sorting {t}")
            return (c + ".sort()" + (".reverse()" if r is not None and r.value else ""), ("L", t), ATOM)
        if kw: raise No("a keyword")
        if n == "len" and len(a) == 1:
            x = self.ex(a[0])
            if x[1] == "Str" or x[1][0] == "L": return (p(x, ATOM) + ".len()", "Int", ATOM)
        if n == "abs":
            x = self.ex(a[0])
            if x[1] in ("Int", "Float"): return (f"abs({x[0]})", x[1], ATOM)
        if n in ("min", "max"):
            if len(a) == 1:
                c, t = self.seq(a[0])
                if t not in ("Int", "Float"): raise No(f"{n} of {t}")
                h = ("smallest" if n == "min" else "largest") + ("_float" if t == "Float" else ""); self.prog.need(h); return (f"{h}({c})", t, ATOM)
            t = "?"
            for x in a: t = join(t, self.ex(x)[1])
            if t not in ("Int", "Float"): raise No(f"{n} of {t}")
            code = self.ex(a[0], t)[0]
            for x in a[1:]: code = f"{n}({code}, {self.ex(x, t)[0]})"
            return (code, t, ATOM)
        if n == "sum" and len(a) == 1:
            if gen and isinstance(a[0].elt, ast.Constant) and a[0].elt.value == 1 and len(a[0].generators) == 1 and a[0].generators[0].ifs: return self.comp(a[0], "count")
            c, t = self.seq(a[0])
            if t == "Int": return (c + ".sum()", "Int", ATOM)
            if t == "Float": self.prog.need("sum_floats"); return (f"sum_floats({c})", "Float", ATOM)
        if n in ("any", "all") and len(a) == 1:
            if gen: return self.comp(a[0], n)
            c, t = self.seq(a[0])
            if t == "Bool": return (f"{c}.{n}(|b| b)", "Bool", ATOM)
        if n in ("list", "reversed", "tuple") and len(a) == 1 and n != "tuple":
            c, t = self.seq(a[0]); return (c + (".reverse()" if n == "reversed" else ""), ("L", t), ATOM)
        if n == "list" and not a: return ("[]", ("L", "?"), ATOM)
        if n == "str" and len(a) == 1: return self.text(self.ex(a[0]))
        if n == "int" and len(a) == 1:
            x = self.ex(a[0])
            if x[1] == "Int": return x
            if x[1] == "Bool": return (f"if {x[0]} {{ 1 }} else {{ 0 }}", "Int", LOW)
            if x[1] == "Str": return (f"unwrap_or({p(x, ATOM)}.parse_int(), 0)", "Int", ATOM)
        if n == "float" and len(a) == 1: return self.ex(a[0], "Float")
        if n == "bool" and len(a) == 1: return self.cond(a[0])
        if n == "ord": return (p(self.ex(a[0], "Str"), ATOM) + ".code()", "Int", ATOM)
        if n == "chr": return (f"str_from_code({self.ex(a[0], 'Int')[0]})", "Str", ATOM)
        if n in ("range", "enumerate", "zip"): c, t = self.seq(e); return (c, ("L", t), ATOM)
        if n in ("map", "filter") and len(a) == 2:
            c, t = self.seq(a[1])
            if isinstance(a[0], ast.Lambda) and len(a[0].args.args) == 1:
                g = ast.ListComp(elt=a[0].body if n == "map" else ast.Name(a[0].args.args[0].arg, ast.Load()), generators=[ast.comprehension(
                    target=ast.Name(a[0].args.args[0].arg, ast.Store()), iter=a[1], ifs=[] if n == "map" else [a[0].body], is_async=0)])
            elif isinstance(a[0], ast.Name) and n == "map":
                g = ast.ListComp(elt=ast.Call(a[0], [ast.Name("x", ast.Load())], []), generators=[ast.comprehension(target=ast.Name("x", ast.Store()), iter=a[1], ifs=[], is_async=0)])
            else: raise No("map")
            return self.comp(g)
        if n == "isinstance" and len(a) == 2 and isinstance(a[1], (ast.Name, ast.Tuple)):
            t = self.ex(a[0])[1]; names = [getattr(x, "id", "") for x in (a[1].elts if isinstance(a[1], ast.Tuple) else [a[1]])]
            mine = {"Int": "int", "Float": "float", "Str": "str", "Bool": "bool"}.get(t, {"L": "list", "T": "tuple"}.get(t[0]) if isinstance(t, tuple) else "")
            return ("true" if mine in names else "false", "Bool", ATOM)
        raise No(f"the function {n}")

    def method(self, f, a):
        x = self.ex(f.value); o, t, m = p(x, ATOM), x[1], f.attr
        s = lambda i: self.ex(a[i], "Str")[0]
        if t == "Str":
            if m in ("lower", "upper") and not a: return (f"{o}.{m}()", "Str", ATOM)
            if m == "strip" and not a: return (f"{o}.trim()", "Str", ATOM)
            if m == "split" and not a: self.prog.need("split_words"); return (f"split_words({x[0]})", ("L", "Str"), ATOM)
            if m == "split" and len(a) == 1: return (f"{o}.split({s(0)})", ("L", "Str"), ATOM)
            if m == "join" and len(a) == 1:
                c, u = self.seq(a[0])
                if u != "Str": raise No("join")
                return (f"{c}.join({x[0]})", "Str", ATOM)
            if m == "replace" and len(a) == 2: self.prog.need("replace_all"); return (f"replace_all({x[0]}, {s(0)}, {s(1)})", "Str", ATOM)
            if m in ("startswith", "endswith") and len(a) == 1: return (f"{o}.{m.replace('with', '_with')}({s(0)})", "Bool", ATOM)
            if m in ("isdigit", "isalpha", "isalnum", "isspace", "isupper", "islower") and not a: return (f"{o}.is_{m[2:]}()", "Bool", ATOM)
            if m == "find" and len(a) == 1: return (f"unwrap_or({o}.find({s(0)}), -1)", "Int", ATOM)
            if m == "count" and len(a) == 1:
                if isinstance(a[0], ast.Constant) and len(a[0].value) != 1: return (f"{o}.split({s(0)}).len() - 1", "Int", ADD)
                return (f"{o}.chars().count(|other| other == {s(0)})", "Int", ATOM)
        if isinstance(t, tuple) and t[0] == "L":
            if m == "copy" and not a: return x
            if m == "count" and len(a) == 1: return (f"{o}.count(|other| other == {p(self.ex(a[0], t[1]), ADD)})", "Int", ATOM)
            if m == "index" and len(a) == 1: return (f"unwrap_or({o}.find({self.ex(a[0], t[1])[0]}), 0)", "Int", ATOM)
        raise No(f"the method {m}")

    # ------------------------------------------------------------------ statements

    def translate(self):
        body = [s for s in self.node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        self.assigned = {}
        for n in ast.walk(self.node):
            for t in ([n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else n.targets if isinstance(n, ast.Assign) else []):
                for x in ast.walk(t):
                    if isinstance(x, ast.Name) and (isinstance(x.ctx, ast.Store) or x is self.root(t)): self.assigned[x.id] = self.assigned.get(x.id, 0) + 1
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) and isinstance(self.root(n.value.func.value), ast.Name):
                x = self.root(n.value.func.value).id; self.assigned[x] = self.assigned.get(x, 0) + 2
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "pop" and isinstance(n.func.value, ast.Name): self.assigned[n.func.value.id] = 2
        loops = {x.id for n in ast.walk(self.node) if isinstance(n, ast.For) for x in ast.walk(n.target) if isinstance(x, ast.Name)}
        if loops & set(self.assigned) or loops & set(self.params): raise No("a loop variable that is assigned")
        self.loops, req = loops, []
        while body and isinstance(body[0], ast.If) and len(body[0].body) == 1 and isinstance(body[0].body[0], ast.Raise) and not body[0].orelse:
            c = self.cond(body.pop(0).test)[0]
            if c == "false": continue
            req.append("requires " + self.negate(c))
        params = [(self.name[v], self.types.get(v, "?")) for v in self.params]
        self.lines, self.declared = [], set(self.params)
        for v in self.params:
            if self.assigned.get(v):
                old = self.name[v]; del self.name[v]; self.name["param " + v] = old
                new = self.fresh(v); self.out(1, f"var {new} = {old}")
        self.block(body, 1, tail=True)
        head = f"fn {self.prog.fns[self.node.name]}({', '.join(f'{n}: {show_type(t)}' for n, t in params)}) -> {show_type(self.ret)}"
        self.head, lines = head, self.lines
        if req: return "\n".join([head, *req, "{", *lines, "}"])
        return f"{head} {{ {lines[0].strip()} }}" if len(lines) == 1 and len(head) + len(lines[0]) < 110 else "\n".join([head + " {", *lines, "}"])

    def negate(self, c):
        m = re.fullmatch(r"([\w.()]+) (<|<=|>|>=|==|!=) ([\w.()\"]+)", c)
        return f"{m[1]} {dict(zip(['<', '<=', '>', '>=', '==', '!='], ['>=', '>', '<=', '<', '!=', '==']))[m[2]]} {m[3]}" if m else f"!({c})"

    def root(self, e):
        while isinstance(e, ast.Subscript): e = e.value
        return e

    def out(self, d, s): self.lines.append("    " * d + s)

    def uses(self, s, v): return any(isinstance(n, ast.Name) and n.id == v for n in ast.walk(s))

    def default(self, t):
        if isinstance(t, tuple): return "[]" if t[0] == "L" else "None" if t[0] == "O" else "(" + ", ".join(map(self.default, t[1:])) + ")"
        return {"Int": "0", "Float": "0.0", "Str": '""', "Bool": "false"}.get(t) or self.bad("an unknown type")

    def bad(self, why): raise No(why)

    def fresh_here(self, v, s, rest):
        """Can `v` be declared by the statement `s`?"""
        return v not in self.declared and not any(self.uses(x, v) for x in ([s.value] if isinstance(s, ast.Assign) else []))

    def hoist(self, body, i, d):
        """Declare what the statement i assigns somewhere inside and later statements of this block read."""
        s = body[i]
        if not isinstance(s, (ast.If, ast.For, ast.While)): return
        for v in sorted(self.assigned, key=lambda v: list(self.types).index(v) if v in self.types else 0):
            if v in self.declared or not self.uses(s, v): continue
            parts = [s.body, s.orelse] + ([[ast.Expr(s.test)]] if not isinstance(s, ast.For) else [])
            inside = sum(any(self.uses(x, v) for x in b) for b in parts)
            first = next((x for b in parts for x in b if self.uses(x, v)), None)
            starts = isinstance(first, ast.Assign) and not self.uses(first.value, v) and any(isinstance(n, ast.Name) and n.id == v for n in ast.walk(first.targets[0]))
            if any(self.uses(x, v) for x in body[i + 1:]) or inside > 1 and not self.each_own(parts, v) or not (starts or isinstance(first, (ast.If, ast.For, ast.While))) or isinstance(s, (ast.For, ast.While)) and not starts:
                self.out(d, f"var {self.name.get(v) or self.fresh(v)}: {show_type(self.types.get(v, '?'))} = {self.default(self.types.get(v, '?'))}"); self.declared.add(v)

    def each_own(self, parts, v):
        for b in parts:
            f = next((x for x in b if self.uses(x, v)), None)
            if f is not None and not (isinstance(f, ast.Assign) and not self.uses(f.value, v)): return False
        return True

    def block(self, body, d, tail=False):
        keep = set(self.declared)
        if not body: self.bad("an empty block")
        for i, s in enumerate(body):
            last = tail and i == len(body) - 1
            self.hoist(body, i, d)
            self.stmt(s, d, last)
            if isinstance(s, (ast.Return, ast.Break, ast.Continue)): break
        else:
            if tail and not self.ends(body[-1]):
                if not (isinstance(self.ret, tuple) and self.ret[0] == "O"): raise No("the end without a result")
                self.out(d, "None")
        self.declared = keep

    def ends(self, s):
        if isinstance(s, ast.Return): return True
        if isinstance(s, ast.If): return bool(s.orelse) and self.ends(s.body[-1]) and self.ends(s.orelse[-1])
        return isinstance(s, ast.While) and isinstance(s.test, ast.Constant) and not any(isinstance(n, ast.Break) for n in ast.walk(s))

    def stmt(self, s, d, tail):
        f = getattr(self, "s_" + type(s).__name__, None)
        if not f: raise No(f"statement {type(s).__name__}")
        f(s, d, tail)

    def s_Pass(self, s, d, tail): pass
    def s_Break(self, s, d, tail): self.out(d, "break")
    def s_Continue(self, s, d, tail): self.out(d, "continue")

    def s_Return(self, s, d, tail):
        x = self.ex(s.value, self.ret) if s.value is not None else self.to(("None", "None", ATOM), self.ret)
        self.out(d, x[0] if tail else "return " + x[0])

    def s_If(self, s, d, tail):
        c = self.cond(s.test)[0]
        if c == "true" or c == "false":
            b = s.body if c == "true" else s.orelse
            for x in b: self.stmt(x, d, False)
            return
        both = tail and self.ends(s)
        short = lambda b: len(b) == 1 and isinstance(b[0], (ast.Return, ast.Break, ast.Continue, ast.Assign, ast.AugAssign, ast.Expr))
        def part(b):
            keep, self.lines, seen = self.lines, [], set(self.declared)
            self.block(b, d + 1, both); r, self.lines, self.declared = self.lines, keep, seen
            return r
        a, b = part(s.body), part(s.orelse) if s.orelse else None
        chain = s.orelse and len(s.orelse) == 1 and isinstance(s.orelse[0], ast.If) and b and b[0].strip().startswith("if ")
        if not a: self.bad("an empty block")
        one = short(s.body) and len(a) == 1 and not chain and (b is None or short(s.orelse) and len(b) == 1)
        line = f"if {c} {{ {a[0].strip()} }}" + (f" else {{ {b[0].strip()} }}" if b else "")
        if one and len(line) + 4 * d < 100: self.out(d, line); return
        self.out(d, f"if {c} {{"); self.lines += a
        if chain: self.lines.append("    " * d + "} else " + b[0].strip()); self.lines += [x[4:] for x in b[1:]]
        else:
            if b: self.out(d, "} else {"); self.lines += b
            self.out(d, "}")

    def s_While(self, s, d, tail):
        if s.orelse: raise No("while ... else")
        self.out(d, f"while {self.cond(s.test)[0]}{self.measure(s.test)} {{"); self.block(s.body, d + 1); self.out(d, "}")

    def measure(self, c):
        """Axon infers a measure from the first comparison only; `i < a && j < b` needs both."""
        if not (isinstance(c, ast.BoolOp) and isinstance(c.op, ast.And)): return ""
        gap = []
        for x in c.values:
            if not (isinstance(x, ast.Compare) and len(x.ops) == 1 and isinstance(x.ops[0], (ast.Lt, ast.Gt)) and self.ex(x.left)[1] == "Int"): continue
            a, b = self.ex(x.left), self.ex(x.comparators[0]); a, b = (b, a) if isinstance(x.ops[0], ast.Lt) else (a, b); gap.append(p(a, ADD) + ("" if b[0] == "0" else " - " + p(b, MUL)))
        return " decreases " + " + ".join(gap) if len(gap) > 1 else ""

    def s_For(self, s, d, tail):
        if s.orelse: raise No("for ... else")
        it, plain = s.iter, isinstance(s.iter, ast.Call) and getattr(s.iter.func, "id", "") == "range" and len(s.iter.args) < 3
        if plain:
            a = [p(self.ex(x, "Int"), ADD) for x in it.args]; z = it.args[-1]; up = isinstance(z, ast.BinOp) and isinstance(z.op, ast.Add) and isinstance(z.right, ast.Constant) and z.right.value == 1
            code, t = f"{a[0] if len(a) == 2 else '0'}..{'=' + p(self.ex(z.left, 'Int'), ADD) if up else a[-1]}", "Int"
        else:
            self.plain_for, self.in_for = isinstance(it, ast.Name), True; code, t = self.seq(it); self.plain_for = self.in_for = False
        if isinstance(it, ast.Name) and any(isinstance(n, ast.Name) and n.id == it.id and self.assigned.get(it.id) for b in s.body for n in ast.walk(b)): raise No("a loop over a list that changes")
        old = dict(self.nonneg and {x: 1 for x in self.nonneg})
        if isinstance(s.target, ast.Name):
            v = s.target.id; self.types[v] = t
            pat = "_" * (self.under == 0) or f"k{self.under}" if v == "_" else self.name.get(v) or self.fresh(v)
            if v == "_": self.name[v] = pat; self.under += 1
            if plain and (len(it.args) == 1 or self.pos(it.args[0])): self.nonneg.add(s.target.id)
        elif isinstance(s.target, ast.Tuple):
            def one(x, t):
                if isinstance(x, ast.Tuple) and t[0] == "T": return "(" + ", ".join(map(one, x.elts, t[1:])) + ")"
                if not isinstance(x, ast.Name): raise No("a target")
                self.types[x.id] = t; return self.name.get(x.id) or self.fresh(x.id)
            pat = one(s.target, t)
        else: raise No("a target")
        n = len(self.lines); self.out(d, f"for {pat} in {code} {{"); self.block(s.body, d + 1); self.out(d, "}")
        if isinstance(s.target, ast.Name) and s.target.id == "_": self.under -= 1; self.name["_"] = "_"
        if len(self.lines) == n + 3 and len(self.lines[n + 1].strip()) + len(self.lines[n]) < 90: self.lines[n:] = [self.lines[n] + " " + self.lines[n + 1].strip() + " }"]
        self.nonneg = set(old)

    def declare(self, v, code, d, t):
        """`let` if nothing changes the variable later, `var` otherwise."""
        n = self.name.get(v) or self.fresh(v); self.declared.add(v)
        kind = "let" if self.assigned.get(v, 0) <= 1 else "var"
        self.out(d, f"{kind} {n}{': ' + show_type(t) if code in ('[]', 'None') or code.startswith('range(0)') else ''} = {code}")

    def s_AnnAssign(self, s, d, tail):
        if s.value is None: return
        self.s_Assign(ast.Assign(targets=[s.target], value=s.value), d, tail)

    def s_Assign(self, s, d, tail):
        if len(s.targets) != 1:
            if not all(isinstance(t, ast.Name) for t in s.targets) or not isinstance(s.value, ast.Constant): raise No("two targets")
            for t in s.targets: self.s_Assign(ast.Assign(targets=[t], value=s.value), d, False)
            return
        t, v = s.targets[0], s.value
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr == "pop" and isinstance(v.func.value, ast.Name) and isinstance(t, ast.Name):
            xs = self.ex(v.func.value)
            if v.args and not (isinstance(v.args[0], ast.Constant) and v.args[0].value == 0): raise No("pop")
            self.assign(t.id, (f"{xs[0]}[0]" if v.args else f"{xs[0]}[{xs[0]}.len() - 1]", xs[1][1], ATOM), d, s)
            self.out(d, f"{xs[0]} = {xs[0]}[1..]" if v.args else f"{xs[0]}.pop()"); return
        if isinstance(t, ast.Name): self.assign(t.id, self.ex(v, self.types.get(t.id, "?")), d, s); return
        if isinstance(t, ast.Subscript): self.put(t, self.ex(v, self.ex(t)[1])[0], d); return
        if isinstance(t, ast.Tuple) and all(isinstance(x, ast.Name) for x in t.elts):
            ts = [self.types.get(x.id, "?") for x in t.elts]; x = self.ex(v, ("T", *ts)); names = [self.name.get(x.id) or self.fresh(x.id) for x in t.elts]
            new = [y.id not in self.declared for y in t.elts]
            if all(new):
                if any("[]" == self.ex(y, u)[0] for y, u in zip(v.elts, ts)) if isinstance(v, ast.Tuple) else False or isinstance(v, ast.Tuple) and not any(self.uses(v, y.id) for y in t.elts):
                    for y, z, u in zip(t.elts, v.elts, ts): self.declare(y.id, self.ex(z, u)[0], d, u)
                    return
                self.declared |= {y.id for y in t.elts}
                self.out(d, f"{'var' if any(self.assigned.get(y.id, 0) > 1 for y in t.elts) else 'let'} ({', '.join(names)}) = {x[0]}"); return
            if any(new): raise No("a target that is partly new")
            self.out(d, f"({', '.join(names)}) = {x[0]}"); return
        if isinstance(t, ast.Tuple) and len(t.elts) == 2 and isinstance(v, ast.Tuple) and all(isinstance(x, ast.Subscript) and isinstance(x.value, ast.Name) for x in t.elts):  # xs[i], xs[j] = xs[j], xs[i]
            ty = self.ex(t.elts[0])[1]; n = self.name.get("saved") or self.fresh("saved")
            if ast.dump(v.elts[1]).replace("Load", "Store") != ast.dump(t.elts[0]): raise No("a target")
            if "saved" in self.declared: raise No("two swaps in one block")
            self.declared.add("saved"); self.out(d, f"let {n} = {self.ex(v.elts[1])[0]}")
            self.put(t.elts[0], self.ex(v.elts[0], ty)[0], d); self.put(t.elts[1], n, d); return
        raise No("a target")

    def assign(self, v, x, d, s):
        if v in self.declared: self.out(d, f"{self.name[v]} = {x[0]}")
        else: self.declare(v, x[0], d, x[1])

    def put(self, t, code, d):
        """xs[i] = code, also for a list in a list."""
        while isinstance(t.value, ast.Subscript):
            inner = self.ex(t.value)[0]
            if self.ex(t.value)[1][0] != "L": raise No("a target")
            code = f"{inner}.set({self.index(t)}, {code})"; t = t.value
        if not isinstance(t.value, ast.Name) or not (isinstance(self.types.get(t.value.id), tuple) and self.types[t.value.id][0] == "L"): raise No("a target")
        self.out(d, f"{self.ex(t.value)[0]}[{self.index(t)}] = {code}")

    def index(self, t):
        x = self.ex(ast.Subscript(value=ast.Name(self.root(t).id, ast.Load()), slice=t.slice, ctx=ast.Load())) if isinstance(t.value, ast.Name) else None
        if x: return x[0][x[0].index("[") + 1:-1]
        if isinstance(t.slice, (ast.Slice, ast.UnaryOp)): raise No("a target")
        return self.ex(t.slice, "Int")[0]

    def s_AugAssign(self, s, d, tail):
        t = s.target; b = ast.BinOp(left=ast.parse(ast.unparse(t), mode="eval").body, op=s.op, right=s.value)
        x = self.ex(b, self.ex(b.left)[1])
        sym = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}.get(type(s.op))
        if isinstance(t, ast.Name):
            if t.id not in self.declared: raise No("a change before the declaration")
            n = self.name[t.id]
            if sym and x[1] in ("Int", "Float", "Str") and not x[0].startswith("range("): self.out(d, f"{n} {sym}= {self.ex(s.value, x[1])[0]}")
            else: self.out(d, f"{n} = {x[0]}")
        elif isinstance(t, ast.Subscript):
            if sym and isinstance(t.value, ast.Name) and x[1] in ("Int", "Float"): self.out(d, f"{self.ex(b.left)[0]} {sym}= {self.ex(s.value, x[1])[0]}")
            else: self.put(t, x[0], d)
        else: raise No("a target")

    def s_Raise(self, s, d, tail): raise No("raise")

    def s_Expr(self, s, d, tail):
        c = s.value
        if isinstance(c, ast.Constant): return
        if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)) or c.keywords: raise No("an expression as a statement")
        m, a, o = c.func.attr, c.args, c.func.value; x = self.ex(o); t = x[1]
        if not (isinstance(t, tuple) and t[0] == "L"): raise No("a method as a statement")
        if m == "append" and len(a) == 1:
            v = self.ex(a[0], t[1])[0]
            if isinstance(o, ast.Name): self.out(d, f"{x[0]}.push({v})")
            else: self.put(o, f"{x[0]}.push({v})", d)
            return
        if not isinstance(o, ast.Name): raise No("a method of an element")
        n = x[0]
        if m == "extend" and len(a) == 1: c, u = self.seq(a[0]); self.out(d, f"{n} = {n} + {c}") if u == t[1] else self.bad("extend"); return
        if m == "pop" and not a: self.out(d, f"{n}.pop()"); return
        if m == "pop" and isinstance(a[0], ast.Constant) and a[0].value == 0: self.out(d, f"{n} = {n}[1..]"); return
        if m == "insert" and isinstance(a[0], ast.Constant) and a[0].value == 0: self.out(d, f"{n} = [{self.ex(a[1], t[1])[0]}] + {n}"); return
        if m == "reverse" and not a: self.out(d, f"{n} = {n}.reverse()"); return
        if m == "sort" and not a and t[1] in ("Int", "Str"): self.out(d, f"{n} = {n}.sort()"); return
        raise No(f"the method {m} as a statement")


class Prog:
    def __init__(self, tree, name, var, ret):
        self.nodes = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.var, self.ret, self.helpers = var, ret, []
        self.fns = {n: self.fn_name(n) for n in self.nodes}
        order, todo = [], [name]
        while todo:
            f = todo.pop(0)
            if f in order: continue
            order.append(f); todo += [n.func.id for n in ast.walk(self.nodes[f]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in self.nodes]
        self.heads, texts = {}, []
        for f in order:
            g = Fn(self, self.nodes[f]); texts.append(g.translate()); self.heads[f] = g.head
            if f == name: self.params = [self.name_type(v, g) for v in g.params]
        self.text = "\n\n".join([HELPERS[h] for h in self.helpers] + texts[1:] + ["pub " + texts[0]]) + "\n"
        self.head, self.result = "pub " + self.heads[name], ret[name]

    def name_type(self, v, g): return self.var[g.node.name][v]

    def fn_name(self, n):
        s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", n).lower().lstrip("_") or "f"
        return s + "_of" if s in NO_FN or s in HELPERS else s

    def need(self, h):
        if h not in self.helpers: self.helpers.append(h)


# ------------------------------------------------------------------ checking in Axon

def to_axon(v, t, A):
    if t == "Float": return float(v)
    if t == "Str": return A.Str(v) if hasattr(A, "Str") else v
    if isinstance(t, tuple):
        if t[0] == "L": return [to_axon(x, t[1], A) for x in v]
        if t[0] == "O": return A.Con("None", []) if v is None else A.Con("Some", [to_axon(v, t[1], A)])
        return A.Con(f"Tuple__{len(v)}", [to_axon(x, u, A) for x, u in zip(v, t[1:])])
    return v


def from_axon(v, A):
    if isinstance(v, A.Con): return None if v.ctor == "None" else from_axon(v.fields[0], A) if v.ctor == "Some" else tuple(from_axon(x, A) for x in v.fields)
    if isinstance(v, (list, tuple)): return [from_axon(x, A) for x in v]
    return str(v) if isinstance(v, (str, A.Rope)) else v  # `a + b` is a Rope in the interpreter


def run_axon(text, name, tests, types, seconds=5):
    """(errors of the checker or None, how many of [(args, expected)] are right, warnings)"""
    import axon as A, signal
    sys.setrecursionlimit(20000)
    with tempfile.TemporaryDirectory(prefix="py2axon-") as d:
        p = os.path.join(d, "solution.axs"); open(p, "w").write(text)
        try:
            mod = A.load_file(p); ck = A.Checker(mod); ck.check()
        except A.AxError as e: return [e.d], 0, []
        except RecursionError: return [{"code": "E_DEPTH", "message": "too deep"}], 0, []
    if ck.errors: return ck.errors, 0, []
    if name not in mod.fns: return [{"code": "E_UNBOUND", "message": f"there is no function `{name}`"}], 0, []
    if len(mod.fns[name].params) != len(types): return [{"code": "E_ARITY", "message": "the function has other parameters"}], 0, []
    ok = 0

    def late(*_): raise TimeoutError()
    for args, want in tests:
        old = signal.signal(signal.SIGALRM, late); signal.alarm(seconds)
        try: ok += same(from_axon(A.Interp(mod).call(name, [to_axon(copy.deepcopy(v), t, A) for v, t in zip(args, types)]), A), want)
        except (A.AxError, A.AxFail, RecursionError, TimeoutError, Exception): pass
        finally: signal.alarm(0); signal.signal(signal.SIGALRM, old)
    return None, ok, ck.warnings if hasattr(ck, "warnings") else []


def read_test(src, name):
    """`assert f(1, 2) == 3` as ([1, 2], 3), or None."""
    try: body = ast.parse(src.strip()).body
    except (SyntaxError, ValueError): return None
    if len(body) != 1 or not isinstance(body[0], ast.Assert): return None
    t, want = body[0].test, True
    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not): t, want = t.operand, False
    if isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], (ast.Eq, ast.Is)):
        try: want = ast.literal_eval(t.comparators[0])
        except (ValueError, TypeError, SyntaxError, MemoryError): return None
        t = t.left
    if not (isinstance(t, ast.Call) and isinstance(t.func, ast.Name) and (name is None or t.func.id == name) and not t.keywords): return None
    try: return t.func.id, [ast.literal_eval(a) for a in t.args], want
    except (ValueError, TypeError, SyntaxError, MemoryError): return None


def functions_only(code):
    tree = ast.parse(code)
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            n.returns = None; n.body = [s for s in n.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))] or n.body
            for a in n.args.args: a.annotation = None
    check(tree); return tree


def translate(code, tests, least=3):
    """{"axon", "head", "tests", ...} for a Python solution and its asserts, or No."""
    ts = [x for x in (read_test(t, None) for t in tests) if x]
    if not ts: raise No("no simple tests")
    name = max({t[0] for t in ts}, key=[t[0] for t in ts].count); ts = [(a, w) for n, a, w in ts if n == name]
    try: tree = functions_only(code)
    except (SyntaxError, ValueError, RecursionError): raise No("python: syntax")
    try: good, var, ret = observe(tree, name, ts)
    except TooLong: raise No("too slow")
    if len(good) < least: raise No("too few tests that Python passes")
    P = Prog(tree, name, var, ret)
    errors, ok, warnings = run_axon(P.text, P.fns[name], good, P.params)
    if errors: raise No("axon: " + errors[0]["code"] + " " + str(errors[0].get("message"))[:100])
    if ok < len(good): raise No("axon: a test fails")
    return {"name": P.fns[name], "head": P.head, "axon": P.text, "python": ast.unparse(tree), "py_name": name, "types": P.params, "tests": good}


if __name__ == "__main__":
    try: r = translate(open(sys.argv[1]).read(), open(sys.argv[2]).read().strip().splitlines(), least=1); print(r["axon"])
    except No as e: print("not translated:", e)
