"""SMT backend for `prove` (ToDo P0-1), using the optional `z3-solver` package.

A function is proved when, for every path through its body, `requires ∧ path ∧ ¬ensures` is UNSAT
*and* every partial-operation obligation is implied by `requires ∧ path` (so `proved` means the
function is total and satisfies its contract). Self-recursion is handled by structural induction
(base case + step case with the contract as the induction hypothesis); `while`/`for` loops via
their `invariant`/`decreases` clauses (initiation, preservation, termination, exit). Anything
outside the supported fragment returns "unknown", never "proved" (soundness over completeness, G6).

Every "refuted" result is certified by replaying its counterexample in the interpreter: if the
replay does not actually fail, the result is downgraded to "unknown" (ToDo P0-1.2).

Supported: Int (mathematical integers), Bool, Str, List<Int> (as Z3 sequences), U64 (bit-vectors),
Float (IEEE-754 doubles, matching the interpreter's binary64 arithmetic); linear arithmetic,
comparisons, `and`/`or`/`not`, `if`/`let`, `len`/`cat`/`cons`/`push`/`list`/`nil`,
`slice`/`get`/`pop` (each with its precondition obligation), `abs`, `neg`, `to_float`/`to_u64`/`to_int`
(with their exact preconditions), `quot`/`rem` (truncating) and `div`/`mod` (floor) with the exact
Axon semantics, structural recursion over a List<Int> or a non-negative Int parameter, and loops
with `invariant`/`decreases`.

Not supported (-> "unknown"): `match`/sum types, non-structural recursion, calls to other
functions, shifts, `code`/`text`/`split`, Str indexing builtins.
"""
import axon as A
from axon import show  # ToDo R10: naming the failed ensures in the report

import os

try:
    import z3
except ImportError:
    z3 = None

Z3_VERSION = None
Z3_REASON = None
Z3_MIN = (4, 9, 0)  # the first z3 without the scoped_timer deadlocks (see below)
if z3 is not None and os.environ.get("AXON_NO_Z3"):
    z3 = None
    Z3_REASON = "disabled by AXON_NO_Z3"
elif z3 is not None:
    # Below 4.9.0, behave as if z3 were missing (ToDo R3). z3 < 4.9.0 can deadlock in its
    # scoped_timer (Z3Prover/z3#5371, fixed in 4.8.14; #5990 and #6102, fixed in 4.9.0): on
    # 4.8.12 (Ubuntu's `python3-z3`) `fn f(a: Int) -> Int ensures true { a + 100 }` hangs
    # `prove` forever at 0% CPU, and the solver timeout cannot interrupt it. The API is not
    # the problem: 4.8.12 works through `_abs` and `_int2bv` below.
    try:
        Z3_VERSION = tuple(int(x) for x in z3.get_version_string().split(".")[:3])
    except Exception:
        Z3_VERSION = None
    if Z3_VERSION is not None and Z3_VERSION < Z3_MIN:
        Z3_REASON = f"z3 {z3.get_version_string()} too old (need >= {'.'.join(map(str, Z3_MIN))})"
        z3 = None
else:
    Z3_REASON = Z3_REASON or "z3 not installed"

if z3 is not None:
    import inspect
    # Int2BV takes (a, num_bits) in every z3py seen so far (4.8.12, 4.13.3, 5.4.1); the
    # signature check guards against a binding with the reverse order (ToDo R3/R2).
    _INT2BV_NEW = "num_bits" in str(inspect.signature(z3.Int2BV))

    def _int2bv(a, n):
        return z3.Int2BV(a, n) if _INT2BV_NEW else z3.Int2BV(n, a)

    def _abs(x):
        return z3.If(x >= 0, x, -x)  # z3.Abs does not exist on 4.8.12 (ToDo R3)
else:
    _INT2BV_NEW = True

    def _int2bv(a, n):  # pragma: no cover — z3 is missing
        return None

    def _abs(x):  # pragma: no cover — z3 is missing
        return None

ARITH = {"+", "-", "*"}
CMP = {"<", "<=", ">", ">=", "=", "!="}

MAX_DOUBLE = 2**1024 - 2**971  # the largest finite IEEE-754 double, exactly
I64_LO, I64_HI = (z3.IntVal(-(2**63)), z3.IntVal(2**63 - 1)) if z3 else (None, None)  # ToDo R3: the
# `if z3 else` used to bind only the second element, so IntVal ran on None and crashed without z3



# ------------------------------------------------------------ tuples, records and sum types (v0.108)

DATA = {}   # (type, its constructors) -> Data
SORTS = {}  # name of the z3 sort -> Data
WATCH = None  # v0.113: called with every question that z3 answered with `unsat`, and the inputs left out of it because they ran without a failure (tools/recheck_cvc5.py)


class Data:
    """The z3 datatype of an instance of a declared type, a tuple or Option. Each gets names of its own: z3 keeps every datatype of the process in one table,
    and two modules (or two versions of one, in `diff`) may declare different types with one name."""

    def __init__(self, t, ctors, sorts):
        self.t, self.ctors = t, ctors
        k = len(DATA); d = z3.Datatype(f"{t[1] if t[0] == 'Adt' else 'Unit' if t == 'Unit' else 'Option'}!{k}")
        for c, fields in ctors: d.declare(f"{c}!{k}", *[(f"{c}.{f}!{k}", s) for (f, _), s in zip(fields, sorts[c])])
        self.sort = d.create()
        self.make = {c: self.sort.constructor(i) for i, (c, _) in enumerate(ctors)}
        self.test = {c: self.sort.recognizer(i) for i, (c, _) in enumerate(ctors)}
        self.read = {c: [self.sort.accessor(i, j) for j in range(len(fields))] for i, (c, fields) in enumerate(ctors)}
        SORTS[str(self.sort)] = self

    def is_(self, c, v):
        """Was `v` built with the constructor c?"""
        if len(self.ctors) == 1: return z3.BoolVal(True)
        for c2, make in self.make.items():
            if v.decl().eq(make): return z3.BoolVal(c == c2)
        return self.test[c](v)

    def fields(self, c, v):
        return v.children() if v.decl().eq(self.make[c]) else [r(v) for r in self.read[c]]


def unit_sort():
    """The type with one value (v0.111): the result of `if n < 0 { fail("negative") }`."""
    key = ("Unit",)
    if key not in DATA: DATA[key] = Data("Unit", [("unit", [])], {"unit": []})
    return DATA[key]


def fields_of(t):
    """[(constructor, [(field, type)])] of a type with constructors, with its arguments put in."""
    cs = A.ctors_of(t); sub = dict(zip(A.TARITY.get(t[1], []), t[2])) if t[0] == "Adt" else {}
    return [(c, [(f, A.subst(sub, ft)) for f, ft in fs]) for c, fs in cs.items()]


def data_of(v):
    """The Data of a z3 value, or None."""
    return SORTS.get(str(v.sort())) if v.sort_kind() == z3.Z3_DATATYPE_SORT else None


def subst(e, new, used=None):
    """`e` with other expressions for its free variables. Names of fields and constructors stay, and a variable that `e` declares gets another name if
    one of the new expressions uses it: in `match o { Some(v) => k == v }` with v + 1 for k, the two v are different (v0.108)."""
    if used is None:
        used, todo = set(), list(new.values())
        while todo:
            x = todo.pop()
            if isinstance(x, list): todo += x
            elif isinstance(x, A.Sym): used.add(str(x))
    if isinstance(e, A.Sym): return new.get(e, e)
    if not isinstance(e, list) or not e: return e

    def under(names, body):
        """The names that `body` sees, renamed if necessary, and the body."""
        m = {k: v for k, v in new.items() if k not in names}; out = []
        for n in names:
            n2 = str(n)
            while n2 != "_" and n2 in used: n2 += "$"
            out.append(A.Sym(n2))
            if n2 != str(n): m[n] = out[-1]
        return out, subst(body, m, used | {str(n) for n in out})
    h = e[0]
    if h == "field": return [h, subst(e[1], new, used), e[2]]
    if h == "case": names, body = under(e[1][1:], e[2]); return [h, [e[1][0], *names], body]
    if h == "let" and len(e) == 4: (n,), body = under([e[1]], e[3]); return [h, n, subst(e[2], new, used), body]
    if h in ("forall", "exists") and len(e) == 3: (n,), body = under(e[1][:1], e[2]); return [h, [n, *(subst(x, new, used) for x in e[1][1:])], body]
    if h == "nil": return e
    return [h if isinstance(h, A.Sym) else subst(h, new, used), *(subst(x, new, used) for x in e[1:])]


def type_of(sort):
    """The Axon type of a z3 sort."""
    if sort.kind() == z3.Z3_DATATYPE_SORT: return SORTS[str(sort)].t
    if sort == z3.StringSort(): return "Str"
    if sort.kind() == z3.Z3_SEQ_SORT: return ("List", type_of(sort.basis()))
    return {z3.Z3_INT_SORT: "Int", z3.Z3_BOOL_SORT: "Bool", z3.Z3_BV_SORT: "U64", z3.Z3_FLOATING_POINT_SORT: "Float"}[sort.kind()]


def positional(e, mod):
    """The expression with the arguments of every call in the order of the parameters (v0.109). A call with named arguments, `P(x: 1, y: 2)`, which `check` asks for,
    used to be "unsupported"."""
    if not isinstance(e, list) or not e: return e
    new = [positional(x, mod) for x in e]
    if isinstance(e[0], A.Sym) and any(A.is_kw(x) for x in e[1:]):
        cp = A.callee_params(mod, e[0])
        if cp is not None:
            try: return [e[0], *(x for x, _ in A.resolve_args(new, cp[0], "", str(e[0]), allow_positional=True))]
            except A.AxError: return e
    return e if all(a is b for a, b in zip(new, e)) else new


def has_float(sort):
    """Can z3's `==` differ from Axon's? It compares parts of values bit by bit, so 0.0 and -0.0 in a list would differ."""
    def there(t): return t == "Float" or isinstance(t, tuple) and any(there(x) for x in (t[2] if t[0] == "Adt" else t[1:]))
    return there(type_of(sort))  # a declared type with a Float field has no sort


def bounds(v, lengths=True):
    """What holds for every value of a type: an Int has 64 bits, a list or string fewer than 2^62 elements; also for the parts of a tuple or record."""
    if z3.is_int(v): return [z3.And(I64_LO <= v, v <= I64_HI)]
    if z3.is_seq(v): return [z3.And(0 <= z3.Length(v), z3.Length(v) <= I64_HI / 2)] if lengths else []
    d = data_of(v); out = []
    for c, _ in d.ctors if d else []:
        part = [b for x in d.fields(c, v) for b in bounds(x, lengths)]
        if part: out.append(z3.Implies(d.is_(c, v), z3.And(*part)))
    return out


def h_fail(e): return e[0] == "fail" and len(e) == 2


def str_val(s):
    """A string literal. z3 reads an escape such as `\\u{41}` in it as one character, so a backslash of the program has to be written as an escape itself (v0.113)."""
    return z3.StringVal(s.replace("\\", "\\u{5c}"))


def concrete(v, sort):
    """The z3 term of a value of the interpreter (v0.113). Raises an exception if there is none."""
    if isinstance(v, bool): return z3.BoolVal(v)
    if isinstance(v, A.U64): return z3.BitVecVal(int(v), 64)
    if isinstance(v, int): return z3.IntVal(v)
    if isinstance(v, float): return z3.FPVal(v, z3.Float64())
    if isinstance(v, str): return str_val(v)
    if isinstance(v, list):
        parts = [z3.Unit(concrete(x, sort.basis())) for x in v]
        return z3.Empty(sort) if not parts else parts[0] if len(parts) == 1 else z3.Concat(*parts)
    make = SORTS[str(sort)].make[v.ctor]
    return make(*(concrete(x, make.domain(i)) for i, x in enumerate(v.fields)))


class SMT:
    def __init__(self, fn, mod):
        self.fn, self.mod = fn, mod
        self.inst = {tp: "Int" for tp in getattr(fn, "type_params", [])}
        self.env = {}
        self.obl = []  # list of {"cond", "what", "discharged"}: obligation accounting (ToDo R1)
        self.assume = []
        self.unsupported = None
        self.names = 0
        self.proved = set()   # (ToDo R5) functions already proved — their contracts may be assumed
        self.call_assume = []  # (ToDo R5) ensures of proved callees, per call site, per path
        self.last_fail = None  # (ToDo R10) the obligation dict that refuted, for the report
        # Evaluation guard: the conditions under which the sub-expression being translated is
        # actually evaluated (`&&`/`||` short-circuit, the branches of a value-level `if`). Every
        # obligation and every callee assumption created inside is conditional on it.
        self.guard = []
        # v0.111: what holds once evaluation got past the points where the function may fail, each under its guard. An obligation only has to hold there, what is
        # assumed about a call only says something there, and so does `ensures`. Expressions have to be translated in the order in which they are evaluated.
        self.alive = []
        self.fails = None  # the conditions of `fails if`, as one, or None
        self.untyped = False  # v0.108: the last None came from a value such as `None`, whose type its place has to tell
        # ToDo R14: set by _z3_induct while it translates the step case: {"xs": decreasing
        # parameter, "is_int": bool}. A self-call is then an induction-hypothesis call.
        self.induct = None
        self.inside, self.plain = [], {}  # v0.115: the helpers that are being read through, and which ones can be

    def promise(self, when, facts):
        """Assume `facts`, which a call or a list promises, where `when` holds and everything that was evaluated before did not fail (v0.115). Without the
        second part a promise proves that its own argument was fine: after `let x = n + 1`, the result of `id(x)` is an Int and equals `n + 1`, so `n + 1`
        would never overflow. What has been discharged is proved already."""
        self.call_assume.append(z3.Implies(z3.And(*when, *(o["cond"] for o in self.obl if not o["discharged"])), z3.And(*facts)))

    def guarded(self, cond, f):
        """Translate `f()` with `cond` added to the evaluation guard."""
        self.guard.append(cond)
        try:
            return f()
        finally:
            self.guard.pop()

    def known(self, v, lengths=True):
        """What holds for every value of its type: `bounds`, and the invariants of the types in it (v0.109). A value exists only because the invariant held
        when it was made, so evaluating the invariant did not fail either."""
        out = bounds(v, lengths)
        if A.INVS: self.rules_of(v, [], out)
        return out

    def rules_of(self, v, when, out):
        d = data_of(v)
        for c, fs in d.ctors if d else []:
            parts = d.fields(c, v); here = when if len(d.ctors) == 1 else [*when, d.is_(c, v)]
            for x in parts: self.rules_of(x, here, out)
            for r in A.INVS.get(c, ()):
                state = self.env, self.guard, self.unsupported, self.untyped; n, k = len(self.obl), len(self.call_assume)
                self.env, self.guard = {f: x for (f, _), x in zip(fs, parts)}, []
                try: rz = self.bool(r)
                finally: self.env, self.guard, self.unsupported, self.untyped = state
                held = [o["cond"] for o in self.obl[n:]]; del self.obl[n:]
                if rz is None: del self.call_assume[k:]; continue  # not understood: nothing is assumed
                facts = self.call_assume[k:]; del self.call_assume[k:]
                out += [z3.Implies(z3.And(*here), z3.And(*held, rz)), *(z3.Implies(z3.And(*here), f) for f in facts)]

    def fresh(self, sort, tag):
        self.names += 1
        return z3.Const(f"$smt.{tag}.{self.names}", sort)

    def obligation(self, cond, what):
        """Register a precondition obligation (ToDo R1): it must be discharged by a `_verify` call
        before the function may be reported proved. `what` names the source construct.
        Inside a guarded sub-expression the obligation only has to hold when the guard does."""
        if self.guard or self.alive:
            cond = z3.Implies(z3.And(*self.guard, *self.alive), cond)
        self.obl.append({"cond": cond, "what": what, "discharged": False})
        return self.obl[-1]

    def sort(self, t):
        t = A.subst(self.inst, t)
        if t == "Int": return z3.IntSort()
        if t == "Bool": return z3.BoolSort()
        if t == "Str": return z3.StringSort()
        if t == "U64": return z3.BitVecSort(64)
        if t == "Float": return z3.Float64()
        if t == "Unit": return unit_sort().sort
        if isinstance(t, tuple) and t[0] == "List":
            s = self.sort(t[1])
            return z3.SeqSort(s) if s is not None else None
        if isinstance(t, tuple) and t[0] in ("Adt", "Option"): return self.data_sort(t)
        return None

    def data_sort(self, t, inside=()):
        """v0.108. None for a type that contains itself (z3 could, but a contract about it needs induction over the type) or a Float (its `==`)."""
        if t in inside or A.has_hole(t) or A.ctors_of(t) is None: return None
        ctors, sorts = fields_of(t), {}
        for c, fs in ctors:
            sorts[c] = []
            for _, ft in fs:
                s = self.part_sort(A.subst(self.inst, ft), (*inside, t))
                if s is None: return None
                sorts[c].append(s)
        key = (t, repr(ctors), repr(sorts))
        if key not in DATA: DATA[key] = Data(t, ctors, sorts)
        return DATA[key].sort

    def part_sort(self, t, inside):
        if t == "Float": return None
        if isinstance(t, tuple) and t[0] == "List":
            s = self.part_sort(t[1], inside)
            return z3.SeqSort(s) if s is not None else None
        return self.data_sort(t, inside) if isinstance(t, tuple) and t[0] in ("Adt", "Option") else self.sort(t)

    def several(self, parts, want):
        """The values of expressions that have one type, each `(condition, bindings, e)` under its condition. If one of them does not tell its type
        (`None`, `Leaf`), the others do."""
        def one(p, want):
            cond, binds, e = p
            saved = dict(self.env); self.env.update(binds)
            try: return self.guarded(cond, lambda: self.val(e, want)) if cond is not None else self.val(e, want)
            finally: self.env.clear(); self.env.update(saved)
        n, k, live = len(self.obl), len(self.call_assume), len(self.alive); out = []
        for p in parts:
            v = one(p, want)
            if v is None and not self.untyped: return None
            if v is not None and want is None: want = v.sort()
            out.append(v)
        if all(v is not None for v in out): return out
        if want is None: return None
        del self.obl[n:], self.call_assume[k:], self.alive[live:]; self.untyped = False
        out = [one(p, want) for p in parts]
        return out if all(v is not None for v in out) else None

    def construct(self, h, args, want):
        """A constructor call; its invariant is an obligation, like the `requires` of a function (v0.109)."""
        v = self.construct_(h, args, want)
        if v is None or h not in A.INVS: return v
        saved = self.env; self.env = {f: x for (f, _), x in zip(A.TYPES[A.CTORS[h]][h], v.children())}
        try:
            for r in A.INVS[h]:
                rz = self.bool(r)
                if rz is None: self.unsupported = self.unsupported or f"unsupported invariant of {h}"; return None
                self.obligation(rz, f"{h}: invariant of its type")
        finally: self.env = saved
        return v

    def construct_(self, h, args, want):
        """A constructor call. The type arguments come from where the value goes (`want`), or else from the values of the fields."""
        d = SORTS.get(str(want)) if want is not None and want.kind() == z3.Z3_DATATYPE_SORT else None
        if d is None or h not in d.make: d = None
        if h in ("Some", "None"): decl, tps, make = [("value", ("Var", "T"))] if h == "Some" else [], ["T"], lambda a: ("Option", a[0])
        else: tn = A.CTORS[h]; decl, tps, make = A.TYPES[tn][h], A.TARITY.get(tn, []), lambda a: ("Adt", tn, tuple(a))
        if len(args) != len(decl): return None
        if d is None and not tps:
            s = self.sort(make([]))
            if s is None: self.unsupported = f"unsupported type {A.tstr(make([]))}"; return None
            d = SORTS[str(s)]
        if d is not None:
            vs = [self.val(a, r.range()) for a, r in zip(args, d.read[h])]
            return None if any(v is None for v in vs) else d.make[h](*vs)
        vs, sub = [self.val(a) for a in args], {}
        if any(v is None for v in vs): return None

        def match(p, t):
            if isinstance(p, tuple) and p[0] == "Var": sub.setdefault(p[1], t)
            elif isinstance(p, tuple) and isinstance(t, tuple):
                for x, y in zip(p[2] if p[0] == "Adt" else p[1:], t[2] if t[0] == "Adt" else t[1:]): match(x, y)
        for (_, ft), v in zip(decl, vs): match(ft, type_of(v.sort()))
        if any(tp not in sub for tp in tps): self.untyped = True; return None
        s = self.sort(make([sub[tp] for tp in tps]))
        if s is None: self.unsupported = f"unsupported type {A.tstr(make([sub[tp] for tp in tps]))}"; return None
        return SORTS[str(s)].make[h](*vs)

    def bare(self, e):
        """Is it a constructor call whose type its place has to tell, such as `None` or `Two(1, None)`? Its other parts have been translated then."""
        if not isinstance(e, list) or not e or not (e[0] in ("Some", "None") or str(e[0]) in A.CTORS) or str(e[0]) in A.INVS: return False
        for x in e[1:]:
            self.untyped = False
            if self.val(x) is None and not (self.untyped and self.bare(x)): return False
        return True

    def match(self, e, want):
        v = self.val(e[1]); d = data_of(v) if v is not None else None
        if d is None: return None
        parts = []
        for c in e[2:]:
            ctor, binders, body = A.case_parts(c, "")
            parts.append((None if len(d.ctors) == 1 else d.is_(ctor, v), {b: x for b, x in zip(binders, d.fields(ctor, v)) if b != "_"}, body))
        vs = self.several(parts, want)
        if vs is None: return None
        out = vs[-1]  # the cases are complete
        for (cond, _, _), x in zip(parts[-2::-1], vs[-2::-1]): out = z3.If(cond, x, out)
        return out

    def equal(self, a, b):
        """Values of two expressions that are compared; the one that tells its type gives it to the other."""
        return self.several([(None, {}, a), (None, {}, b)], None) or (None, None)

    def vars(self):
        for n, t in self.fn.params:
            s = self.sort(t)
            if s is None:
                self.unsupported = f"unsupported parameter type {A.tstr(t)}"
                return None
            self.env[n] = z3.Const(n, s)
        # A list or string cannot have more than 2^63-1 elements (len is an Int, itself i64), and two
        # such values cannot be concatenated in either backend — so 2^62-1 per value is a sound bound
        # (8 exabytes of elements is unbuildable anywhere). This keeps concatenations of lengths
        # inside i64, which the interpreter's own len arithmetic requires.
        self.assume = [z3.And(0 <= z3.Length(self.env[n]), z3.Length(self.env[n]) <= I64_HI / 2)
                       for n, t in self.fn.params
                       if t == "Str" or (isinstance(t, tuple) and t[0] == "List")]
        # Int parameters are i64 values by construction (every Int is 64-bit in both backends).
        self.assume += [z3.And(I64_LO <= self.env[n], self.env[n] <= I64_HI)
                        for n, t in self.fn.params if self.sort(t) == z3.IntSort()]
        self.assume += [b for n, _ in self.fn.params if data_of(self.env[n]) for b in self.known(self.env[n])]  # v0.108
        # Float inputs must be non-NaN — not as an assumption but as *obligations* (ToDo P0-2):
        # IEEE NaN breaks `==`-reflexivity, so a contract without a non-NaN precondition is refuted
        # by the interpreter on NaN, and `proved` must say so. The provers add these obligations.
        self.nan_obl = [z3.Not(z3.fpIsNaN(self.env[n]))
                        for n, t in self.fn.params if self.sort(t) == z3.Float64()]
        return self.env

    def _fpeq(self, a, b):
        """Axon/Python Float equality: IEEE `==` (NaN compares false on *both* sides — including
        two NaN evaluations of the same expression), except that -0.0 == +0.0. Z3's solver-side
        fpEQ is bitwise, so -0.0 != +0.0 there and identical ASTs simplify to `true`."""
        return z3.And(z3.Not(z3.fpIsNaN(a)), z3.Not(z3.fpIsNaN(b)),
                      z3.Or(a == b, z3.And(z3.fpIsZero(a), z3.fpIsZero(b))))

    def _i64(self, r):
        """Int is 64-bit signed in both backends (ToDo P0-2): an overflowing result is an obligation
        (the interpreter raises E_OVERFLOW there, so a proved contract must exclude those inputs)."""
        self.obligation(z3.And(I64_LO <= r, r <= I64_HI), "Int result fits in i64 (E_OVERFLOW)")
        return r

    def _cmp(self, h, a, b):
        if z3.is_bv(a):
            return {"<": z3.ULT(a, b), "<=": z3.ULE(a, b), ">": z3.UGT(a, b), ">=": z3.UGE(a, b)}[h]
        if z3.is_fp(a):
            if h == "<=": return z3.Or(a < b, self._fpeq(a, b))
            if h == ">=": return z3.Or(a > b, self._fpeq(a, b))
            return {"<": a < b, ">": a > b}[h]
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[h]

    def bool(self, e):
        if isinstance(e, bool): return z3.BoolVal(e)
        if isinstance(e, A.Sym): return self.env.get(str(e))
        if not isinstance(e, list) or not e: return None
        h = e[0]
        if h in ("and", "or"):
            # short-circuit, like the interpreter: operand k is evaluated only when the earlier
            # operands are all true (`and`) / all false (`or`)
            vs = []
            for x in e[1:]:
                prior = vs if h == "and" else [z3.Not(v) for v in vs]
                v = self.guarded(z3.And(*prior), lambda x=x: self.bool(x)) if prior else self.bool(x)
                if v is None:
                    return None
                vs.append(v)
            if not vs:
                return z3.BoolVal(h == "and")
            return z3.And(*vs) if h == "and" else z3.Or(*vs)
        if h == "not" and len(e) == 2:
            v = self.bool(e[1]); return z3.Not(v) if v is not None else None
        if h in CMP and len(e) == 3:
            a, b = self.equal(e[1], e[2])
            if a is None or b is None: return None
            if h in ("=", "!="):
                if z3.is_fp(a): return self._fpeq(a, b) if h == "=" else z3.Not(self._fpeq(a, b))
                # ToDo R1: Z3 sequence equality is structural, but the interpreter compares list elements with Python `==` (0.0 == -0.0, and two
                # computed NaNs differ). v0.108: also in lists of lists, where [[0.0]] == [[-0.0]] was "proved" to be false.
                if has_float(a.sort()): self.unsupported = "== on lists of Float"; return None
                return a == b if h == "=" else a != b
            return self._cmp(h, a, b)
        if h == "if" and len(e) == 4:
            c = self.bool(e[1])
            if c is None: return None
            a = self.guarded(c, lambda: self.bool(e[2])); b = self.guarded(z3.Not(c), lambda: self.bool(e[3]))
            return z3.If(c, a, b) if a is not None and b is not None else None
        if h in ("match", "field", "let", "do"): return self.val(e)  # v0.108
        if h in self.mod.fns: return self.val(e)  # v0.115: a call is a condition like any other
        return None

    def val(self, e, want=None):
        """`want`: the sort of the place where the value goes, if it is known (v0.108)."""
        if isinstance(e, bool): return z3.BoolVal(e)
        if isinstance(e, A.U64): return z3.BitVecVal(int(e), 64)  # before `int`: U64 subclasses int
        if isinstance(e, int): return z3.IntVal(e)
        if isinstance(e, float): return z3.FPVal(e, z3.Float64())
        if isinstance(e, A.Str): return str_val(str(e))
        if isinstance(e, A.Sym) and e == "unit": return unit_sort().make["unit"]()
        if isinstance(e, A.Sym): return self.env.get(str(e))
        if not isinstance(e, list) or not e: return None
        if h_fail(e): return self.fail(e, want)
        if e[0] == "try" and len(e) == 2: return self.call_val(e[1][0], positional(e[1], self.mod), caught=True)
        if any(A.is_kw(x) for x in e[1:]): e = positional(e, self.mod)
        h = e[0]
        if h == "if" and len(e) == 4:
            c = self.bool(e[1])
            if c is None: return None
            both = self.several([(c, {}, e[2]), (z3.Not(c), {}, e[3])], want)
            return z3.If(c, *both) if both else None
        if h == "let" and len(e) == 4:
            self.untyped = False; v = self.val(e[2])
            if v is None: return self.val(subst(e[3], {e[1]: e[2]}), want) if self.untyped and self.bare(e[2]) else None
            saved = self.env.get(e[1]); self.env[e[1]] = v
            r = self.val(e[3], want)
            if saved is None: self.env.pop(e[1], None)
            else: self.env[e[1]] = saved
            return r
        if h == "do" and len(e) > 1:  # v0.108: values that nothing reads are computed all the same, and may fail
            if any(self.val(x, unit_sort().sort if isinstance(x, list) and x and h_fail(x) else None) is None for x in e[1:-1]): return None
            return self.val(e[-1], want)
        if h == "match": return self.match(e, want)
        if h == "field" and len(e) == 3:
            a = self.val(e[1]); d = data_of(a) if a is not None else None
            if d is None: return None
            (c, fs), = d.ctors
            return d.fields(c, a)[[f for f, _ in fs].index(str(e[2]))]
        if h in ("Some", "None") or str(h) in A.CTORS: return self.construct(str(h), e[1:], want)
        if h in CMP and len(e) == 3:
            return self.bool(e)  # comparisons are Bool-valued (body-level `x == y`, `s == "x"`, ...)
        if h in ("not", "and", "or"):
            return self.bool(e)  # Bool connectives in body position (v0.70, ToDo R5)
        if h == "+" and len(e) == 3:
            a, b = self.several([(None, {}, e[1]), (None, {}, e[2])], want) or (None, None)
            if a is None or b is None: return None
            if z3.is_seq(a) or z3.is_string(a):  # Str/List concatenation
                return z3.Concat(a, b)
            if z3.is_fp(a):
                return z3.fpAdd(z3.RNE(), a, b)
            return self._i64(a + b) if z3.is_int(a) else a + b
        if h in ("-", "*") and len(e) == 3:
            a = self.val(e[1]); b = self.val(e[2])
            if a is None or b is None: return None
            if z3.is_fp(a):
                return z3.fpSub(z3.RNE(), a, b) if h == "-" else z3.fpMul(z3.RNE(), a, b)
            r = a - b if h == "-" else a * b
            return self._i64(r) if z3.is_int(a) else r
        if h == "neg" and len(e) == 2:
            a = self.val(e[1])
            if a is None: return None
            if z3.is_fp(a): return z3.fpNeg(a)
            if z3.is_bv(a): return None  # the interpreter's `neg` on U64 yields a plain negative Int
            self.obligation(a > I64_LO, "neg: -(i64::MIN) overflows (E_OVERFLOW)")  # -(-2^63)
            return -a
        if h == "abs" and len(e) == 2:
            a = self.val(e[1])
            if a is None: return None
            if z3.is_fp(a): return z3.fpAbs(a)
            self.obligation(a > I64_LO, "abs: abs(i64::MIN) overflows (E_OVERFLOW)")
            return z3.If(a >= 0, a, -a)
        if h == "len" and len(e) == 2:
            # len(slice(xs, i, j)) is exactly j - i; spelling it out keeps z3 in linear arithmetic
            # (Length(seq.extract(...)) makes the solver grind on the sequence theory)
            if isinstance(e[1], list) and e[1] and e[1][0] == "slice" and len(e[1]) == 4:
                a = self.val(e[1][1]); i = self.val(e[1][2]); j = self.val(e[1][3])
                if a is None or i is None or j is None: return None
                self.obligation(z3.And(0 <= i, i <= j, j <= z3.Length(a)), "len(slice(xs, i, j)): 0 <= i <= j <= len(xs)")
                return j - i
            a = self.val(e[1]); return z3.Length(a) if a is not None else None
        if h == "cat" and len(e) == 3:
            a, b = self.several([(None, {}, e[1]), (None, {}, e[2])], want) or (None, None)
            return z3.Concat(a, b) if a is not None and b is not None else None
        if h == "cons" and len(e) == 3:
            live = len(self.alive)
            b = self.val(e[2], want); a = self.val(e[1], b.sort().basis() if b is not None else None)
            if len(self.alive) > live: self.unsupported = "cons with a part that may fail"; return None  # they are evaluated in the other order
            return z3.Concat(z3.Unit(a), b) if a is not None and b is not None else None
        if h == "push" and len(e) == 3:
            a = self.val(e[1], want); b = self.val(e[2], a.sort().basis() if a is not None else None)
            return z3.Concat(a, z3.Unit(b)) if a is not None and b is not None else None
        if h == "list":
            if not e[1:]: return None
            vs = self.several([(None, {}, x) for x in e[1:]], want.basis() if want is not None else None)
            if vs is None: return None
            acc = z3.Empty(z3.SeqSort(vs[0].sort()))
            for v in vs: acc = z3.Concat(acc, z3.Unit(v))
            return acc
        if h == "nil" and len(e) == 2:  # (nil T) names the element type (R.2 F25)
            try:
                s = self.sort(("List", A.parse_type(e[1], "", list(getattr(self.fn, "type_params", [])))))
            except A.AxError:
                return None
            if s is None and want is not None and want.kind() == z3.Z3_SEQ_SORT: s = want  # (nil ?)
            return z3.Empty(s) if s is not None else None
        if h == "slice" and len(e) == 4:
            a = self.val(e[1]); i = self.val(e[2]); j = self.val(e[3])
            if a is None or i is None or j is None: return None
            self.obligation(z3.And(0 <= i, i <= j, j <= z3.Length(a)), "slice(xs, i, j): 0 <= i <= j <= len(xs)")
            return z3.Extract(a, i, j - i)
        if h == "get" and len(e) == 3:
            a = self.val(e[1]); i = self.val(e[2])
            if a is None or i is None: return None
            self.obligation(z3.And(0 <= i, i < z3.Length(a)), "get(xs, i): 0 <= i < len(xs)")
            facts = self.known(a[i], lengths=False)  # v0.108: elements are values of their type, so an Int has 64 bits
            if facts: self.promise([*self.guard, *self.alive, 0 <= i, i < z3.Length(a)], facts)
            return a[i]
        if h == "pop" and len(e) == 2:
            a = self.val(e[1])
            if a is None: return None
            self.obligation(z3.Length(a) > 0, "pop(xs): len(xs) > 0")
            return z3.Extract(a, 0, z3.Length(a) - 1)
        if h in ("quot", "rem", "div", "mod") and len(e) == 3:
            return self._divmod(h, e)
        if h == "fdiv" and len(e) == 3:  # surface `/`: truncating Int, unsigned U64, real Float
            a = self.val(e[1]); b = self.val(e[2])
            if a is None or b is None: return None
            if z3.is_fp(a):
                self.obligation(z3.Not(self._fpeq(b, z3.FPVal(0.0, z3.Float64()))), "fdiv: Float divisor != 0")
                return z3.fpDiv(z3.RNE(), a, b)
            if z3.is_bv(a):
                self.obligation(b != 0, "fdiv: U64 divisor != 0"); return z3.UDiv(a, b)
            self.obligation(b != 0, "fdiv: divisor != 0")
            self.obligation(z3.Not(z3.And(a == z3.IntVal(-(2**63)), b == z3.IntVal(-1))),
                            "fdiv: not (i64::MIN / -1)")
            return self._trunc(a, b)[0]
        if h == "to_float" and len(e) == 2:
            a = self.val(e[1])
            if a is None: return None
            # the interpreter raises E_REQUIRES exactly when float(n) overflows:
            # |n| >= MAX_DOUBLE + 2**970 (RNE at the midpoint rounds up to 2**1024)
            self.obligation(_abs(a) <= MAX_DOUBLE + 2**970 - 1, "to_float: |n| within float range")
            return z3.fpToFP(z3.RNE(), z3.ToReal(a), z3.Float64())
        if h == "to_u64" and len(e) == 2:
            a = self.val(e[1])
            return _int2bv(a, 64) if a is not None else None
        if h == "to_int" and len(e) == 2:
            a = self.val(e[1])
            if a is None: return None
            self.obligation(z3.ULE(a, z3.BitVecVal(2**63 - 1, 64)), "to_int: u64 value fits in i64")
            return z3.BV2Int(a, is_signed=False)
        if h in ("&", "|", "^") and len(e) == 3:
            a = self.val(e[1]); b = self.val(e[2])
            if a is None or b is None: return None
            if z3.is_bv(a):
                return {"&": a & b, "|": a | b, "^": a ^ b}[h]
            return None
        if h in self.mod.fns:
            return self.call_val(h, e)
        return None

    def fail(self, e, want):
        """`fail(x)` (v0.111): nothing after it happens. With `fails if`, one of the conditions has to hold here."""
        if not self.payload(e[1]): self.unsupported = self.unsupported or "unsupported value of `fail`"; return None
        if self.fails is not None: self.obligation(self.fails, "fails if: it fails, although no condition holds")
        self.alive.append(z3.Not(z3.And(*self.guard)) if self.guard else z3.BoolVal(False))
        if want is None: self.untyped = True; return None
        return self.fresh(want, "never")

    def payload(self, e):
        """Translate the value of `fail`, which nothing reads: only what may go wrong in it matters. So text made with `to_str` is no obstacle."""
        if self.val(e) is not None: return True
        if not isinstance(e, list) or not e or e[0] in self.mod.fns: return False
        text = lambda x: isinstance(x, A.Str) or isinstance(x, list) and x and (x[0] == "to_str" or x[0] == "+" and any(map(text, x[1:])))
        return (e[0] == "to_str" or text(e) or str(e[0]) in A.CTORS and str(e[0]) not in A.INVS and not any(A.is_kw(x) for x in e[1:])) and all(self.payload(x) for x in e[1:])

    def transparent(self, callee):
        """v0.115: a pure helper that promises nothing about its result. A caller could use no more of it than its type, so it is read through instead."""
        if callee.ensures or callee.effects or getattr(callee, "type_params", []) or len(self.inside) >= 12: return False
        if callee.name not in self.plain:
            seen, todo = set(), [callee.name]
            while todo:
                for _, g in (x for x in A.fn_refs(self.mod.fns[todo.pop()]) if x[0] == "fn"):
                    if g in self.mod.fns and g not in seen: seen.add(g); todo.append(g)
            lits = []
            for x in (callee.body, *callee.requires): _scan_strs(x, lits)
            # not a recursion, nor a part of the one that is being proved: its induction hypothesis is only for calls that stand in the function itself;
            # and no characters that SMT-LIB does not have (`z3_prove` looks for them in the function only)
            self.plain[callee.name] = not seen & {callee.name, self.fn.name} and not any(ord(c) >= 0x20000 for t in lits for c in t)
        return self.plain[callee.name]

    def inline(self, callee, e):
        """The value of the callee's body, with its `requires` and everything that can go wrong in it as obligations of the caller. None, and nothing changed, if it
        cannot be translated."""
        if len(e) - 1 != len(callee.params): return None
        n, k, live, saved, why = len(self.obl), len(self.call_assume), len(self.alive), dict(self.env), self.unsupported
        avs = [self.val(x, self.sort(t)) for x, (_, t) in zip(e[1:], callee.params)]
        v = None
        if not any(x is None for x in avs):
            # the body is evaluated only if the arguments were: what a call in it promises must not prove that they do not fail (ToDo R.2 F15)
            args_ok = [o["cond"] for o in self.obl[n:]]
            self.env.clear(); self.env.update({p: x for (p, _), x in zip(callee.params, avs)})
            self.inside.append(callee.name); self.guard.append(z3.And(*args_ok))
            try:
                req = [self.bool(positional(r, self.mod)) for r in callee.requires]
                if not any(r is None for r in req):
                    for r in req: self.obligation(r, f"{callee.name}: requires")
                    self.guard.append(z3.And(*req))
                    try: v = self.val(positional(callee.body, self.mod), self.sort(callee.ret))
                    finally: self.guard.pop()
            finally:
                self.guard.pop(); self.inside.pop(); self.env.clear(); self.env.update(saved)
        if v is None: del self.obl[n:], self.call_assume[k:], self.alive[live:]; self.unsupported = why
        return v

    def call_val(self, h, e, caught=False):
        """A modular call (ToDo R5): translate the arguments (their obligations are verified by the
        caller's slicing), add the callee's `requires[params := args]` as obligations, and return a
        fresh constant of the callee's return sort with the callee's `ensures` as assumptions (plus
        the i64 bounds for an Int result). Only proved, pure, non-generic callees may be assumed.
        A callee with `effects fail` (v0.111) returns only if `ok`; `caught`: it is the call of a `try`, whose value is a Result."""
        if self.induct is not None and str(h) == self.fn.name:
            return self.self_call_val(e)
        callee = self.mod.fns[str(h)]
        if not caught and self.transparent(callee):
            v = self.inline(callee, e)
            if v is not None: return v
        if getattr(callee, "type_params", []):
            self.unsupported = f"generic callee {h} (generic functions are never proved)"
            return None
        may_fail = "fail" in callee.effects
        if set(callee.effects) - {"fail"}:
            self.unsupported = f"effectful callee {h}"
            return None
        if str(h) not in self.proved:
            self.unsupported = f"relies on unproved {h}"
            return None
        ret_s = self.sort(A.subst(self.inst, callee.ret))
        if ret_s is None:
            self.unsupported = f"unsupported callee return type of {h}"
            return None
        if len(e) - 1 != len(callee.params):
            self.unsupported = f"callee arity mismatch at {h}"
            return None
        o_args = len(self.obl)
        avs = [self.val(x, self.sort(t)) for x, (_, t) in zip(e[1:], callee.params)]
        if any(v is None for v in avs):
            return None
        live = list(self.alive)  # with what the arguments added
        # ToDo R.2 F15: the call only happens if evaluating its arguments did not fail
        args_ok = [o["cond"] for o in self.obl[o_args:]]
        saved = dict(self.env)
        for (n, _), v in zip(callee.params, avs):
            self.env[n] = v
        ok, reqs = True, []
        for r in callee.requires:
            rz = self.bool(r)
            if rz is None:
                ok = False
                break
            reqs.append(rz)
            self.obligation(rz, f"{h}: requires")
        self.env.clear(); self.env.update(saved)
        if not ok:
            self.unsupported = f"unsupported callee requires of {h}"
            return None
        fun = lambda tag, sort: z3.Function(f"${tag}.{h}", *(x.sort() for x in avs), sort)(*avs) if avs else z3.Const(f"${tag}.{h}", sort)
        returns, fails_z = z3.BoolVal(True), []
        if may_fail:  # equal arguments: the same result, or the same failure
            returns = fun("ok", z3.BoolSort())
            if callee.fails:  # proved: it fails exactly when one of these holds, and evaluating them does not go wrong
                saved = dict(self.env); n = len(self.obl)
                for (p, _), v in zip(callee.params, avs): self.env[p] = v
                due = self.bool(["or", *callee.fails])
                del self.obl[n:]; self.env.clear(); self.env.update(saved)
                if due is None: self.unsupported = f"unsupported `fails if` of {h}"; return None
                fails_z.append(returns == z3.Not(due))
        r = self.fresh(ret_s, f"call.{h}")
        self.guard.append(returns)  # what follows is about a result, so it says nothing where there is none
        facts = self.known(r, lengths=False)
        if may_fail: facts.append(r == fun("fn", ret_s))
        elif A.INVS:  # v0.109: equal arguments give equal results, so what an invariant says about f(x) can be used where the code calls f(x)
            facts.append(r == z3.Function(f"$fn.{h}", *(x.sort() for x in avs), ret_s)(*avs) if avs else z3.BoolVal(True))
        if callee.ensures:
            saved = dict(self.env)
            for (n, _), v in zip(callee.params, avs):
                self.env[n] = v
            self.env["result"] = r
            # The callee's own proof verified that evaluating its ensures cannot fail whenever its
            # requires holds, and the caller proves that requires (the obligations above), so the
            # obligations of re-translating the ensures here are discharged by the callee's proof.
            obl_ens = len(self.obl)
            for en in callee.ensures:
                enz = self.bool(en)
                if enz is None:
                    ok = False
                    break
                facts.append(enz)
            for o in self.obl[obl_ens:]:
                o["discharged"] = True
                o["what"] += f" (discharged by the proof of {h})"
            del self.obl[obl_ens:]
            self.env.clear(); self.env.update(saved)
            if not ok:
                self.guard.pop(); self.unsupported = f"unsupported callee ensures of {h}"
                return None
        self.guard.pop()
        if may_fail: facts = [*fails_z, *(z3.Implies(returns, f) for f in facts)]
        if facts:
            # Assume the contract only where the call is evaluated (the guard) and its requires
            # holds: `r` is fresh and the callee is proved total and correct, so for every value of
            # the other variables some `r` satisfies this — the assumption excludes no real state.
            # Assuming the bare ensures would let it constrain the caller where the call never runs
            # (`a >= 0 && g(a) == 0`) and discharge the callee's own requires (circular).
            # Nor where an argument fails (F15): `g(n + 1)` with `ensures result == x` would
            # otherwise "prove" that `n + 1` fits in i64, i.e. discharge its own overflow check.
            self.promise([*self.guard, *live, *args_ok, *reqs], facts)
        if caught:
            ft = callee.fail_type or "Str"; fs, rs = self.sort(ft), self.sort(("Adt", A.RESULT, (A.subst(self.inst, callee.ret), ft)))
            if fs is None or rs is None: self.unsupported = f"unsupported result type of `try {h}(...)`"; return None
            err = fun("err", fs); known = self.known(err, lengths=False); d = SORTS[str(rs)]
            if known: self.promise([*self.guard, *live, *args_ok, *reqs, z3.Not(returns)], known)
            return z3.If(returns, d.make[A.OK](r), d.make[A.ERR](err))
        if may_fail:  # its failure is a failure of this function
            if self.fails is not None: self.obligation(z3.Implies(z3.Not(returns), self.fails), f"fails if: {h} may fail here, although no condition holds")
            self.alive.append(z3.Implies(z3.And(*self.guard), returns))
        return r

    def self_call_val(self, e):
        """ToDo R14: a recursive call in the step case of a structural induction, anywhere in the
        expression (a condition, a short-circuit operand, one branch of a value-level `if`). Like a
        modular call (F1): the arguments' obligations and `requires[params := args]` are obligations
        under the evaluation guard, and the result is a fresh `ih` with the induction hypothesis
        `guard ∧ requires(args) ⟹ ensures(args, ih)` assumed. The hypothesis is valid because the
        decreasing argument is syntactically `slice(xs, 1, len(xs))` / `n - 1` and every step state
        has len(xs) >= 1 / n >= 1 (checked by _z3_induct), so the measure is smaller and >= 0."""
        fn, ind = self.fn, self.induct
        args = e[1:]
        if len(args) != len(fn.params):
            self.unsupported = "self-call arity"
            return None
        xs = ind["xs"]
        xi = [n for n, _ in fn.params].index(xs)
        want = ["slice", A.Sym(xs), 1, ["len", A.Sym(xs)]] if not ind["is_int"] else ["-", A.Sym(xs), 1]
        if args[xi] != want:
            self.unsupported = "not a structural decrease"
            return None
        o_args = len(self.obl)
        if any(self.val(a) is None for a in args):  # registers the arguments' obligations (guarded)
            return None
        args_ok = [o["cond"] for o in self.obl[o_args:]]  # F15: the call needs its arguments
        # The requires/ensures are translated with the argument ASTs substituted (as before v0.78):
        # `len(slice(xs, 1, len(xs)))` stays the linear `len(xs) - 1`, which z3 solves fast. The
        # re-translated arguments only duplicate the obligations registered just above.
        actual = {A.Sym(n): a for (n, _), a in zip(fn.params, args)}
        reqs = []
        for r in fn.requires:
            o0 = len(self.obl)
            rz = self.bool(subst(r, actual))
            del self.obl[o0:]
            if rz is None:
                self.unsupported = self.unsupported or "unsupported recursive requires"
                return None
            reqs.append(rz)
            self.obligation(rz, f"recursive call {fn.name}: requires")
        ih = self.fresh(self.sort(fn.ret), "ih")  # v0.108: any result type, not only Int
        facts = self.known(ih, lengths=False)
        saved = self.env.get("result"); self.env["result"] = ih
        try:
            for en in fn.ensures:
                o0 = len(self.obl)
                enz = self.bool(subst(en, actual))
                # evaluating the ensures cannot fail in any state satisfying the requires: the
                # base and step cases verify exactly that, so by induction it holds here too
                del self.obl[o0:]
                if enz is None:
                    self.unsupported = "unsupported induction hypothesis"
                    return None
                facts.append(enz)
        finally:
            if saved is None: self.env.pop("result", None)
            else: self.env["result"] = saved
        self.promise([*self.guard, *self.alive, *args_ok, *reqs], facts)
        return ih

    def _trunc(self, a, b):
        """Axon quot/rem: truncation toward zero. Returns (q, r)."""
        d = _abs(a) / _abs(b)
        q = z3.If(a * b < 0, -d, d)
        return q, a - b * q

    def _floor(self, a, b):
        """Axon div/mod: Python-style floor. Returns (q, r)."""
        e = a / b  # z3 Int division is euclidean; adjust when the divisor is negative
        r = a - e * b
        q = z3.If(z3.Or(r == 0, b > 0), e, e - 1)
        return q, a - b * q

    def _divmod(self, h, e):
        a = self.val(e[1]); b = self.val(e[2])
        if a is None or b is None: return None
        self.obligation(b != 0, f"{h}: divisor != 0")
        if not z3.is_bv(a):
            # i64::MIN with divisor -1 overflows in both backends (quot/div: divide, rem/mod:
            # remainder); proved means total, so this input must be discharged like any obligation
            self.obligation(z3.Not(z3.And(a == z3.IntVal(-(2**63)), b == z3.IntVal(-1))),
                            f"{h}: not (i64::MIN by -1)")
        if z3.is_bv(a):
            q, r = z3.UDiv(a, b), z3.URem(a, b)
        elif h in ("quot", "rem"):
            q, r = self._trunc(a, b)
        else:
            q, r = self._floor(a, b)
        return q if h in ("quot", "div") else r

    def _paths(self, e, prefix=()):
        """Yield (steps, result) per execution path through `if`s. `steps` is a list of
        (prefix_conditions, condition, polarity) triples in evaluation order: the obligations of
        each condition must be verified under exactly its prefix — the path conditions *before*
        it — never under the condition itself (circular; ToDo R1). `polarity` says whether the
        taken branch uses the condition positively or negated."""
        if isinstance(e, list) and e and e[0] == "if" and len(e) == 4:
            c = e[1]
            for x in self._paths(e[2], prefix + ((c, True),)):
                yield x
            for x in self._paths(e[3], prefix + ((c, False),)):
                yield x
        else:
            steps, sofar = [], []
            for c, taken in prefix:
                steps.append((list(sofar), c, taken))
                sofar.append(c if taken else ["not", c])
            yield steps, e


def _fp_num(v):
    """Exact Python float from a Z3 FPNumRef (an exact dyadic rational `(/ n d)` or integer)."""
    from fractions import Fraction
    if v.isNaN(): return float("nan")
    inf = v.isInf()
    if inf: return float("-inf") if inf == -1 else float("inf")
    s = v.as_string()  # e.g. "FPVal((/ 3 2024022...), FPSort(11, 53))" or "FPVal(0, FPSort(11, 53))"
    import re
    m = re.search(r"\(/ (-?[0-9]+) (-?[0-9]+)\)", s)
    if m:
        return float(Fraction(int(m.group(1)), int(m.group(2))))
    m = re.search(r"FPVal\((-?[0-9]+),", s)
    if m:
        return float(int(m.group(1)))
    m = re.match(r"^(-?)([0-9.]+)(?:\*\(2\*\*([-0-9]+)\))?$", s)
    if m:
        sign = -1 if m.group(1) else 1
        frac = Fraction(m.group(2))
        exp = int(m.group(3) or 0)
        return sign * float(frac * (2 ** exp) if exp >= 0 else Fraction(frac, 2 ** -exp))
    return None


def _model_val(smt, v):
    d = data_of(v)
    if d:  # v0.108
        v = z3.simplify(v)
        for c, make in d.make.items():
            if v.decl().eq(make):
                xs = [_model_val(smt, x) for x in v.children()]
                return None if any(x is None for x in xs) else A.Con(c, xs)
        return None
    if z3.is_int(v): return v.as_long()
    if z3.is_bv(v): return A.U64(v.as_long())
    if z3.is_bool(v): return z3.is_true(v)
    if z3.is_string(v): return A.Str(v.as_string())
    if z3.is_fp(v) and z3.is_fp_value(v):
        return _fp_num(v)
    if z3.is_seq(v):
        L = z3.simplify(z3.Length(v)).as_long()
        return [_model_val(smt, z3.simplify(v[i])) for i in range(L)]
    return None


def _cex(smt, model):
    import struct
    out = {}
    for n, t in smt.fn.params:
        try:
            if smt.sort(t) == z3.Float64():
                # evaluate the IEEE bit pattern: plain eval of an FP const can yield a
                # non-numeral default (+0.0) that `_fp_num` cannot read back
                bv = model.eval(z3.fpToIEEEBV(smt.env[n]), model_completion=True)
                if not isinstance(bv, z3.BitVecNumRef):
                    return None
                av = struct.unpack("<d", struct.pack("<Q", bv.as_long()))[0]
            else:
                av = _model_val(smt, model.eval(smt.env[n], model_completion=True))
        except Exception:
            return None
        if av is None: return None
        out[n] = A.vshow(av)
    return out


# ------------------------------------------------------------ counterexample replay (P0-1.2)

def _unquote(s):
    """Inverse of `ax_quote` (only \\ \" \n \t are escapes)."""
    if not (len(s) >= 2 and s[0] == '"' and s[-1] == '"'):
        return s
    out, i = [], 1
    while i < len(s) - 1:
        c = s[i]
        if c == "\\" and i + 1 < len(s) - 1:
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(c); i += 1
    return "".join(out)


def _split_top(s):
    parts, depth, cur, quoted, skip = [], 0, [], False, False
    for c in s:
        if quoted or c == '"':  # v0.108: blanks and brackets in strings are no structure
            cur.append(c)
            if skip: skip = False
            elif c == "\\": skip = True
            elif c == '"': quoted = not quoted
            continue
        if c == "(": depth += 1
        elif c == ")": depth -= 1
        if c.isspace() and depth == 0:
            if cur: parts.append("".join(cur)); cur = []
        else:
            cur.append(c)
    if cur: parts.append("".join(cur))
    return parts


def cex_val(s, t):
    """Parse a `vshow`-rendered counterexample value back into an interpreter value."""
    if s is None: return None
    if t == "Int": return n if -2**63 <= (n := int(s)) < 2**63 else None  # v0.108: there is no such Int; elements of lists have no bounds in z3
    if t == "U64": return A.U64(int(s))
    if t == "Float": return float(s)
    if t == "Bool": return s == "true"
    if t == "Str": return _unquote(s)
    if isinstance(t, tuple) and t[0] == "List":
        s = s.strip()
        if s == "(nil ?)": return []
        if s.startswith("(list ") and s.endswith(")"):
            xs = [cex_val(x, t[1]) for x in _split_top(s[len("(list "):-1])]
            return None if any(x is None for x in xs) else xs
        return None
    if isinstance(t, tuple) and t[0] in ("Adt", "Option") and s[:1] == "(" and s[-1:] == ")":  # v0.108
        name, *parts = _split_top(s[1:-1])
        for c, fs in fields_of(t):
            if len(fs) == len(parts) and name == A.shown_name(c):
                xs = [cex_val(x, ft) for x, (_, ft) in zip(parts, fs)]
                return None if any(x is None for x in xs) else A.Con(c, xs)
    return None


FIX_HINTS = [
    ("fails if:", "the conditions of `fails if` must hold in exactly those cases in which the function fails"),
    # ToDo R10: for every obligation kind, a one-line hint an LLM can turn into an edit
    ("fdiv", "add `requires d != 0` to every path that reaches this division"),
    ("quot", "add `requires d != 0` to every path that reaches this division"),
    ("rem", "add `requires d != 0` to every path that reaches this division"),
    ("div", "add `requires d != 0` to every path that reaches this division"),
    ("mod", "add `requires d != 0` to every path that reaches this division"),
    ("divisor", "add `requires d != 0` to every path that reaches this division"),
    ("get", "add `requires i >= 0 && i < xs.len()` (or the domain) to reach this indexing"),
    ("index", "add `requires i >= 0 && i < xs.len()` (or the domain) to reach this indexing"),
    ("invariant of its type", "add a `requires` that makes the invariant hold, or compute the fields that it mentions together"),
    ("overflow", "add Int bounds to the requires/domain so the arithmetic cannot overflow"),
    ("relies on unproved", "prove the callee first (its contract is what the caller may assume)"),
    ("loop invariant", "add an `invariant` clause that describes the loop's accumulated state"),
    ("invariant", "add an `invariant` clause that describes the loop's accumulated state"),
    ("decreases", "add a `decreases` measure that strictly shrinks each iteration"),
    ("recursive", "restructure the recursion so a parameter strictly decreases"),
    ("non-nan", "add `requires !is_nan(x)` for every Float parameter"),
    ("shift", "add `requires 0 <= n && n < 64` to bound the shift amount"),
]


def fix_hint(what):
    """A fix hint for an obligation's description, or None."""
    w = str(what).lower()
    for key, hint in FIX_HINTS:
        if key in w:
            return hint
    return None


def _replay_fails(fn, mod, cex):
    """Soundness gate (ToDo P0-1.2): (True, err) iff the counterexample really fails in the
    interpreter — err is the raised AxError (code + path) for the R10 report. (False, "timeout")
    when the replay ran over its 2 s budget (R.2 F24), (False, "passed") when this input is really
    no counterexample: the call came to its end, or the input is not allowed (v0.113). (False, None):
    not known. Side-effecting functions are skipped (replaying them would run the effect)."""
    import signal
    if set(getattr(fn, "effects", None) or ()) - {"fail"}:  # v0.111: a failure is no mistake, `call` checks whether it was announced
        return False, None
    inst = {tp: "Int" for tp in getattr(fn, "type_params", [])}
    args = []
    for (p, t) in fn.params:
        v = cex_val(cex.get(p), A.subst(inst, t))
        if v is None:
            return False, None  # cannot replay -> do not claim "refuted"
        args.append(v)
    if not all(A.valid(mod, v) for v in args): return False, "passed"  # v0.109: no program can make this value
    old = signal.signal(signal.SIGALRM, A._alarm)
    try:
        A.arm(2.0)  # a huge counterexample must not hang the replay
        try:
            it = A.Interp(mod)
            env = {p: v for (p, _), v in zip(fn.params, args)}
            if not all(it.ev(r, env, "") for r in fn.requires):
                return False, "passed"  # the cex does not even satisfy the requires: not a counterexample
            try: it.call(fn.name, args)
            except A.AxFail: pass  # a failure that the signature announces
            return False, "passed"
        except A.AxError as err:
            return True, err
        except A._Slow:
            return False, "timeout"  # R.2 F24: not confirmed, not disproved (machine-load dependent)
        except Exception:
            return False, None
    finally:
        A.disarm()
        signal.signal(signal.SIGALRM, old)


def _gate(st, cex, fn, mod):
    """Apply the replay gate to a `refuted` result; if the cex does not fail, honest "unknown".
    A refuted cex that survives the replay carries the R10 report fields: the failing obligation,
    its fix hint, and the replay's error code + path (the caller turns the path into a line)."""
    if st != "refuted":
        return st, cex
    ok, err = _replay_fails(fn, mod, cex or {})
    if ok:
        if err is not None:
            cex = {**cex, "_error": err.d.get("code"), "_path": err.d.get("path")}
        return "refuted", cex
    if err == "timeout":
        return "unknown", "counterexample replay timeout (over 2 s): neither confirmed nor spurious"
    return "unknown", "counterexample did not fail on replay (spurious or unreachable state)"


def _verify(smt, ctx, obls, ensures, timeout, assume=()):
    """ctx/obls/ensures: lists of z3 bools / obligation entries. Ensures have `result` substituted.
    `assume` holds the proved callees' ensures (ToDo R5) — part of every check's context.
    Every obligation entry in `obls` is marked discharged only when it is proved (ToDo R1):
    a proved result with an undischarged obligation is a prover bug and becomes `internal:`."""
    ctx2 = [*ctx, *assume]
    for o in obls:
        cond = o["cond"] if isinstance(o, dict) else o
        r, cex = _solve_refute(smt, [*ctx2, z3.Not(cond)], timeout)
        if r == "refuted":
            smt.last_fail = o  # ToDo R10: the report names the obligation that failed
            return "refuted", cex
        if r == "unknown": return "unknown", cex or "solver timeout on an obligation"
        if isinstance(o, dict):
            o["discharged"] = True
        ctx2.append(cond)  # v0.115: proved, so what is promised after it can be used for the next one
    for i, en in enumerate(ensures):
        r, cex = _solve_refute(smt, [*ctx2, *(o["cond"] if isinstance(o, dict) else o for o in obls),
                                     z3.Not(en)], timeout)
        if r == "refuted":
            # ToDo R10: name the failed ensures (the loop/induct callers pass their own check lists;
            # when the list is the function's ensures the source text is available)
            what = None
            if hasattr(smt, "fn") and ensures and len(ensures) == len(getattr(smt.fn, "ensures", [])) \
                    and i < len(smt.fn.ensures):
                what = f"ensures: {show(smt.fn.ensures[i])}"
            smt.last_fail = {"what": what or f"ensures {i + 1}"}
            return "refuted", cex
        if r == "unknown": return "unknown", cex or "solver timeout on an ensures"
    return "proved", None


def _check(s):
    """z3's plain engine raises an error where the usual one says `unknown`: a list that it would have to unfold further."""
    try: return s.check()
    except z3.Z3Exception as e:
        if "max unfolding" in str(e): return z3.unknown
        raise


def _same_input(smt, m, cex):
    """Is the input that was run the one of the model? It went through its text (v0.113)."""
    import math, struct
    try:
        for p, t in smt.fn.params:
            v, term = cex_val(cex[p], A.subst(smt.inst, t)), smt.env[p]
            if isinstance(v, float):
                bits = m.eval(z3.fpToIEEEBV(term), model_completion=True).as_long()
                if math.isnan(v): same = bits & (1 << 63) - 1 > 0x7FF << 52
                else: same = bits == struct.unpack("<Q", struct.pack("<d", v))[0]
            else: same = z3.is_true(m.eval(term == concrete(v, term.sort()), model_completion=True))
            if not same: return False
        return True
    except Exception: return False


def _solve_refute(smt, conds, timeout):
    """Solve `conds` for a counterexample that *really* fails in the interpreter (ToDo P0-1.2):
    the model is replayed and, if the replay passes, the parameter assignment is blocked and the
    solver asked again, so a "refuted" always carries a real counterexample.
    v0.113: if nothing is left then, this is a proof only if every input that was blocked really ran without a failure."""
    s = z3.Solver(); s.set("timeout", int(timeout * 1000)); s.add(*smt.assume, *conds)
    r = s.check()
    if r == z3.unknown:  # v0.111: z3 4.9 gives up on `n > 5` with `n + 1` out of range; its other engine answers at once
        s = z3.SimpleSolver(); s.set("timeout", int(min(timeout, 1) * 1000)); s.add(*smt.assume, *conds)
        r = _check(s)
    if r == z3.unsat:
        if WATCH: WATCH(smt, s, [])
        return "proved", None
    if r == z3.unknown: return "unknown", None
    open_, ran = None, []  # why an input that was blocked may still be a counterexample; the inputs that are none
    for _ in range(3):
        m = s.model()
        # Z3 occasionally hands back a junk FP model that does not satisfy the constraints
        # (e.g. x = +0.0 for `fpNeg(x) != x`); treat it like an unreplayable cex and re-solve.
        cex = _cex(smt, m)
        valid = False
        try:
            valid = z3.is_true(m.eval(z3.And(*conds), model_completion=True))
        except Exception:
            valid = False
        failed, why = _replay_fails(smt.fn, smt.mod, cex) if cex else (False, None)  # (ok, err) since v0.75
        if valid and failed: return "refuted", cex
        if why != "passed" or not _same_input(smt, m, cex):
            shown = ", ".join(f"{p} = {x[:60]}" for p, x in (cex or {}).items())
            open_ = open_ or ("counterexample replay timeout (over 2 s)" if why == "timeout" else "a possible counterexample could not be run") + (f": {shown}" if shown else "")
        else: ran.append(cex)
        block = _block_clause(smt, m)
        if not block:
            return "unknown", "no replayable counterexample found"
        s.add(z3.Not(z3.And(*block)))
        r = _check(s)
        if r == z3.unsat:
            if WATCH and not open_: WATCH(smt, s, ran)
            return ("unknown", open_) if open_ else ("proved", None)
        if r == z3.unknown: return "unknown", open_
    # last resort: a *small* counterexample (minimize |params|) often replays when the solver's
    # default model keeps landing in extreme regions where the contract happens to hold
    try:
        o = z3.Optimize(); o.set("timeout", int(timeout * 1000)); o.add(*smt.assume, *conds)
        for (p, _) in smt.fn.params:
            v = smt.env[p]
            if z3.is_int(v): o.minimize(_abs(v))
            elif z3.is_bv(v): o.minimize(z3.BV2Int(v, is_signed=False))
        if o.check() == z3.sat:
            cex = _cex(smt, o.model())
            if cex and _replay_fails(smt.fn, smt.mod, cex)[0]:
                return "refuted", cex
    except Exception:
        pass
    return "unknown", open_ or "no replayable counterexample found"


def _block_clause(smt, m):
    """An equality clause per parameter describing the model's assignment; Float params are blocked
    by their IEEE bit pattern (`fpToIEEEBV`), which also handles NaN (p == NaN blocks nothing)."""
    terms = []
    for (p, t) in smt.fn.params:
        if smt.sort(t) == z3.Float64():
            bv = m.eval(z3.fpToIEEEBV(smt.env[p]), model_completion=True)
            if not isinstance(bv, z3.BitVecNumRef):
                return []
            terms.append(z3.fpToIEEEBV(smt.env[p]) == bv)
        else:
            terms.append(smt.env[p] == m.eval(smt.env[p], model_completion=True))
    return terms


def _scan_strs(e, out):
    """Collect every string literal in an expression tree (for the SMT character-range guard)."""
    if isinstance(e, A.Str):
        out.append(str(e))
    elif isinstance(e, list):
        for x in e:
            _scan_strs(x, out)
    elif isinstance(e, tuple):
        for x in e:
            _scan_strs(x, out)


def z3_prove(fn, mod, timeout=5, proved=None):
    """Return ("proved", None), ("refuted", cex dict), or ("unknown", reason).
    `proved` (ToDo R5): the set of already-proved functions whose contracts may be assumed at
    call sites; any call to a function outside it answers unknown ("relies on unproved g")."""
    if z3 is None:
        return "unknown", Z3_REASON or "z3 not installed"
    # SMT-LIB strings only hold code points up to 0x2FFFF; Python strings go to 0x10FFFF. A literal
    # at or above 0x20000 cannot be compared soundly, so refuse the whole function (ToDo R1 item g).
    for src in (fn.body, *fn.contracts()):
        lits = []
        _scan_strs(src, lits)
        if any(ord(ch) >= 0x20000 for s in lits for ch in s):
            return "unknown", "string literal above the SMT-LIB character range (code point >= 0x20000)"
    fn = A.Fn(**{**fn.__dict__, "body": positional(fn.body, mod), "requires": [positional(x, mod) for x in fn.requires], "ensures": [positional(x, mod) for x in fn.ensures], "fails": [positional(x, mod) for x in fn.fails]})
    smt = SMT(fn, mod)
    smt.proved = set(proved or ())
    ret = A.subst(smt.inst, fn.ret)
    if smt.sort(ret) is None:  # v0.108: also lists, tuples, records, sum types and Option
        return "unknown", f"unsupported return type {A.tstr(ret)}"
    # No `ensures` is fine (ToDo R5): "proved" then means total — every obligation holds under the
    # requires — and a caller may assume nothing about the result but the callee's requires.
    if smt.vars() is None:
        return "unknown", smt.unsupported
    if A._self_calls(fn.body, fn.name, []):
        if "fail" in fn.effects: return "unknown", "a recursion that may fail"
        st, cex = _z3_induct(fn, mod, smt, timeout)
    else:
        st, cex = _z3_body(fn, mod, smt, timeout)
    st, cex = _gate(st, cex, fn, mod)
    if st == "proved":
        undischarged = [o for o in smt.obl if not o.get("discharged")]
        if undischarged:
            return "unknown", f"internal: unverified obligation: {undischarged[0]['what']}"
        if getattr(fn, "type_params", []):
            return "unknown", "generic: the Int instantiation is not a proof for all types"
        return "proved", None
    if st == "refuted" and smt.last_fail is not None:  # ToDo R10: the failing obligation + its fix
        what = smt.last_fail.get("what") if isinstance(smt.last_fail, dict) else None
        cex = {**(cex or {}), "_obligation": what, "_fix": fix_hint(what)}
    return st, cex


def _z3_body(fn, mod, smt, timeout):
    obl0 = len(smt.obl)
    req = [smt.bool(r) for r in fn.requires]
    if any(r is None for r in req):
        return "unknown", "unsupported requires"
    if len(smt.obl) > obl0:
        return "unknown", "partial operation in requires"
    reqz = z3.And(*req) if req else z3.BoolVal(True)
    fails_assume = []
    if fn.fails:  # v0.111: evaluated before the body
        as_f = len(smt.call_assume); due = smt.bool(["or", *fn.fails])
        if due is None: return "unknown", smt.unsupported or "unsupported `fails if`"
        fails_assume = smt.call_assume[as_f:]
        st, cex = _verify(smt, [reqz], smt.obl[obl0:], [], timeout, assume=fails_assume)
        if st != "proved": return st, cex
        smt.fails = due
    # A path that is merely `unknown` (e.g. its only counterexamples are spurious because a callee's
    # contract is weak) must not hide a real refutation on a later path: remember the first unknown
    # and keep going; a refutation anywhere wins, otherwise the function is unknown.
    first_unknown = None
    for steps, res_expr in smt._paths(fn.body):
        # every path condition's obligations are verified under its own prefix (ToDo R1)
        pc, pc_assume = [], [*fails_assume]
        smt.alive = []
        for prefix, c_expr, pol in steps:
            obl_c = len(smt.obl)
            as_c = len(smt.call_assume)
            cz = smt.bool(c_expr)
            if cz is None:
                return "unknown", smt.unsupported or "unsupported path condition"
            st, cex = _verify(smt, [reqz, *pc], smt.obl[obl_c:], [], timeout,
                              assume=[*pc_assume, *smt.call_assume[as_c:]])
            if st != "proved":
                break
            pc.append(cz if pol else z3.Not(cz))
            pc_assume += smt.call_assume[as_c:]
        else:
            st = "proved"
        if st == "refuted":
            return st, cex
        if st != "proved":
            first_unknown = first_unknown or (st, cex)
            continue
        # peel `let` bindings off the result expression (loops live under them)
        lets, core = [], res_expr
        while isinstance(core, list) and core and (core[0] == "let" and len(core) == 4 or core[0] == "do" and len(core) == 3):
            lets.append((core[1], core[2]) if core[0] == "let" else (None, core[1])); core = core[-1]
        if isinstance(core, list) and core and core[0] == "loop":
            if "fail" in fn.effects: first_unknown = first_unknown or ("unknown", "a loop in a function that may fail"); continue
            st, cex = _z3_loop(fn, mod, smt, timeout, lets, core, [reqz, *pc],
                               assume=pc_assume)
            if st == "refuted":
                return st, cex
            if st != "proved":
                first_unknown = first_unknown or (st, cex)
            continue
        obl1 = len(smt.obl)
        as1 = len(smt.call_assume)
        for c in smt.nan_obl:  # the contract must imply non-NaN Float inputs
            smt.obligation(c, "Float parameter is non-NaN (a NaN input breaks ==)")
        rv = smt.val(res_expr, smt.sort(fn.ret))
        if rv is None:
            return "unknown", smt.unsupported or "unsupported body expression"
        if smt.fails is not None: smt.obligation(z3.Not(smt.fails), "fails if: it returns, although a condition holds")
        obls = smt.obl[obl1:]
        assumes = smt.call_assume[as1:]
        saved = smt.env.get("result"); smt.env["result"] = rv
        obl_ens = len(smt.obl)
        as_ens = len(smt.call_assume)
        ens = [smt.bool(en) for en in fn.ensures]
        ens_obls = smt.obl[obl_ens:]  # evaluating an ensures can raise, too (ToDo R1)
        ens_assume = smt.call_assume[as_ens:]
        if saved is None: smt.env.pop("result", None)
        else: smt.env["result"] = saved
        if any(en is None for en in ens):
            return "unknown", smt.unsupported or "unsupported ensures"
        if smt.alive: ens = [z3.Implies(z3.And(*smt.alive), en) for en in ens]
        status, cex = _verify(smt, [reqz, *pc], obls + ens_obls, ens, timeout,
                              assume=[*pc_assume, *assumes, *ens_assume])
        if status == "refuted":
            return status, cex
        if status != "proved":
            first_unknown = first_unknown or (status, cex)
    return first_unknown or ("proved", None)


def _decrease(fn, cond, step):
    """Structural-decrease parameter of a recursion: (name, is_int) or None."""
    if not (isinstance(cond, list) and len(cond) == 3 and cond[0] == "=" and cond[2] == 0):
        return None
    tgt = cond[1]
    if isinstance(tgt, list) and len(tgt) == 2 and tgt[0] == "len" and isinstance(tgt[1], A.Sym):
        xs = str(tgt[1])
        if xs in [n for n, t in fn.params if isinstance(t, tuple) and t[0] == "List"]:
            return xs, False
    if isinstance(tgt, A.Sym):
        n = str(tgt)
        if n in [name for name, t in fn.params if t == "Int"]:
            return n, True
    return None


def subst_loop(node, new):
    """The same for a loop: the variables it declares are new names (the checker allows no shadowing), so only their types and the names stay."""
    return [node[0], *([c[0], *([v[0], v[1], subst(v[2], new)] for v in c[1:])] if c[0] == "vars" else [c[0], *([v[0], subst(v[1], new)] for v in c[1:])] if c[0] == "with"
                       else [c[0], *(subst(x, new) for x in c[1:])] for c in node[1:])] if new else node


def _z3_loop(fn, mod, smt, timeout, lets, node, ctx, assume=()):
    """Verify a `(loop ...)` result expression under the path context `ctx` (list of z3 bools).
    `assume` carries the proved callees' ensures from outside the loop (ToDo R5).

    Every check is universal over an arbitrary iteration state V (fresh consts), so it covers all
    reachable states: initiation (the interpreter checks invariants at iteration 0), the obligations
    of the invariant/until/measure/next/result expressions, preservation, termination, and the exit
    ensures. A loop without `invariant` clauses can still be refuted (exit check over all states)
    but not proved, mirroring the interpreter's own guarantees."""
    asms = list(assume)
    late = {}  # v0.108: variables such as `None`, whose type the loop tells
    for n, e in lets:
        e = subst(e, late); smt.untyped = False
        obl_let = len(smt.obl)
        as_let = len(smt.call_assume)
        v = smt.val(e)
        if v is None and not (n is not None and smt.untyped and smt.bare(e)):
            return "unknown", smt.unsupported or "unsupported let binding before loop"
        st, cex = _verify(smt, ctx, smt.obl[obl_let:], [], timeout,  # ToDo R1: let obligations
                          assume=asms + smt.call_assume[as_let:])
        if st != "proved":
            return st, cex
        asms += smt.call_assume[as_let:]
        if v is None: late[n] = e
        elif n is not None: smt.env[n] = v
    node = subst_loop(node, late)
    lvars, cl = A.loop_parts(node, "")
    names = [n for n, _, _, _ in lvars]
    invs = cl.get("invariant", (0, []))[1]
    dec = cl["decreases"][1][0]
    if A.unchecked(dec):  # v0.94 (`prove` already stops before this; direct callers must not get past it)
        return "unknown", "termination is unchecked: the loop has no decreases measure"
    until = cl["until"][1][0]
    ws = cl.get("with", (0, []))[1]
    nexts = cl["next"][1]
    res = cl["result"][1][0]

    def set_vars(mapping):
        saved = [(n, smt.env.get(n)) for n in names]
        smt.env.update(mapping)
        return saved

    def restore(saved):
        for n, v in saved:
            if v is None: smt.env.pop(n, None)
            else: smt.env[n] = v

    # ---- initiation (the interpreter checks invariants at iteration 0) ----
    obl0 = len(smt.obl)
    as0 = len(smt.call_assume)
    for c in smt.nan_obl:  # the contract must imply non-NaN Float inputs
        smt.obligation(c, "Float parameter is non-NaN (a NaN input breaks ==)")
    inits = {}
    for (n, t, init, _) in lvars:
        try: want = smt.sort(A.parse_type(t, "", list(getattr(fn, "type_params", []))))
        except A.AxError: want = None
        iv = smt.val(init, want)
        if iv is None:
            return "unknown", smt.unsupported or "unsupported loop init"
        inits[n] = iv
    init_obls = smt.obl[obl0:]
    asms += smt.call_assume[as0:]
    saved0 = set_vars(inits)
    obl_inv0 = len(smt.obl)
    as_inv0 = len(smt.call_assume)
    inv0 = [smt.bool(x) for x in invs]
    inv0_obls = smt.obl[obl_inv0:]  # ToDo R1: evaluating the invariant at iteration 0 can raise, too
    restore(saved0)
    if any(x is None for x in inv0):
        return "unknown", smt.unsupported or "unsupported invariant"
    st, cex = _verify(smt, ctx, init_obls + inv0_obls, inv0, timeout,
                      assume=asms + smt.call_assume[as_inv0:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as_inv0:]
    # ---- arbitrary iteration state V (fresh consts: "for all states") ----
    vc = {n: smt.fresh(iv.sort(), "lv") for n, iv in inits.items()}
    # loop variables are i64 values in the interpreter; bound the arbitrary state the same way
    vb = [b for v in vc.values() for b in smt.known(v, lengths=False)]
    saved1 = set_vars(vc)
    obl1 = len(smt.obl)
    as1 = len(smt.call_assume)
    invV = [smt.bool(x) for x in invs]
    obl_inv = smt.obl[obl1:]
    if any(x is None for x in invV):
        return "unknown", smt.unsupported or "unsupported invariant"
    inv_ctx = [*ctx, *invV, *vb, *asms, *smt.call_assume[as1:]]
    st, cex = _verify(smt, [*ctx, *invV, *vb], obl_inv, [], timeout,
                      assume=asms + smt.call_assume[as1:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as1:]
    obl2 = len(smt.obl)
    as2 = len(smt.call_assume)
    un = smt.bool(until)
    obl_until = smt.obl[obl2:]
    if un is None:
        return "unknown", smt.unsupported or "unsupported until"
    st, cex = _verify(smt, inv_ctx, obl_until, [], timeout,
                      assume=smt.call_assume[as2:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as2:]
    pos = [*inv_ctx, z3.Not(un)]  # the loop continues
    obl3 = len(smt.obl)
    as3 = len(smt.call_assume)
    m = smt.val(dec)
    obl_dec = smt.obl[obl3:]
    if m is None:
        return "unknown", smt.unsupported or "unsupported decreases"
    st, cex = _verify(smt, pos, obl_dec, [], timeout, assume=smt.call_assume[as3:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as3:]
    for wn, wx in ws:  # `with` bindings are sequential
        obl_with = len(smt.obl)
        as_with = len(smt.call_assume)
        wv = smt.val(wx)
        if wv is None:
            return "unknown", smt.unsupported or "unsupported with"
        st, cex = _verify(smt, pos, smt.obl[obl_with:], [], timeout,  # ToDo R1: with obligations
                          assume=smt.call_assume[as_with:])
        if st != "proved":
            return st, cex
        asms += smt.call_assume[as_with:]
        smt.env[wn] = wv
    obl4 = len(smt.obl)
    as4 = len(smt.call_assume)
    vp = [smt.val(nx, inits[n].sort()) for n, nx in zip(names, nexts)]
    obl_next = smt.obl[obl4:]
    restore(saved1)  # drop the V bindings; `with` names stay (the result cannot reference them)
    if any(v is None for v in vp):
        return "unknown", smt.unsupported or "unsupported next"
    st, cex = _verify(smt, pos, obl_next, [], timeout, assume=smt.call_assume[as4:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as4:]
    # ---- preservation + termination at V' (their obligations are verified here, not dropped) ----
    saved2 = set_vars(dict(zip(names, vp)))
    obl5 = len(smt.obl)
    as5 = len(smt.call_assume)
    invP = [smt.bool(x) for x in invs]
    mp = smt.val(dec)
    state_obls = smt.obl[obl5:]  # ToDo R1: obligations of inv/dec at V' were deleted before
    restore(saved2)
    if any(x is None for x in invP) or mp is None:
        return "unknown", smt.unsupported or "unsupported next state"
    st, cex = _verify(smt, pos, state_obls, [*invP, m >= 0, mp < m], timeout,
                      assume=smt.call_assume[as5:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as5:]
    # ---- exit: inv ∧ until ==> ensures[result := res] ----
    exit_ctx = [*inv_ctx, un]
    saved3 = set_vars(vc)
    obl6 = len(smt.obl)
    as6 = len(smt.call_assume)
    rv = smt.val(res, smt.sort(fn.ret))
    obl_res = smt.obl[obl6:]
    restore(saved3)
    if rv is None:
        return "unknown", smt.unsupported or "unsupported loop result"
    st, cex = _verify(smt, exit_ctx, obl_res, [], timeout, assume=smt.call_assume[as6:])
    if st != "proved":
        return st, cex
    asms += smt.call_assume[as6:]
    saved = smt.env.get("result"); smt.env["result"] = rv
    obl_ens = len(smt.obl)
    as_ens = len(smt.call_assume)
    ens = [smt.bool(en) for en in fn.ensures]
    ens_obls = smt.obl[obl_ens:]  # evaluating an ensures can raise, too (ToDo R1)
    if saved is None: smt.env.pop("result", None)
    else: smt.env["result"] = saved
    if any(en is None for en in ens):
        return "unknown", smt.unsupported or "unsupported ensures"
    return _verify(smt, exit_ctx, ens_obls, ens, timeout, assume=smt.call_assume[as_ens:])


def _z3_induct(fn, mod, smt, timeout):
    body = fn.body
    if not (isinstance(body, list) and len(body) == 4 and body[0] == "if"):
        return "unknown", "induction needs a top-level if"
    cond, base, step = body[1], body[2], body[3]
    dec = _decrease(fn, cond, step)
    if dec is None:
        return "unknown", "no structural decrease (need a len(xs)==0 / n==0 base and slice / n-1 step)"
    xs, is_int = dec
    if A._self_calls(cond, fn.name, []) or A._self_calls(base, fn.name, []):
        return "unknown", "self-call outside the step"
    obl0 = len(smt.obl)
    req = [smt.bool(r) for r in fn.requires]
    if any(r is None for r in req) or len(smt.obl) > obl0:
        return "unknown", "unsupported requires"
    reqz = z3.And(*req) if req else z3.BoolVal(True)
    c0 = smt.bool(cond)
    if c0 is None:
        return "unknown", "unsupported base condition"
    # ---- base case: reqz ∧ cond ----
    obl1 = len(smt.obl)
    as_base = len(smt.call_assume)
    for c in smt.nan_obl:  # the contract must imply non-NaN Float inputs
        smt.obligation(c, "Float parameter is non-NaN (a NaN input breaks ==)")
    bv = smt.val(base, smt.sort(fn.ret))
    if bv is None: return "unknown", smt.unsupported or "unsupported base"
    base_obls = smt.obl[obl1:]
    base_assume = smt.call_assume[as_base:]
    saved = smt.env.get("result"); smt.env["result"] = bv
    obl_ens = len(smt.obl)
    as_ens = len(smt.call_assume)
    base_ens = [smt.bool(en) for en in fn.ensures]
    ens_obls = smt.obl[obl_ens:]  # evaluating an ensures can raise, too (ToDo R1)
    ens_assume = smt.call_assume[as_ens:]
    if saved is None: smt.env.pop("result", None)
    else: smt.env["result"] = saved
    if any(en is None for en in base_ens): return "unknown", smt.unsupported or "unsupported base ensures"
    st, cex = _verify(smt, [reqz, c0], base_obls + ens_obls, base_ens, timeout,
                      assume=[*base_assume, *ens_assume])
    if st != "proved": return st, cex
    # ---- step case: reqz ∧ ¬cond, per path; any number of self-calls (ToDo R14) ----
    pos0 = [reqz, z3.Length(smt.env[xs]) >= 1] if not is_int else [reqz, smt.env[xs] != 0]
    if is_int:
        # termination: an Int-decrease step must stay non-negative, or the recursion diverges
        st, cex = _verify(smt, pos0, [], [smt.env[xs] >= 1], timeout)
        if st != "proved": return st, cex
    smt.induct = {"xs": xs, "is_int": is_int}  # self-calls become induction-hypothesis calls
    try:
        return _z3_induct_steps(fn, smt, step, pos0, timeout)
    finally:
        smt.induct = None


def _z3_induct_steps(fn, smt, step, pos0, timeout):
    """The step case of _z3_induct, per path: every self-call (in a path condition or in the
    result, guarded or not, any number of them) is an induction-hypothesis call (ToDo R14,
    SMT.self_call_val)."""
    for steps, res_expr in smt._paths(step):
        pc, pc_assume = [], []
        for prefix, c_expr, pol in steps:
            obl_c = len(smt.obl)
            as_c = len(smt.call_assume)
            cz = smt.bool(c_expr)
            if cz is None:
                return "unknown", smt.unsupported or "unsupported path condition"
            st, cex = _verify(smt, [*pos0, *pc], smt.obl[obl_c:], [], timeout,
                              assume=[*pc_assume, *smt.call_assume[as_c:]])
            if st != "proved":
                return st, cex
            pc.append(cz if pol else z3.Not(cz))
            pc_assume += smt.call_assume[as_c:]
        pos = [*pos0, *pc]
        obl2 = len(smt.obl)
        as2 = len(smt.call_assume)
        sv = smt.val(res_expr, smt.sort(fn.ret))
        if sv is None: return "unknown", smt.unsupported or "unsupported step"
        step_obls = smt.obl[obl2:]
        step_assume = smt.call_assume[as2:]
        saved = smt.env.get("result"); smt.env["result"] = sv
        obl_ens = len(smt.obl)
        as_ens = len(smt.call_assume)
        step_ens = [smt.bool(en) for en in fn.ensures]
        ens_obls = smt.obl[obl_ens:]  # evaluating an ensures can raise, too (ToDo R1)
        ens_assume = smt.call_assume[as_ens:]
        if saved is None: smt.env.pop("result", None)
        else: smt.env["result"] = saved
        if any(en is None for en in step_ens): return "unknown", smt.unsupported or "unsupported step ensures"
        st, cex = _verify(smt, pos, step_obls + ens_obls, step_ens, timeout,
                          assume=[*pc_assume, *step_assume, *ens_assume])
        if st != "proved": return st, cex
    return "proved", None
