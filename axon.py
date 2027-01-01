#!/usr/bin/env python3
"""Axon prototype: parser, type/effect checker, interpreter with contracts,
content hasher, property tester and optional renderer. No dependencies."""
import difflib, functools, hashlib, json, math, os, random, re, signal, sys, time

sys.setrecursionlimit(4000000)  # Interp.MAX_DEPTH calls of up to ~40 Python frames each (ToDo P2-5)


class Sym(str): pass
class Str(str): pass


class AxError(Exception):
    def __init__(self, code, msg, path=None, fix=None, **extra):
        super().__init__(msg)
        self.d = {"code": code, "message": msg}
        if path is not None: self.d["path"] = path
        if fix: self.d["fix"] = fix
        self.d.update(extra)


class AxFail(Exception):
    """Raised by the explicit (fail msg) effect; `.value` is the payload: a Str for
    untyped `(effects fail)`, or a value of the declared fail type for `(effects (fail T))`."""
    def __init__(self, value): self.value = value; super().__init__(value)


# ---------------------------------------------------------------- parsing

# Float literal grammar, same as the surface lexer: digits with a fraction and/or an exponent. Python's
# float() alone would also accept identifiers such as `inf`, `nan` or `Infinity`.
_U64_RE = re.compile(r"(0[xX][0-9a-fA-F][0-9a-fA-F_]*|\d[\d_]*)u64")
_FLOAT_RE = re.compile(r"[+-]?\d[\d_]*(\.\d[\d_]*([eE][+-]?\d+)?|[eE][+-]?\d+)")


def _float_literal(text, line=None):
    """The value of a float literal; a literal that rounds to infinity is a syntax error."""
    v = float(text.replace("_", ""))
    if v in (float("inf"), float("-inf")):
        raise AxError("E_PARSE", f"float literal {text} is out of range (beyond ±1.8e308)", line=line,
                      fix="use a finite literal")
    return v


def u64_literal(digits, line=None, code="E_PARSE"):
    """The value of a `...u64` literal (decimal or hex digits, without the suffix)."""
    v = int(digits.replace("_", ""), 16 if digits[:2] in ("0x", "0X") else 10)
    if v > _M64:
        raise AxError(code, f"u64 literal {digits}u64 is out of range (max 18446744073709551615)", line=line)
    return U64(v)


def _i64_lit(v, line, shown):
    """Integer literals are 64-bit signed in every backend: out-of-range is a load-time error,
    the same one the transpiler raises (ToDo P0-2)."""
    if not I64_MIN <= v <= I64_MAX:
        raise AxError("E_RUST_RANGE", f"integer literal {shown} does not fit in i64 (Int is 64-bit signed)",
                      line=line, fix="for unsigned 64-bit (wrapping) arithmetic use the U64 type and a "
                                    "u64 literal, e.g. 0xcbf29ce484222325u64")
    return v


def _atom(w, line=None):
    if w == "true": return True
    if w == "false": return False
    if _U64_RE.fullmatch(w): return u64_literal(w[:-3], line)
    if w.startswith("0x") or w.startswith("0X"):
        try: return _i64_lit(int(w, 16), line, w)
        except ValueError: return Sym(w)
    try: return _i64_lit(int(w), line, w)
    except ValueError:
        return _float_literal(w, line) if _FLOAT_RE.fullmatch(w) else Sym(w)


def tokenize(src):
    toks, i, line = [], 0, 1
    while i < len(src):
        c = src[i]
        if c == "\n": line += 1; i += 1
        elif c.isspace(): i += 1
        elif c == ";":
            while i < len(src) and src[i] != "\n": i += 1
        elif c in "()": toks.append((c, line)); i += 1
        elif c == '"':
            j, buf = i + 1, []
            while j < len(src) and src[j] != '"':
                if src[j] == "\\" and j + 1 < len(src):
                    j += 1; buf.append({"n": "\n", "t": "\t"}.get(src[j], src[j]))
                else: buf.append(src[j])
                j += 1
            if j >= len(src): raise AxError("E_PARSE", "unterminated string", line=line)
            toks.append((Str("".join(buf)), line)); i = j + 1
        else:
            j = i
            while j < len(src) and not src[j].isspace() and src[j] not in '();"': j += 1
            toks.append((_atom(src[i:j], line), line)); i = j
    return toks


def _is(t, ch): return type(t) is str and t == ch


def parse(src):
    toks, pos = tokenize(src), 0
    stack = []  # line number of each currently-open '('

    def read():
        nonlocal pos
        if pos >= len(toks): raise AxError("E_PARSE", "unexpected end of input")
        t, line = toks[pos]; pos += 1
        if _is(t, "("):
            stack.append(line)
            out = []
            while True:
                if pos >= len(toks):
                    raise AxError("E_PARSE", f"missing ')' to close '(' opened at line {line}", line=line,
                                  fix="count the parentheses of this form: an opening '(' has no matching ')'")
                if _is(toks[pos][0], ")"): pos += 1; stack.pop(); return out
                out.append(read())
        if _is(t, ")"):
            raise AxError("E_PARSE", f"extra ')' at line {line}: every '(' before it is already closed", line=line,
                          fix="remove this ')' or add the missing '(' earlier in this form")
        return t

    forms = []
    while pos < len(toks): forms.append(read())
    return forms


def ax_quote(s):
    """Quote a string exactly as the Axon lexer reads it back (only \\, \", \n, \t are escapes)."""
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t") + '"'


def show(e):
    if isinstance(e, list): return "(" + " ".join(show(x) for x in e) + ")"
    if isinstance(e, bool): return "true" if e else "false"
    if isinstance(e, U64): return f"{int(e)}u64"
    if isinstance(e, Str): return ax_quote(e)
    return str(e)


def tuple_size(name):
    """How many values the builtin type or constructor `name` holds: 2 for Tuple__2; 0 for any other name (v0.107)."""
    return int(name[7:]) if name[:7] == "Tuple__" and name[7:].isdigit() else 0


RESULT, OK, ERR = "Result__0", "Ok__0", "Err__0"  # v0.111: the builtin type of `try f(x)`; the author writes and sees Result, Ok and Err


def shown_name(c):
    """The name of a constructor or type as values show it: without its module, `tuple` for a tuple, and `Ok` for the builtin Ok__0 (v0.111)."""
    return "tuple" if tuple_size(c) else c[:-3] if c in (RESULT, OK, ERR) else c.rpartition(".")[2] or c


def vshow(v, limit=None):
    if isinstance(v, Rope): v = v._flatten()
    if v is None: return "unit"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, str): return ax_quote(v)
    if isinstance(v, Con):
        # constructors are registered qualified (mod.Ctor, ToDo R6); values print the local name,
        # matching Rust's AxShow (the variant name inside its `pub mod`)
        return "(" + " ".join([shown_name(v.ctor)] + [vshow(x, limit) for x in v.fields]) + ")"
    if isinstance(v, FileHandle):
        return "(File)"
    if isinstance(v, list):
        if not v: return "(nil ?)"
        more = f" ...+{len(v) - limit} more" if limit and len(v) > limit else ""
        return "(list " + " ".join(vshow(x, limit) for x in v[:limit or len(v)]) + more + ")"
    return str(v)


def dshow(v):
    """Values inside diagnostics are truncated so errors stay small."""
    return vshow(v, 8)


# ---------------------------------------------------------------- types & module

BASE = {"Int", "Bool", "Str", "Unit", "Float", "U64"}
EFFECTS = {"io", "fail", "ffi", "clock", "random", "fs", "net"}
# v0.96: the outside world, answered by a world from axon_world.py: name -> (argument types, return type, effect).
# Like the library functions, a function of the module with the same name takes precedence.
WORLD = {"now_ms": ([], "Int", "clock"), "random_int": (["Int", "Int"], "Int", "random"),
         "read_file": (["Str"], ("Option", "Str"), "fs"), "write_file": (["Str", "Str"], "Bool", "fs"),
         "http_get": (["Str"], ("Option", "Str"), "net")}
OUTSIDE = EFFECTS - {"fail"}  # with one of these, equal arguments do not mean equal results
DEEP_NEST = 9  # nesting depth above which hand-written core is warned to use surface syntax

# User-defined sum types of the module being processed: {TypeName: {Ctor: [(field, type)]}}
TYPES = {}
CTORS = {}  # Ctor -> TypeName
TARITY = {}  # TypeName -> [type parameter names] (v0.66: generic sum types)
INVS = {}  # Ctor -> [invariant over its fields] (v0.109), only for constructors that have one
INV_MOD = {}  # {"mod": the module whose functions the invariants call}


class Con:
    """Runtime value of a user-defined type."""
    __slots__ = ("ctor", "fields")

    def __init__(self, ctor, fields): self.ctor, self.fields = ctor, tuple(fields)
    def __eq__(self, o): return isinstance(o, Con) and self.ctor == o.ctor and self.fields == o.fields
    def __hash__(self): return hash((self.ctor, self.fields))


class FileHandle:
    """Runtime value of the builtin resource type File (an open file)."""
    __slots__ = ("f",)

    def __init__(self, f): self.f = f


_M64 = (1 << 64) - 1
I64_MIN, I64_MAX = -(2**63), 2**63 - 1  # Int is 64-bit signed in every backend (ToDo P0-2)


def _i64(v, opmsg, path):
    """E_OVERFLOW with the exact message compiled Rust panics with (`overflow-checks = true`)."""
    if not I64_MIN <= v <= I64_MAX:
        raise AxError("E_OVERFLOW", opmsg, path)
    return v


class U64(int):
    """An unsigned 64-bit integer with C uint64_t / Rust wrapping-u64 semantics: + - * unary minus,
    bitwise ops and left shifts wrap modulo 2^64; right shift is logical; / and % are unsigned.
    Displayed in decimal (like Rust's to_string); as a literal it is written 123u64."""
    __slots__ = ()
    def __new__(cls, v): return int.__new__(cls, int(v) & _M64)
    def __add__(self, o): return U64(int(self) + int(o))
    def __sub__(self, o): return U64(int(self) - int(o))
    def __mul__(self, o): return U64(int(self) * int(o))
    def __and__(self, o): return U64(int(self) & int(o))
    def __or__(self, o): return U64(int(self) | int(o))
    def __xor__(self, o): return U64(int(self) ^ int(o))
    def __invert__(self): return U64(~int(self))
    def __neg__(self): return U64(-int(self))
    def __lshift__(self, n): return U64(int(self) << int(n))
    def __rshift__(self, n): return U64(int(self) >> int(n))
    def __floordiv__(self, o): return U64(int(self) // int(o))
    def __mod__(self, o): return U64(int(self) % int(o))
    __radd__, __rmul__, __rand__, __ror__, __rxor__ = __add__, __mul__, __and__, __or__, __xor__
    def __repr__(self): return f"{int(self)}u64"
    def __str__(self): return str(int(self))


class Rope:
    """A lazily-concatenated string: `+` and `concat` build this in O(1), so a renderer that appends
    in a loop is O(n) instead of O(n²). It materializes to a Python str on demand — via the str
    dunders (len / [] / + / == / < / str / iter / hash) or any `_flat` boundary."""
    __slots__ = ("_l", "_r", "_n", "_flat")

    def __init__(self, left, right):
        self._l, self._r, self._flat = left, right, None
        self._n = len(left) + len(right)

    def _flatten(self):
        if self._flat is None:
            out = []
            _collect(self, out)
            self._flat = "".join(out)
            self._l = self._r = None
        return self._flat

    def __len__(self): return self._n
    def __getitem__(self, i): return self._flatten()[i]
    def __add__(self, o): return Rope(self, o)
    def __radd__(self, o): return Rope(o, self)
    def __eq__(self, o): return self._flatten() == (o._flatten() if isinstance(o, Rope) else o)
    def __ne__(self, o): return not self.__eq__(o)
    def __lt__(self, o): return self._flatten() < (o._flatten() if isinstance(o, Rope) else o)
    def __le__(self, o): return self._flatten() <= (o._flatten() if isinstance(o, Rope) else o)
    def __gt__(self, o): return self._flatten() > (o._flatten() if isinstance(o, Rope) else o)
    def __ge__(self, o): return self._flatten() >= (o._flatten() if isinstance(o, Rope) else o)
    def __str__(self): return self._flatten()
    def __repr__(self): return repr(self._flatten())
    def __hash__(self): return hash(self._flatten())
    def __iter__(self): return iter(self._flatten())


def _collect(r, out):
    """Flatten a rope into `out` in order. Iterative: a rope built by appending in a fold is as deep
    as the number of appends, far beyond the recursion limit."""
    stack = [r]
    while stack:
        x = stack.pop()
        if not isinstance(x, Rope):
            out.append(x)
        elif x._flat is not None:
            out.append(x._flat)
        else:
            stack.append(x._r)
            stack.append(x._l)


_ROPE_OK = {"+", "concat", "len", "push", "cons", "set"}  # builtins that may receive a Rope unflattened


def _flat(v):
    """Materialize a rope (and any rope nested in a list) to plain str; everything else unchanged.
    A list without ropes is returned as is (ToDo P2-5: no copy; no builtin mutates its input)."""
    if isinstance(v, Rope): return v._flatten()
    if isinstance(v, list) and _has_rope(v): return [_flat(x) for x in v]
    return v


def _has_rope(xs):
    for x in xs:
        if isinstance(x, Rope) or (isinstance(x, list) and _has_rope(x)): return True
    return False


class _TailCall:
    """ToDo P2-5: a self call in tail position, returned to `Interp.call`, which loops."""
    __slots__ = ("args", "site")

    def __init__(self, args, site): self.args, self.site = args, site


# ---- ToDo P2-5: in-place list updates inside loops ----------------------------------------------
# Lists are immutable values; `push`/`set`/`+` normally copy. Inside a loop iteration, an update
# `(push X e)`, `(set X i e)`, `(+ X ys...)` or `(cat X ys)` in tail position of a `with` binding or
# a `next` value may modify the list in place when the old value can never be observed again:
#   - every name bound to the list (in the loop's own environments) is dead for the rest of the
#     iteration: no later `with`/`next` expression mentions it (Axon has no shadowing, so a name
#     means one binding), and no closure created in the iteration can read it later; and
#   - CPython's exact reference count shows no holder outside those environments.
# Otherwise the update copies, as before. The loop's `previous_state` diagnostics keep an undo log.

def _rc_local():
    x = []
    return sys.getrefcount(x)


_RC_LOCAL = _rc_local()  # the count of a list held only by one local variable


def _rc_item():
    a = [[]]
    return sys.getrefcount(a[0])


_RC_ITEM = _rc_item()  # the count of a value held only by a builtin's argument list


def _fresh(a):
    """The first argument of a builtin is a list nothing else refers to (e.g. a call's result):
    updating it in place cannot be observed (ToDo P2-5)."""
    return type(a[0]) is list and sys.getrefcount(a[0]) == _RC_ITEM


class _Prev:
    """A loop variable's value at the start of the previous iteration after its list was updated
    in place: the list plus that iteration's undo records (only rendered in loop diagnostics)."""
    __slots__ = ("lst", "undo")

    def __init__(self, lst): self.lst, self.undo = lst, []

    def old(self):
        r = list(self.lst)
        for op in reversed(self.undo):
            if op[0] == "len": del r[op[1]:]
            else: r[op[1]] = op[2]
        return r


_UPDATES = ("push", "set", "+", "cat")


def _upd_tail(e, mod):
    """Is there an update of a variable in some tail position of e (through if/let/do/match)?"""
    if not isinstance(e, list) or not e: return False
    h = e[0]
    if h == "if": return _upd_tail(e[2], mod) or _upd_tail(e[3], mod)
    if h == "let": return _upd_tail(e[2] if e[3] == e[1] else e[3], mod)
    if h == "do": return _upd_tail(e[-1], mod)
    if h == "match": return any(_upd_tail(c[2], mod) for c in e[2:])
    return h in _UPDATES and len(e) >= 3 and isinstance(e[1], Sym) and callee_params(mod, h) is None


def _free_lambda(e, mod):
    """A lambda that becomes a Closure value (it could be kept and read a variable later); a
    lambda passed directly to a list builtin (map, filter, fold, ...) is consumed on the spot."""
    if not isinstance(e, list) or not e: return False
    if e[0] == "lambda": return True
    if e[0] in HOF and e[0] not in mod.fns and is_lambda(e[-1]):
        return any(_free_lambda(x, mod) for x in e[1:-1]) or _free_lambda(e[-1][2], mod)
    return any(_free_lambda(x, mod) for x in e)


def _sym_set(e, out):
    if isinstance(e, Sym): out.add(e)
    elif isinstance(e, list):
        for x in e: _sym_set(x, out)
    return out


def _inplace_plan(cl, mod):
    """Per `with` binding and `next` value: (does it end in an update?, names used afterwards)."""
    positions = [wx for _, wx in cl.get("with", (0, []))[1]] + list(cl["next"][1])
    flags = [_upd_tail(x, mod) for x in positions]
    if not any(flags) or any(_free_lambda(x, mod) for x in positions): return None
    later, acc = [None] * len(positions), set()
    for i in range(len(positions) - 1, -1, -1):
        later[i] = frozenset(acc)
        _sym_set(positions[i], acc)
    return list(zip(flags, later))


def parse_type(t, path, tparams=()):
    if isinstance(t, Sym) and t in BASE: return str(t)
    if isinstance(t, Sym) and t == "File" and t not in TYPES and t not in tparams: return "File"  # builtin resource type
    if isinstance(t, Sym) and t == "?": return "?"  # unknown element type of [] / None, fixed by context
    if isinstance(t, Sym) and str(t) in tparams: return ("Var", str(t))
    if isinstance(t, list) and len(t) == 2 and isinstance(t[0], Sym) and t[0] == "Option":
        return ("Option", parse_type(t[1], path, tparams))
    if isinstance(t, list) and t and isinstance(t[0], Sym) and str(t[0]) in TYPES:
        want = len(TARITY[str(t[0])])
        if len(t) - 1 != want:
            if t[0] == RESULT: raise AxError("E_TYPE_SYNTAX", f"type 'Result' takes 2 type arguments, got {len(t) - 1}", path, fix="write Result<T, E>: the type of the value and that of the error, for example `Result<Int, Str>`")
            raise AxError("E_TYPE_SYNTAX", f"type '{t[0]}' takes {want} type argument(s), "
                          f"got {len(t) - 1}", path, fix=surface_fix(f"write ({t[0]}" + " T" * want + ")", f"write {t[0]}<{', '.join('T' * want)}>") if want else
                          f"'{t[0]}' takes no type arguments")
        return ("Adt", str(t[0]), tuple(parse_type(a, path, tparams) for a in t[1:]))
    if isinstance(t, Sym) and t in TYPES:
        if TARITY[str(t)]:
            raise AxError("E_TYPE_SYNTAX", f"type '{t}' takes {len(TARITY[str(t)])} type argument(s)",
                          path, fix=surface_fix(f"write ({t}" + " T" * len(TARITY[str(t)]) + ")", f"write {t}<{', '.join('T' * len(TARITY[str(t)]))}>"))
        return ("Adt", str(t), ())
    if isinstance(t, list) and len(t) == 2 and isinstance(t[0], Sym) and t[0] == "List":
        return ("List", parse_type(t[1], path, tparams))
    # ToDo P1-4 part 2: function types (Fn (A B) R); pure — effects are not part of a function type,
    # so only pure functions and lambdas are values
    if isinstance(t, list) and t and isinstance(t[0], Sym) and t[0] == "Fn":
        if not (len(t) == 3 and isinstance(t[1], list)):
            raise AxError("E_TYPE_SYNTAX", f"function type must be (Fn (PARAM-TYPES...) RESULT), got {show(t)}",
                          path, fix="e.g. (Fn (Int Int) Int); surface: Fn(Int, Int) -> Int")
        return ("Fn", tuple(parse_type(a, path, tparams) for a in t[1]), parse_type(t[2], path, tparams))
    if SURFACE["on"]:  # v0.106
        import axon_surface
        name = str(t[0] if isinstance(t, list) and t else t)
        raise AxError("E_TYPE_SYNTAX", f"unknown type '{name}'" + (f" with {len(t) - 1} type argument(s)" if isinstance(t, list) and name in ("List", "Option") else ""), path,
                      fix=axon_surface.WRONG_TYPE.get(name) or suggest(name, list(BASE) + ["List", "Option"] + list(TYPES)) or
                      "use Int, Float, Bool, Str, Unit, List<T>, Option<T> or a declared type")
    raise AxError("E_TYPE_SYNTAX", f"unknown type {show(t)}", path,
                  fix=suggest(t, list(BASE) + list(TYPES)) if isinstance(t, Sym) else
                  "use Int, Bool, Str, Unit, (List T) or a declared type")


def tstr(t):
    if isinstance(t, str): return t
    if t[0] == "Flex": return "?"  # ToDo R7: an unresolved inference variable prints as `?`
    if t[0] == "Adt":
        if tuple_size(t[1]): return "(" + ", ".join(tstr(a) for a in t[2]) + ")"
        return (shown_name(t[1]) if t[1] == RESULT else t[1]) + ("<" + ", ".join(tstr(a) for a in t[2]) + ">" if t[2] else "")
    if t[0] == "Var": return t[1]
    if t[0] == "Fn": return "(Fn (" + " ".join(tstr(a) for a in t[1]) + ") " + tstr(t[2]) + ")"
    return f"({t[0]} {tstr(t[1])})"


def has_hole(t):
    if t == "?": return True
    if isinstance(t, tuple):
        if t[0] in ("List", "Option"): return has_hole(t[1])
        if t[0] == "Adt": return any(has_hole(a) for a in t[2])
        if t[0] == "Fn": return any(has_hole(a) for a in t[1]) or has_hole(t[2])
    return False


def has_fn(t):
    """ToDo P1-4 part 2: does a type mention a function type anywhere?"""
    if isinstance(t, tuple):
        if t[0] == "Fn": return True
        if t[0] in ("List", "Option"): return has_fn(t[1])
        if t[0] == "Adt": return any(has_fn(a) for a in t[2])
    return False


def fn_nested(t):
    """A function type inside a list, option or data type (not supported yet: such values could
    not be compared, shown or derived in Rust)."""
    if isinstance(t, tuple):
        if t[0] in ("List", "Option"): return has_fn(t[1])
        if t[0] == "Adt": return any(has_fn(a) for a in t[2])
        if t[0] == "Fn": return any(fn_nested(a) for a in t[1]) or fn_nested(t[2])
    return False


def is_kw(x): return isinstance(x, Sym) and x.startswith(":") and len(x) > 1


def is_lambda(e): return isinstance(e, list) and len(e) == 3 and e[0] == "lambda" and isinstance(e[1], list)


def lam_params(lam, path="?"):
    """A lambda's parameters as [(name, type form or None)]: `(lambda (x y) B)` or, with types
    (ToDo P1-4 part 2), `(lambda ((x Int) (y Int)) B)`."""
    out = []
    for p in lam[1]:
        if isinstance(p, Sym): out.append((p, None))
        elif isinstance(p, list) and len(p) == 2 and isinstance(p[0], Sym): out.append((p[0], p[1]))
        else: raise AxError("E_FORM", "a lambda parameter is NAME or (NAME Type)", path)
    return out


def lam_names(lam): return [p if isinstance(p, Sym) else p[0] for p in lam[1]]


class Closure:
    """A lambda value (ToDo P1-4 part 2): parameters, body and the environment it closed over."""
    __slots__ = ("params", "body", "env", "path")

    def __init__(self, params, body, env, path):
        self.params, self.body, self.env, self.path = params, body, env, path

    def __repr__(self): return "<fn>"


class FnRef:
    """A named function used as a value."""
    __slots__ = ("name",)

    def __init__(self, name): self.name = name

    def __repr__(self): return "<fn>"


def may_fail(x, mod):
    """Does the expression fail with something that is not caught in it (v0.111)?"""
    if not isinstance(x, list) or not x: return False
    if x[0] == "try" and len(x) == 2 and isinstance(x[1], list): return any(may_fail(y, mod) for y in x[1][1:])
    return isinstance(x[0], Sym) and (x[0] == "fail" or x[0] in mod.fns and "fail" in mod.fns[x[0]].effects) or any(may_fail(y, mod) for y in x)


def needs_named(params):
    ts = [t for _, t in params]
    return any(ts.count(t) > 1 for t in ts)


def is_literal(x):
    """Literal data: numbers, strings, lists, constructor applications of literals (keywords allowed)."""
    if isinstance(x, (bool, int, Str)): return True
    if not (isinstance(x, list) and x and isinstance(x[0], Sym)): return False
    if x[0] == "nil": return True
    if x[0] in ("list", "Some", "None") or x[0] in CTORS or x[0] == "-":
        return all(is_kw(y) or is_literal(y) for y in x[1:])
    return False


def resolve_args(e, params, path, who, allow_positional=False):
    """Map a call's arguments to the callee's parameters, in declaration order.
    Returns [(expr, path)]. Named form: (f :p1 v1 :p2 v2), any order. Positional form
    is rejected when two parameters share a type, because a swap would type-check."""
    args, names = e[1:], [p for p, _ in params]
    if any(is_kw(a) for a in args):
        # Named arguments bind first; positional ones fill the remaining parameters in order.
        got, pos, i = {}, [], 0
        while i < len(args):
            if is_kw(args[i]):
                if i + 1 >= len(args) or is_kw(args[i + 1]):
                    raise AxError("E_FORM", f"named argument {args[i]} of '{who}' has no value", f"{path}/{i + 1}")
                n = str(args[i][1:])
                if n not in names:
                    raise AxError("E_UNBOUND", f"'{who}' has no parameter '{n}'", f"{path}/{i + 1}",
                                  fix=suggest(n, names), parameters=names)
                if n in got: raise AxError("E_FORM", f"argument '{n}' given twice", f"{path}/{i + 1}")
                got[n] = (args[i + 1], f"{path}/{i + 2}"); i += 2
            else:
                pos.append((args[i], f"{path}/{i + 1}")); i += 1
        free = [(n, t) for n, t in params if n not in got]
        if len(pos) > len(free):
            raise AxError("E_ARITY", f"too many arguments for '{who}'", path, parameters=names)
        if pos and not allow_positional:
            ts_ = [t for _, t in free[:len(pos)]]
            base_ = lambda a: re.sub(r"__\d+$", "", str(a)) if isinstance(a, Sym) else None
            # ToDo P3-7: only a plausible swap warns — an argument that is a variable named after a
            # *different* parameter of the same type
            if any(ts_.count(t) > 1 and base_(a) != n
                   and base_(a) in {m for m, tm in free[:len(pos)] if tm == t and m != n}
                   for (a, _), (n, t) in zip(pos, free)):
                raise AxError("E_NAMED_REQUIRED", f"'{who}': the positional arguments include several of the same "
                              "type, which could be swapped without a type error", path,
                              fix="name them too: " + ", ".join(f"{n}: ..." for n, _ in free[:len(pos)]))
        for (n, _), a in zip(free, pos): got[n] = a
        missing = [n for n in names if n not in got]
        if missing: raise AxError("E_ARITY", f"call to '{who}' is missing argument(s): {', '.join(missing)}", path)
        return [got[n] for n in names]
    if len(args) != len(params):
        raise AxError("E_ARITY", f"'{who}' takes {len(params)} argument(s), got {len(args)}", path,
                      parameters=[f"{n}: {tstr(t)}" for n, t in params])
    base = lambda a: re.sub(r"__\d+$", "", str(a)) if isinstance(a, Sym) else None
    # ToDo P3-7: a positional call warns only when a swap is plausible: an argument is a variable
    # named after a *different* parameter of the same type (`f(y, x)` for `f(x, y)`). Literals,
    # expressions and other names do not (that was 109 warnings over the examples, nearly all noise).
    shared_ok = not any(base(a) in {m for m, tm in params if tm == t and m != n}
                        for a, (n, t) in zip(args, params) if [x for _, x in params].count(t) > 1)
    if needs_named(params) and not allow_positional and not shared_ok:
        shared = sorted({tstr(t) for _, t in params if [x for _, x in params].count(t) > 1})
        if SURFACE["on"]:
            call = f"{who}(" + ", ".join(f"{n}: {strip(rx(a))}" for n, a in zip(names, args)) + ")"
        else:
            call = "(" + who + " " + " ".join(f":{n} {show(a)}" for n, a in zip(names, args)) + ")"
        raise AxError("E_NAMED_REQUIRED", f"'{who}' has several parameters of type {', '.join(shared)}; "
                      "positional arguments could be swapped without a type error", path,
                      fix=f"write {call}  (check that each value goes to the intended parameter)")
    return [(a, f"{path}/{i + 1}") for i, a in enumerate(args)]


def pattern_text(ctor, fields): return ctor + (f"({', '.join(f for f, _ in fields)})" if fields else "")


def ctors_of(t):
    """Constructors {name: [(field, type)]} of a matchable type, or None."""
    if isinstance(t, tuple) and t[0] == "Adt": return TYPES[t[1]]
    if isinstance(t, tuple) and t[0] == "Option": return {"Some": [("value", t[1])], "None": []}
    return None


def callee_params(mod, h):
    """(params, return type, effects) for a user function, an extern, or a constructor.
    A constructor of a generic type returns its field types with the type's parameters as type
    variables, and the type applied to those variables — the checker infers the arguments."""
    if h in mod.fns: f = mod.fns[h]; return f.params, f.ret, f.effects
    if h in getattr(mod, "externs", {}): e = mod.externs[h]; return e.params, e.ret, e.effects
    if h in CTORS:
        tn = CTORS[h]
        tps = TARITY.get(tn, [])
        args = tuple(("Var", p) for p in tps)
        return TYPES[tn][h], ("Adt", tn, args), set()
    return None


def case_parts(c, path):
    if not (isinstance(c, list) and len(c) == 3 and isinstance(c[0], Sym) and c[0] == "case"
            and isinstance(c[1], list) and c[1] and all(isinstance(x, Sym) for x in c[1])):
        raise AxError("E_FORM", "match case must be (case (Ctor binder...) BODY)", path)
    return str(c[1][0]), [str(b) for b in c[1][1:]], c[2]


ARITH = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b}
PARTIAL = {"div": lambda a, b: a // b, "mod": lambda a, b: a % b}  # precondition: b != 0
CMP = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
       ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
SPECIAL = {"if", "let", "do", "list", "nil", "fail", "try", "and", "or", "loop", "match", "case", "_",
           "forall", "exists", "lambda", "field", "Some", "None", "with-resource", "model", "??"}
OTHER = {"not", "=", "concat", "show", "print", "len", "get", "push", "set", "range", "unit", "result",
         "min", "max", "pop", "last", "slice", "quot", "rem", "fdiv", "to_float", "neg", "to_u64", "to_int",
         "code", "cond", "else",
         "open", "read", "close", "cons", "cat", "&", "|", "^", "<<", ">>", "~", "shl", "shr"}

# String builtins work on Unicode code points, never bytes:
# name -> (argument types, return type, precondition check or None, implementation)


def _str_pre_index(s, i): return 0 <= i < len(s), "0 <= index < str-len"


def _scalar(c): return 0 <= c <= 0x10FFFF and not 0xD800 <= c <= 0xDFFF


def _str_to_int(s):
    t = s[1:] if s.startswith("-") else s
    if not t or not all("0" <= ch <= "9" for ch in t): return []
    n = int(s)
    return [n] if -2**63 <= n < 2**63 else []


STR_BUILTINS = {
    "str-len": (["Str"], "Int", None, lambda s: len(s)),
    "str-code": (["Str", "Int"], "Int", _str_pre_index, lambda s, i: ord(s[i])),
    "str-char": (["Str", "Int"], "Str", _str_pre_index, lambda s, i: s[i]),
    "str-from-code": (["Int"], "Str", lambda c: (_scalar(c), "code is a Unicode scalar value"), lambda c: chr(c)),
    "str-sub": (["Str", "Int", "Int"], "Str",
                lambda s, a, b: (0 <= a <= b <= len(s), "0 <= from <= to <= str-len"), lambda s, a, b: s[a:b]),
    "str-split": (["Str", "Str"], ("List", "Str"), lambda s, sep: (sep != "", "separator is not empty"),
                  lambda s, sep: s.split(sep)),
    "str-join": ([("List", "Str"), "Str"], "Str", None, lambda xs, sep: sep.join(xs)),
    "str-to-int": (["Str"], ("List", "Int"), None, _str_to_int),
    "str-lt": (["Str", "Str"], "Bool", None, lambda a, b: a < b),
    "str-index-of": (["Str", "Str"], ("List", "Int"), None,
                     lambda s, sub: [s.find(sub)] if s.find(sub) >= 0 else []),
    "str-trim": (["Str"], "Str", None, lambda s: s.strip(" ")),
    "code": (["Str"], "Int", lambda s: (len(s) == 1, "str-len = 1"), lambda s: ord(s)),
    "codes": (["Str"], ("List", "Int"), None, lambda s: [ord(c) for c in s]),
    "text": ([("List", "Int")], "Str",
             lambda xs: (all(_scalar(x) for x in xs), "all codes are Unicode scalar values"),
             lambda xs: ''.join(chr(x) for x in xs)),
}


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


HOF = {"map": 1, "filter": 1, "any": 1, "all": 1, "count": 1, "position": 1, "fold": 2}  # lambda arity
LIB = set(HOF) | {"contains", "find", "sort", "reverse", "sum", "chars", "split", "join", "trim", "starts_with",
                  "ends_with", "parse_int", "is_digit", "is_alpha", "is_space", "is_upper", "is_lower", "upper",
                  "lower", "to_str", "unwrap_or", "is_some", "is_none", "abs", "is_alnum"}
_ASCII_P = {"is_digit": lambda c: "0" <= c <= "9", "is_alpha": lambda c: "a" <= c.lower() <= "z" and c.isascii(),
            "is_space": lambda c: c in " \t\n\r", "is_upper": lambda c: "A" <= c <= "Z", "is_lower": lambda c: "a" <= c <= "z",
            "is_alnum": lambda c: c.isascii() and c.isalnum()}
SOME = lambda v: Con("Some", [v])
NONE = lambda: Con("None", [])
PARTIAL_T = {"quot": _trunc_div, "rem": lambda a, b: a - b * _trunc_div(a, b)}  # truncating; divisor != 0
OTHER |= set(STR_BUILTINS)

LOOP_CLAUSES = ("vars", "invariant", "decreases", "until", "with", "next", "result")


def loop_parts(e, path):
    """Validate a (loop ...) form; returns ([(name, type_expr, init, path)], {clause: (index, items)})."""
    cl = {}
    for i, c in enumerate(e[1:], 1):
        if not isinstance(c, list) or not c or not isinstance(c[0], Sym) or c[0] not in LOOP_CLAUSES:
            raise AxError("E_FORM", f"unknown loop clause {show(c)}", f"{path}/{i}",
                          fix="loop clauses: " + ", ".join(LOOP_CLAUSES))
        if c[0] in cl: raise AxError("E_FORM", f"duplicate loop clause ({c[0]} ...)", f"{path}/{i}")
        cl[str(c[0])] = (i, c[1:])
    for req in ("vars", "decreases", "until", "next", "result"):
        if req not in cl:
            raise AxError("E_MISSING_CLAUSE", f"loop lacks ({req} ...)", path,
                          fix="every loop needs (decreases MEASURE): a non-negative Int that "
                              "strictly decreases each iteration; (decreases _) leaves termination unchecked"
                          if req == "decreases" else None)
    for one in ("decreases", "until", "result"):
        if len(cl[one][1]) != 1:
            raise AxError("E_FORM", f"({one} EXPR) takes exactly one expression", f"{path}/{cl[one][0]}")
    vi, vs = cl["vars"]
    lvars = []
    for j, v in enumerate(vs, 1):
        vp = f"{path}/{vi}/{j}"
        if not (isinstance(v, list) and len(v) == 3 and isinstance(v[0], Sym)):
            raise AxError("E_FORM", "loop variable must be (NAME TYPE INIT)", vp)
        lvars.append((v[0], v[1], v[2], vp))
    wi, ws = cl.get("with", (0, []))
    for j, w in enumerate(ws, 1):
        if not (isinstance(w, list) and len(w) == 2 and isinstance(w[0], Sym)):
            raise AxError("E_FORM", "with binding must be (NAME EXPR)", f"{path}/{wi}/{j}")
    if len(cl["next"][1]) != len(lvars):
        raise AxError("E_ARITY", f"(next ...) must give {len(lvars)} value(s), one per loop variable, "
                      f"got {len(cl['next'][1])}", f"{path}/{cl['next'][0]}")
    return lvars, cl
RESERVED = SPECIAL | OTHER | set(ARITH) | set(PARTIAL) | set(CMP)

# ToDo P1-4 part 3: explicit constraints on type parameters. Ord: ordered (< <= > >=, min/max;
# satisfied by Int, Float, U64, Str); Eq: `==` and Show: `show` hold for every type a type
# parameter can stand for (function types cannot instantiate one), so they document intent.
CONSTRAINTS = {"Ord", "Eq", "Show"}
COMPARABLE = ("Int", "Float", "U64", "Str")
FN_CLAUSES = ("type-params", "params", "returns", "effects", "requires", "ensures", "fails", "domain", "doc", "pub", "assumes", "body")


class Fn:
    fails = []  # v0.111: `fails if`: the function fails exactly when one of these conditions holds

    def __init__(self, **kw): self.__dict__.update(kw)

    def contracts(self): return [*self.requires, *self.ensures, *self.fails]


class Module:
    def __init__(self, name, fns, tests, types=None, externs=None):
        self.name, self.fns, self.tests, self.types = name, fns, tests, types or {}
        self.externs = externs or {}
        self.infer_lets = {}  # ToDo R7: resolved `?`-let types per fn, for the Rust backend


def copy_module(mod, fns):
    """The same module with another function table (a mutant, a synthetic function). The per-module
    caches are keyed by AST node identity, so the copy starts with empty ones."""
    m = Module(mod.name, fns, mod.tests, mod.types, mod.externs)
    m.__dict__.update({k: v for k, v in mod.__dict__.items()
                       if k not in ("fns", "argcache", "inplace_plans", "lambda_types", "infer_lets")})
    return m


# v0.106: names that other languages use for functions of Axon
CALLS = {**dict.fromkeys(("length", "size", "count_chars"), "len(x)"), **dict.fromkeys(("to_string", "toString", "str", "String"), "to_str(x)"),
         **dict.fromkeys(("append", "add", "push_back"), "xs.push(x)"), **dict.fromkeys(("substring", "substr", "sublist", "subarray"), "s.slice(from, to)"),
         **dict.fromkeys(("charAt", "char_at", "nth"), "s[i]"), **dict.fromkeys(("to_lowercase", "toLowerCase", "tolower", "to_lower", "to_ascii_lowercase"), "s.lower()"),
         **dict.fromkeys(("to_uppercase", "toUpperCase", "toupper", "to_upper", "to_ascii_uppercase"), "s.upper()"), **dict.fromkeys(("println", "printf", "echo"), "print(x)"),
         **dict.fromkeys(("sorted", "sort_by", "sort_unstable"), "xs.sort()"), **dict.fromkeys(("rev", "reversed"), "xs.reverse()"), **dict.fromkeys(("startsWith", "startswith"), "s.starts_with(t)"),
         **dict.fromkeys(("endsWith", "endswith"), "s.ends_with(t)"), **dict.fromkeys(("indexOf", "index_of", "index"), "xs.find(x), an Option"), **dict.fromkeys(("first", "head"), "xs[0]"),
         **dict.fromkeys(("reduce", "foldl", "fold_left"), "xs.fold(init, f)"), **dict.fromkeys(("includes", "has"), "xs.contains(x)"), **dict.fromkeys(("extend", "concat_lists", "push_str"), "a + b"),
         **dict.fromkeys(("parse", "parseInt", "atoi", "int", "to_i64"), "s.parse_int(), an Option"), **dict.fromkeys(("ord", "charCodeAt"), "s.code()"), **dict.fromkeys(("chr", "fromCharCode", "from_code"), "str_from_code(n)"),
         **dict.fromkeys(("panic", "error", "raise", "throw"), "fail(\"message\"), and `effects fail` in the head"), **dict.fromkeys(("is_empty", "isEmpty", "empty"), "xs.len() == 0"), "strip": "s.trim()", "replace": "s.split(old).join(new)", "replace_all": "s.split(old).join(new)", "format": "a + to_str(b)", "float": "to_float(x)",
         **dict.fromkeys(("for_each", "forEach"), "for x in xs { ... }"), "enumerate": "for (i, x) in xs.enumerate() { ... }", **dict.fromkeys(("unwrap", "expect", "unwrap_or_default"), "o.unwrap_or(d), or `match`"),
         **dict.fromkeys(("is_ok", "is_err", "map_err", "and_then"), "match r { Ok(v) => ..., Err(e) => ... }"),
         "catch": "match try f(x) { Ok(v) => ..., Err(e) => ... }", "try": "try f(x), without parentheses around the call"}
NEEDLESS = {"iter", "into_iter", "collect", "clone", "cloned", "copied", "to_owned", "as_str", "to_vec", "copy", "borrow", "as_ref", "iter_mut", "as_bytes"}


def surface_fix(core, surface):
    """A fix in the notation of the program (v0.106: some fixes showed the core notation to authors of surface code)."""
    return surface if SURFACE["on"] else core


def suggest_call(h, mod):
    """What to call instead of the unknown function h."""
    if SURFACE["on"] and str(h) in NEEDLESS: return f"leave out `.{h}()`: values need no copies and no iterators"
    if SURFACE["on"] and str(h) in CALLS: return f"write {CALLS[str(h)]}"
    names = list(mod.fns) + list(CTORS) + sorted(RESERVED | set(WORLD))
    if SURFACE["on"]: names = [n for n in names if re.fullmatch(r"[\w.]+", str(n)) and str(n) not in axon_keywords()]
    return suggest(h, names)


def axon_keywords():
    import axon_surface
    return axon_surface.KEYWORDS | SPECIAL - {"fail", "Some", "None"} | {"cond", "quot", "rem", "fdiv", "neg", "cat", "cons"}


def suggest(name, cands):
    m = difflib.get_close_matches(str(name), [str(c) for c in cands], n=1)
    return f"did you mean '{m[0]}'?" if m else None


def parse_fn(f):
    if len(f) < 2 or not isinstance(f[1], Sym):
        raise AxError("E_FORM", "fn needs a name: (fn NAME clauses...)", "fn:?")
    name = str(f[1]); p = f"fn:{name}"
    if name in RESERVED: raise AxError("E_RESERVED", f"'{name}' is a reserved name", p)
    cl = {}
    for c in f[2:]:
        if not isinstance(c, list) or not c or not isinstance(c[0], Sym) or c[0] not in FN_CLAUSES:
            raise AxError("E_FORM", f"unknown clause {show(c)}", p, fix="clauses: " + ", ".join(FN_CLAUSES))
        if c[0] in cl: raise AxError("E_FORM", f"duplicate clause ({c[0]} ...)", p)
        cl[str(c[0])] = c[1:]
    for req in ("params", "returns", "body"):
        if req not in cl:
            raise AxError("E_MISSING_CLAUSE", f"fn '{name}' lacks ({req} ...); it is mandatory", p)
    tparams, tbounds = [], {}
    for i, tp in enumerate(cl.get("type-params", [])):
        tpp = f"{p}/type-params[{i}]"
        cons = []
        if isinstance(tp, list):  # ToDo P1-4 part 3: (T Ord Show) — explicit constraints
            if len(tp) < 2 or not all(isinstance(c, Sym) for c in tp):
                raise AxError("E_FORM", f"a constrained type parameter is (T Constraint...), got {show(tp)}", tpp)
            tp, cons = tp[0], [str(c) for c in tp[1:]]
            for c in cons:
                if c not in CONSTRAINTS:
                    raise AxError("E_TYPE_SYNTAX", f"unknown constraint '{c}' on type parameter '{tp}'", tpp,
                                  fix=suggest(c, CONSTRAINTS) or "constraints are " + ", ".join(sorted(CONSTRAINTS)))
        if not isinstance(tp, Sym) or str(tp) in BASE or str(tp) in TYPES or str(tp) in tparams:
            raise AxError("E_FORM", f"type parameter must be a fresh name, got {show(tp)}", tpp)
        tparams.append(str(tp))
        if cons: tbounds[str(tp)] = set(cons)
    params, seen = [], set()
    for i, prm in enumerate(cl["params"]):
        pp = f"{p}/params[{i}]"
        if not (isinstance(prm, list) and len(prm) == 2 and isinstance(prm[0], Sym)):
            raise AxError("E_FORM", "parameter must be (NAME TYPE)", pp)
        if prm[0] in seen:
            raise AxError("E_FORM", f"duplicate parameter name '{prm[0]}'", pp)
        if prm[0] in RESERVED:
            raise AxError("E_RESERVED", f"parameter '{prm[0]}' is a reserved builtin", pp,
                          fix=f"rename it, e.g. '{prm[0]}1'")
        if prm[0].startswith(":"):
            raise AxError("E_FORM", f"parameter name '{prm[0]}' may not start with ':'", pp)
        seen.add(prm[0]); params.append((str(prm[0]), parse_type(prm[1], pp, tparams)))
    if len(cl["returns"]) != 1: raise AxError("E_FORM", "(returns T) takes one type", p)
    effs, fail_type = set(), None
    for e in cl.get("effects", []):  # purity is the default: (effects ...) is optional
        if isinstance(e, list):
            if len(e) == 2 and e[0] == "fail":
                if fail_type is not None:
                    raise AxError("E_EFFECT_SYNTAX", "fail is declared twice", p)
                ft = parse_type(e[1], p)
                if not (isinstance(ft, tuple) and ft[0] == "Adt"):
                    raise AxError("E_EFFECT_SYNTAX", f"a typed fail needs a declared type, got {tstr(ft)}", p,
                                  fix=surface_fix("(effects (fail Name)) where Name is a declared sum type, or (effects fail) for a string payload",
                                                  "`effects fail` alone fails with a Str; `effects fail Name` needs a declared type Name"))
                effs.add("fail"); fail_type = ft
            else:
                raise AxError("E_EFFECT_SYNTAX", f"unknown effect {show(e)}", p)
        elif e == "fail":
            if fail_type is not None:
                raise AxError("E_EFFECT_SYNTAX", "fail is declared twice", p)
            effs.add("fail"); fail_type = "Str"
        elif e in EFFECTS:
            effs.add(str(e))
        else:
            raise AxError("E_EFFECT_SYNTAX", f"unknown effect {show(e)}", p, fix=suggest(e, EFFECTS))
    if len(cl["body"]) != 1: raise AxError("E_FORM", "(body EXPR) takes exactly one expression", p)
    if cl.get("fails") and "fail" not in effs:
        raise AxError("E_EFFECT", f"'{name}' says when it fails, but does not declare that it may fail", p, fix=surface_fix("declare it: (effects fail)", "declare it in the head of the function: `effects fail`"))
    if not all(isinstance(a, Str) for a in cl.get("assumes", [])):
        raise AxError("E_FORM", '(assumes "TEXT"...) takes string literals', p)
    doc = cl.get("doc", [Str("")])
    domain = {}
    for i, d in enumerate(cl.get("domain", [])):
        pd = f"{p}/domain[{i}]"
        ptypes = dict(params)
        if not (isinstance(d, list) and len(d) == 3 and isinstance(d[0], Sym) and all(type(x) is int for x in d[1:])
                and d[1] <= d[2]):
            raise AxError("E_FORM", "domain entry must be (PARAM LO HI) with integer literals LO <= HI", pd)
        if ptypes.get(d[0]) not in ("Int", ("List", "Int")):
            raise AxError("E_FORM", f"domain applies to Int or (List Int) parameters, not '{d[0]}'", pd,
                          fix=suggest(d[0], [n for n, t in params if t in ("Int", ("List", "Int"))]))
        domain[str(d[0])] = (d[1], d[2])
    return Fn(name=name, params=params, ret=parse_type(cl["returns"][0], p, tparams), effects=effs,
              fail_type=fail_type, type_params=tparams,
              requires=[desugar(r, p) for r in cl.get("requires", [])],
              ensures=[desugar(r, p) for r in cl.get("ensures", [])], fails=[desugar(r, p) for r in cl.get("fails", [])],
              doc=str(doc[0]) if doc else "", body=desugar(cl["body"][0], f"{p}/body"), domain=domain,
              pub="pub" in cl, tbounds=tbounds, assumes=[str(a) for a in cl.get("assumes", [])])


C_KINDS = {"long": "Int", "int": "Int", "ulong": None, "uint": None, "double": "Float"}  # None: Int or U64


def _bind_c(name, c, params, ret, p):
    """ToDo P2-6: check a C binding against the Axon signature and resolve the symbol (load time).
    (c SYMBOL LIBRARY (ARG-KIND...) RET-KIND): each kind takes the next Axon parameter in order;
    `long int ulong uint double` are scalars, `bytes` takes a List<Int> (bytes 0..255) or a Str
    (UTF-8) and passes a pointer and its length (unsigned int)."""
    import ctypes, ctypes.util
    if not (len(c) == 4 and isinstance(c[0], Str) and isinstance(c[1], Str) and isinstance(c[2], list)
            and isinstance(c[3], Sym)):
        raise AxError("E_FORM", "C binding must be (c \"symbol\" \"library\" (ARG-KIND...) RET-KIND)", p,
                      fix="e.g. (c \"crc32\" \"z\" (ulong bytes) ulong)")
    sym, lib, kinds, rk = str(c[0]), str(c[1]), [str(k) for k in c[2]], str(c[3])
    if len(kinds) != len(params):
        raise AxError("E_FFI", f"extern '{name}': the C signature has {len(kinds)} argument kind(s), the "
                      f"extern {len(params)} parameter(s)", p, fix="one kind per parameter, in order")
    for (pn, pt), k in zip(params, kinds):
        ok = pt in (("List", "Int"), "Str") if k == "bytes" else \
            (k in C_KINDS and (pt in ("Int", "U64") if C_KINDS[k] is None else pt == C_KINDS[k]))
        if not ok:
            raise AxError("E_FFI", f"extern '{name}': parameter '{pn}' ({tstr(pt)}) cannot be passed as C "
                          f"'{k}'", p, fix="long/int: Int; ulong/uint: Int or U64; double: Float; "
                                           "bytes: List<Int> or Str")
    if rk not in C_KINDS or not (ret in ("Int", "U64") if C_KINDS[rk] is None else ret == C_KINDS[rk]):
        raise AxError("E_FFI", f"extern '{name}': the C result '{rk}' cannot be returned as {tstr(ret)}", p)
    path = ctypes.util.find_library(lib) or (lib if os.path.exists(lib) else None)
    if path is None:
        raise AxError("E_FFI", f"extern '{name}': cannot find the C library '{lib}'", p,
                      fix=f"install it (e.g. lib{lib}.so), or name the library file")
    try:
        cf = getattr(ctypes.CDLL(path), sym)
    except (OSError, AttributeError) as e:
        raise AxError("E_FFI", f"extern '{name}': symbol '{sym}' not found in '{path}' "
                      f"({type(e).__name__})", p, fix="check the symbol name")
    ct = {"long": ctypes.c_long, "int": ctypes.c_int, "ulong": ctypes.c_ulong, "uint": ctypes.c_uint,
          "double": ctypes.c_double}
    argtypes = []
    for k in kinds:
        argtypes += [ctypes.c_char_p, ctypes.c_uint] if k == "bytes" else [ct[k]]
    cf.argtypes, cf.restype = argtypes, ct[rk]
    return {"sym": sym, "lib": lib, "kinds": kinds, "ret": rk, "fn": cf}


def parse_extern(f):
    """(extern NAME (params ...) (returns T) (rust "path::to::fn") [(crate "name" "ver")...]), or
    with a C binding (ToDo P2-6): (c "symbol" "library" (ARG-KIND...) RET-KIND), callable from the
    interpreter (ctypes) and from compiled Rust (#[link]); (requires ...)/(ensures ...) are checked
    at the boundary in both."""
    if len(f) < 2 or not isinstance(f[1], Sym):
        raise AxError("E_FORM", "extern needs a name: (extern NAME clauses...)", "extern:?")
    name = str(f[1]); p = f"extern:{name}"
    cl = {}
    for c in f[2:]:
        if not (isinstance(c, list) and c and isinstance(c[0], Sym)
                and c[0] in ("params", "returns", "rust", "crate", "c", "requires", "ensures")):
            raise AxError("E_FORM", f"unknown extern clause {show(c)}", p,
                          fix="clauses: (params ...), (returns T), (rust \"path::to::fn\") or (c ...), "
                              "(crate \"name\" \"version\"), (requires ...), (ensures ...)")
        if c[0] in cl: raise AxError("E_FORM", f"duplicate clause ({c[0]} ...)", p)
        cl[str(c[0])] = c[1:]
    params = []
    for i, prm in enumerate(cl.get("params", [])):
        pp = f"{p}/params[{i}]"
        if not (isinstance(prm, list) and len(prm) == 2 and isinstance(prm[0], Sym)):
            raise AxError("E_FORM", "extern parameter must be (NAME TYPE)", pp)
        params.append((str(prm[0]), parse_type(prm[1], pp)))
    ret = parse_type(cl["returns"][0], p) if len(cl.get("returns", [])) == 1 else "Unit"
    rust, cbind = cl.get("rust"), None
    if "c" in cl:
        if rust: raise AxError("E_FORM", "an extern is either (rust ...) or (c ...), not both", p)
        cbind = _bind_c(name, cl["c"], params, ret, p)
    elif not rust or not isinstance(rust[0], Str):
        raise AxError("E_FORM", "extern needs (rust \"path::to::fn\") or (c \"symbol\" \"library\" ...)", p)
    return Fn(name=name, params=params, ret=ret, effects={"ffi"}, fail_type=None,
              rust_path=str(rust[0]) if rust else None, crate=[str(x) for x in cl.get("crate", [])], c=cbind,
              requires=[desugar(r, p) for r in cl.get("requires", [])],
              ensures=[desugar(r, p) for r in cl.get("ensures", [])], domain={}, doc="", body=None)


def nest_depth(e):
    """Structural nesting depth of a core expression: how many nested forms it has. Deeply
    nested hand-written S-expressions are exactly where parentheses get lost, so this drives
    the W_DEEP_NESTING warning."""
    if isinstance(e, list) and e:
        return 1 + max([nest_depth(x) for x in e[1:]] or [0])
    return 0


def desugar(e, path="?"):
    """(let ((a x) (b y)) body) -> nested single lets; (cond (c e)... (else e)) -> nested ifs."""
    if not isinstance(e, list) or not e: return e
    h = e[0]
    if h == "let" and len(e) == 3 and isinstance(e[1], list):
        binds = e[1]
        if not binds or not all(isinstance(b, list) and len(b) == 2 and isinstance(b[0], Sym) for b in binds):
            raise AxError("E_FORM", "(let ((NAME VALUE)...) BODY) needs one or more (NAME VALUE) pairs", path)
        body = desugar(e[2], path)
        for name, val in reversed(binds): body = [Sym("let"), name, desugar(val, path), body]
        return body
    if h == "cond":
        clauses = e[1:]
        if not clauses or not (isinstance(clauses[-1], list) and len(clauses[-1]) == 2 and clauses[-1][0] == "else"):
            raise AxError("E_FORM", "(cond (TEST EXPR)... (else EXPR)) must end with an else clause", path,
                          fix="add (else EXPR): every cond must handle the remaining case")
        out = desugar(clauses[-1][1], path)
        for c in reversed(clauses[:-1]):
            if not (isinstance(c, list) and len(c) == 2) or c[0] == "else":
                raise AxError("E_FORM", "cond clauses are (TEST EXPR), with else only last", path)
            out = [Sym("if"), desugar(c[0], path), desugar(c[1], path), out]
        return out
    new = [desugar(x, path) for x in e]
    return e if all(a is b for a, b in zip(new, e)) else new


def drop_option(forms, notes, module=None):
    """`type Option<T> = Some(value: T) | None` declares what is builtin, so it means the builtin (v0.104). It used to be a second type of that name:
    fine within one file, but its values did not fit `Some(x)` in another module, and the Rust output did not compile."""
    def is_option(f):
        if not (isinstance(f, list) and len(f) == 5 and f[0] == "type" and f[1] == "Option" and isinstance(f[2], list) and len(f[2]) == 2): return False
        some, none = sorted(f[3:], key=lambda c: c[0] != "Some")
        return f[2][0] == "type-params" and none == ["None"] and some[0] == "Some" and len(some) == 2 and some[1][1] == f[2][1]
    import axon_surface as AS
    out = [f for f in forms if not is_option(f)]
    if len(out) < len(forms):
        w = {"code": "W_BUILTIN", "message": "Option<T> with Some(x) and None is builtin", "path": "type:Option", "fix": "remove this declaration",
             **({"line": ln} if (ln := next(AS.LINES.get(id(f)) for f in forms if is_option(f))) else {})}
        notes.append({**w, "module": module} if module else w)
    return out


def load_types(forms):
    """First pass: register all type names (so types may be recursive), then their constructors.
    A type may be generic (v0.66): (type Name (type-params T...) (Ctor (field Type)...)...)."""
    TYPES.clear(); CTORS.clear(); TARITY.clear(); INVS.clear(); INV_MOD.clear()
    decls = [(i, f) for i, f in enumerate(forms) if isinstance(f, list) and f and f[0] == "type"]
    for i, f in decls:
        if len(f) < 3 or not isinstance(f[1], Sym) or not f[1].rpartition(".")[2][:1].isupper():
            raise AxError("E_FORM", "(type Name (Ctor (field Type)...)...) with a capitalized Name and "
                          "at least one constructor", f"form[{i}]")
        if f[1] in BASE: raise AxError("E_DUPLICATE", f"'{f[1]}' is a builtin type", f"type:{f[1]}", fix="choose another name for this type")
        if f[1] in TYPES: raise AxError("E_DUPLICATE", f"type '{f[1]}' defined twice", f"type:{f[1]}")
        TYPES[str(f[1])] = {}; TARITY[str(f[1])] = []  # constructors: second pass (types may be mutually recursive)
        if isinstance(f[2], list) and f[2] and f[2][0] == "type-params":  # known before any use, also above the declaration (v0.100)
            TARITY[str(f[1])] = [str(x) for x in f[2][1:]]
    for i, f in decls:
        tn, j = str(f[1]), 2
        tps = []
        if isinstance(f[j], list) and f[j] and f[j][0] == "type-params":
            for k, tp in enumerate(f[j][1:]):
                tpp = f"type:{tn}/type-params[{k}]"
                if not isinstance(tp, Sym) or str(tp) in BASE or str(tp) in TYPES or str(tp) in tps:
                    raise AxError("E_FORM", f"type parameter must be a fresh name, got {show(tp)}", tpp)
                tps.append(str(tp))
            j += 1
        TARITY[tn] = tps
        for c in f[j:]:
            cp = f"type:{tn}/{j}"
            if is_rule(c): continue  # v0.109: taken by load_rules
            if not (isinstance(c, list) and c and isinstance(c[0], Sym) and c[0].rpartition(".")[2][:1].isupper()):
                raise AxError("E_FORM", "constructor must be (Ctor (field Type)...) with a capitalized name", cp)
            if c[0].rpartition(".")[2] in ("Some", "None"):
                raise AxError("E_DUPLICATE", f"'{c[0].rpartition('.')[2]}' is a constructor of the builtin type Option<T>", cp,
                              fix="Option<T> with Some(x) and None is builtin: remove this declaration" if tn.rpartition(".")[2] == "Option" else "choose another name for this constructor")
            if c[0] in CTORS or (c[0] in TYPES and not (c[0] == tn and len([x for x in f if not is_rule(x)]) == j + 1)):  # records: Point(...) of Point
                raise AxError("E_DUPLICATE", f"constructor '{c[0]}' is already defined", cp, fix="types and constructors share their names: choose another name for this constructor")
            fields, seen = [], set()
            for k, fd in enumerate(c[1:], 1):
                if isinstance(fd, list) and len(fd) == 2 and isinstance(fd[0], Sym) and fd[0] in seen:
                    raise AxError("E_FORM", f"field '{fd[0]}' is declared twice", f"{cp}/{k}", fix="remove or rename one of them")
                if not (isinstance(fd, list) and len(fd) == 2 and isinstance(fd[0], Sym)):
                    raise AxError("E_FORM", "field must be (name Type) with a unique name", f"{cp}/{k}")
                ft = parse_type(fd[1], f"{cp}/{k}", tps)
                if has_fn(ft):  # ToDo P1-4 part 2: not supported yet
                    raise AxError("E_TYPE", f"field '{fd[0]}': function types cannot be stored in a type "
                                  "declaration yet", f"{cp}/{k}", fix="pass the function as a parameter instead")
                seen.add(fd[0]); fields.append((str(fd[0]), ft))
            TYPES[tn][str(c[0])] = fields; CTORS[str(c[0])] = tn
            j += 1


def is_rule(c): return isinstance(c, list) and c[:1] == ["invariant"]


def load_rules(forms):
    """(invariant CTOR EXPR...) in a type declaration (v0.109): what holds for the fields of every value made with that constructor. The rule is checked where the
    value is made, so there is no value that breaks it."""
    for f in forms:
        if not isinstance(f, list) or f[:1] != ["type"]: continue
        for c in filter(is_rule, f):
            p = f"type:{f[1]}"
            if len(c) < 3 or str(c[1]) not in TYPES[str(f[1])]: raise AxError("E_FORM", "an invariant is (invariant CONSTRUCTOR EXPR...), with a constructor of the type", p, **line_of(c))
            if not TYPES[str(f[1])][str(c[1])]: raise AxError("E_FORM", f"'{c[1]}' has no fields, so an invariant has nothing to say about it", p, fix="remove the invariant", **line_of(c))
            for x in c[2:]:
                x = desugar(x, p)
                if own_gaps(x, set()): raise AxError("E_FORM", "an invariant can have no hole and no loop", p, fix="move it into a function and call that", **line_of(c))
                if id(c) in _lines() and isinstance(x, list): _lines().setdefault(id(x), _lines()[id(c)])
                INVS.setdefault(str(c[1]), []).append(x)


def _lines():
    import axon_surface
    return axon_surface.LINES


def invariants_of(tn): return [(c, x) for c in TYPES[tn] for x in INVS.get(c, ())]


SURFACE = {"on": False}


def load(src, surface=False):
    SURFACE["on"] = surface
    notes = []
    if surface:
        import axon_surface
        axon_surface.INTERNAL.clear()
        forms = axon_surface.translate(src)
        notes = list(axon_surface.NOTES)
    else:
        forms = parse(src)
    return load_forms(drop_option(forms, notes), surface, notes)


def clone(e):
    """A copy of an expression that keeps the surface lines of its nodes."""
    import axon_surface as AS
    if not isinstance(e, list): return e
    new = [clone(x) for x in e]
    if id(e) in AS.LINES: AS.mark_one(new, AS.LINES[id(e)])
    return new


def expand_wild(e, where, notes):
    """v0.94: `(case (_) BODY)`, last in a match, stands for every constructor without a case of its own.
    It is expanded here, so the checker, the hash and the backends only ever see exhaustive matches, and
    a warning names what it hides: a constructor added later would be hidden too."""
    if not isinstance(e, list) or not e: return e
    import axon_surface as AS
    new = [expand_wild(x, where, notes) for x in e]
    wild = lambda c: isinstance(c, list) and len(c) == 3 and c[0] == "case" and c[1] in ("_", ["_"], ["_?"], ["_!"])
    if e[0] == "match" and any(wild(c) for c in new[2:]):
        cases, w = new[2:-1], new[-1]
        line = next((AS.LINES[id(x)] for x in (e[-1], e) if id(x) in AS.LINES), None)
        at = {"line": line} if line else {}
        if not wild(w) or any(wild(c) for c in cases):
            raise AxError("E_FORM", "`_` must be the last case of a match", where, **at)
        names = [str(c[1][0]) for c in cases if isinstance(c, list) and len(c) == 3 and isinstance(c[1], list) and c[1]]
        table = next(({"Some": [0], "None": []} if n in ("Some", "None") else TYPES[CTORS[n]] for n in names
                      if n in ("Some", "None") or n in CTORS), None)
        if table is None and not names:
            raise AxError("E_FORM", "a match needs at least one named constructor besides `_`", where,
                          fix="name the constructors, or drop the match", **at)
        hidden = [c for c in table if c not in names] if table is not None else []
        if not hidden and table is not None and w[1] in ("_", ["_"]):
            raise AxError("E_REDUNDANT_CASE", "`_` can never match: every constructor has its own case", where,
                          fix="remove the `_` case", **at)
        # Without a table the checker says that the constructor is unknown. `_?` comes from other patterns (v0.106): in `Some(1) => a, None => b, _ => c`
        # there is nothing left for it. `_!` comes from `if let`, which means to hide the others.
        note = {"code": "W_WILDCARD", "path": where, **at, "hidden": hidden,
                "message": f"`_` hides {', '.join(hidden)}; a constructor added later is hidden silently",
                "fix": "list the constructors"}
        if hidden and note not in notes and w[1] != ["_!"]: notes.append(note)
        new = new[:-1] + [[w[0], [Sym(c)] + [Sym("_")] * len(table[c]), clone(w[2])] for c in hidden]
    elif all(a is b for a, b in zip(new, e)): return e
    if id(e) in AS.LINES: AS.mark(new, AS.LINES[id(e)])
    return new


def missing_case(x, item):
    """The parser marks where a `match` has no case for constructors that the patterns do not name (v0.106). `expand_wild` has taken those marks out that are
    for no constructor at all; any other one is a case that is missing."""
    if not isinstance(x, list): return
    if len(x) == 2 and x[0] == "fail" and isinstance(x[1], list) and x[1][:1] == ["%nocase"]:
        import axon_surface
        message, _, fix = axon_surface.no_case(str(x[1][1]), 0)
        raise AxError("E_NONEXHAUSTIVE", message, f"{item[0]}:{item[1]}", fix=fix, **line_of(x))
    for y in x: missing_case(y, item)


def take_types(x, out):
    """Take the declared types of variables, `(%type T VALUE)`, out of an expression: {(id of the node, index of the value): (node, T)}. They are no part of
    the core language or of hashes; the checker compares them with the values (v0.105)."""
    if not isinstance(x, list): return
    for i, y in enumerate(x):
        if isinstance(y, list) and len(y) == 3 and y[0] == "%type": out[(id(x), i)] = (x, y[1]); x[i] = y[2]
        take_types(x[i], out)


def tuple_types(forms):
    """The declarations of the builtin tuple types `Tuple__2<T1, T2>`, `Tuple__3<...>` that the program uses (v0.107). They belong to no module, so a pair
    from one module is a pair in every other one."""
    sizes, todo = set(), [forms]
    while todo:
        for x in todo.pop():
            if isinstance(x, list): todo.append(x)
            elif isinstance(x, Sym) and tuple_size(x): sizes.add(tuple_size(x))
    par = lambda i: Sym(f"T{i}__T")  # no name that a program can have: a type `T0` of its own was an error next to a pair (until v0.110)
    return [[Sym("type"), Sym(f"Tuple__{n}"), [Sym("type-params")] + [par(i) for i in range(n)],
             [Sym(f"Tuple__{n}")] + [[Sym(f"_{i}"), par(i)] for i in range(n)]] for n in sorted(sizes)]


def result_type(forms):
    """`type Result<T, E> = Ok(value: T) | Err(error: E)`, if the program uses it (v0.111). Like a tuple it belongs to no module; a module may still declare
    a type `Result` of its own."""
    todo = [forms]
    while todo:
        for x in todo.pop():
            if isinstance(x, list): todo.append(x)
            elif isinstance(x, Sym) and x in ("try", RESULT, OK, ERR):
                return [[Sym("type"), Sym(RESULT), [Sym("type-params"), Sym("T__T"), Sym("E__T")], [Sym(OK), [Sym("value"), Sym("T__T")]], [Sym(ERR), [Sym("error"), Sym("E__T")]]]]
    return []


def load_forms(forms, surface=False, notes=()):
    fns, tests, externs, modname = {}, [], {}, "main"
    forms = forms + tuple_types(forms) + result_type(forms)
    load_types(forms)
    notes, assumed, traces = list(notes), [], {}
    forms = [expand_wild(f, f"{f[0]}:{f[1]}", notes) if isinstance(f, list) and len(f) > 2 and
             f[0] in ("fn", "test", "extern", "type") else f for f in forms]
    for f in forms: missing_case(f, f)
    load_rules(forms)
    # ToDo R15: `fails` is not reserved. `(test t (fails CODE e))` is an expected-failure test when
    # CODE is a failure code, or when no user function is named `fails`; otherwise it is a call.
    user_fails = any(isinstance(f, list) and len(f) > 1 and f[0] == "fn" and f[1] == "fails" for f in forms)
    for i, f in enumerate(forms):
        p = f"form[{i}]"
        if not isinstance(f, list) or not f or not isinstance(f[0], Sym):
            raise AxError("E_FORM", "top-level form must be (module ..), (type ..), (fn ..) or (test ..)", p)
        if f[0] == "module": modname = str(f[1])
        elif f[0] == "type": pass
        elif f[0] == "fn":
            fn = parse_fn(f)
            if fn.name in fns: raise AxError("E_DUPLICATE", f"fn '{fn.name}' defined twice", f"fn:{fn.name}")
            if fn.name in CTORS or fn.name in TYPES:
                raise AxError("E_DUPLICATE", f"'{fn.name}' is already a type or constructor", f"fn:{fn.name}")
            fns[fn.name] = fn
        elif f[0] == "test":
            if len(f) == 4 and isinstance(f[2], list) and len(f[2]) == 2 and f[2][0] == "replay" and isinstance(f[2][1], Str):
                traces[str(f[1])] = str(f[2][1])  # v0.96: (test NAME (replay "FILE") EXPR)
                f = [f[0], f[1], f[3]]
            if len(f) != 3: raise AxError("E_FORM", '(test NAME EXPR) or (test NAME (replay "FILE") EXPR)', p)
            code = None
            if (isinstance(f[2], list) and f[2] and f[2][0] == "fails" and len(f[2]) == 3
                    and (not user_fails or str(f[2][1]) in FAILS)):
                code = str(f[2][1])
                if code not in FAILS:
                    raise AxError("E_FORM", f"unknown expected-failure code '{code}'", p,
                                  fix="allowed codes: " + ", ".join(FAILS))
                tests.append((str(f[1]), desugar(f[2][2], f"test:{f[1]}"), code))
            else:
                tests.append((str(f[1]), desugar(f[2], f"test:{f[1]}"), None))
        elif f[0] == "extern":
            e = parse_extern(f)
            if e.name in fns or e.name in externs or e.name in CTORS or e.name in TYPES:
                raise AxError("E_DUPLICATE", f"'{e.name}' is already defined", f"extern:{e.name}")
            externs[e.name] = e
        elif f[0] == "assume":  # v0.94: (assume "TEXT"), listed in every report, no runtime effect
            if len(f) not in (2, 3) or not isinstance(f[1], Str): raise AxError("E_FORM", '(assume "TEXT")', p)
            assumed.append({"text": str(f[1]), **({"module": str(f[2])} if len(f) == 3 else {})})
        elif f[0] == "import":
            raise AxError("E_IMPORT", "imports are resolved by the CLI (axon.py ... FILE); a bare "
                          "(import ...) has no file to resolve against", p,
                          fix="run the module through `axon.py` commands, which resolve imports "
                              "relative to the importing file")
        else:
            raise AxError("E_FORM", f"unknown top-level form '{f[0]}'", p)
    m = Module(modname, fns, tests, {k: dict(v) for k, v in TYPES.items()}, externs)
    m.surface = surface
    m.declared = {}
    for x in [f.body for f in fns.values()] + [t[1] for t in tests]: take_types(x, m.declared)  # a core program may import surface modules
    m.notes = notes
    m.assumed = assumed
    m.traces = traces
    m.hole_types = {}
    INV_MOD["mod"] = m
    return m


# ---------------------------------------------------------------- explicit unknowns (v0.94)

def assumptions(mod, names=None):
    """What the author declared as assumed and nobody checked; `names` limits it to those functions."""
    own = [{"text": t, "fn": n} for n, f in mod.fns.items() if names is None or n in names
           for t in getattr(f, "assumes", None) or []]
    return (list(getattr(mod, "assumed", [])) if names is None else []) + own


def with_assumptions(out, mod, names=None):
    a = assumptions(mod, names)
    if a: out["assumptions"] = a
    return out


def own_gaps(e, out):
    """Which of "hole" and "loop" (a loop without a termination measure) occur in an expression."""
    if isinstance(e, list) and e:
        if e[0] == "??": out.add("hole")
        elif e[0] == "decreases" and len(e) == 2 and unchecked(e[1]): out.add("loop")
        for x in e: own_gaps(x, out)
    return out


def unchecked(measure): return isinstance(measure, Sym) and measure == "_"


def is_guess(measure): return isinstance(measure, list) and bool(measure) and measure[0] == "%guess"


def ensure_settled(mod):
    """For whoever hashes or runs a module that nobody has checked: the types decide which measures the loops have (v0.110)."""
    if getattr(mod, "settled", False): return
    try: Checker(mod).check()
    except AxError: settle_guesses(mod)


def settle_guesses(mod):
    """No guess survives the checker, also not in a function with an error, where no type helps: its number would be part of what is hashed and shown (v0.110)."""
    import axon_surface
    todo = [fn.body for fn in mod.fns.values()] + [x for fn in mod.fns.values() for x in fn.contracts()]
    while todo:
        e = todo.pop()
        if isinstance(e, list):
            if len(e) == 2 and e[0] == "decreases" and is_guess(e[1]): axon_surface.settle(e)
            todo += e


def gaps(mod):
    """{function: {"hole": function that has it, "loop": ...}}, transitively through calls. No contract of
    such a function can be proved: the hole has no value, and the loop may not terminate."""
    own = {n: own_gaps([f.body, *f.contracts()], set()) for n, f in mod.fns.items()}
    if not any(own.values()): return {}
    calls, _ = call_graph(mod)
    out = {}
    for n in mod.fns:
        found = {}
        for m in sorted(reach(calls, n), key=lambda m: (m != n, m)):
            for g in own[m]: found.setdefault(g, m)
        if found: out[n] = found
    return out


def scope_of(env, show_value):
    """The names a program's author knows at this point: [(name, shown)], the latest version of each."""
    import axon_surface as AS
    out = {}
    for n, v in env.items():
        b = re.sub(r"__\d+$", "", str(n))
        if n in AS.INTERNAL or b in AS.INTERNAL or n.startswith("$"): continue
        out.pop(b, None)
        out[b] = show_value(v)
    return out


# ---------------------------------------------------------------- module graph (P1-3)

def _find_module(name, dirn):
    rel = name.replace(".", "/")
    for base in [dirn, os.getcwd()]:
        for ext in (".axs", ".ax"):
            p = os.path.join(base, rel + ext)
            if os.path.isfile(p):
                return os.path.abspath(p)
    return None


def _rt_type(t, own, prefix):
    """Rewrite type references of one module: references to its own types gain the module prefix."""
    if isinstance(t, list):
        return [_rt_type(x, own, prefix) for x in t]
    if isinstance(t, Sym) and str(t) in own:
        return Sym((prefix + "." if prefix else "") + str(t))
    return t


def _re_expr(e, *args, **kw):
    """`_re_expr0`, keeping the surface line of every rewritten node (ToDo R10/R16: without this,
    every diagnostic of a surface module pointed at its fn header line)."""
    r = _re_expr0(e, *args, **kw)
    if r is not e and isinstance(r, list) and isinstance(e, list):
        import axon_surface as AS
        ln = AS.LINES.get(id(e))
        if ln is not None:
            AS.mark_one(r, ln)
    return r


def _re_expr0(e, fns_own, types_own, prefix, imports, pubmap, bound={}, ctors=(), ctormap=()):
    """Rewrite one module's expression: calls to its own functions/constructors gain the module
    prefix (ToDo R6: constructors register qualified), and qualified calls `X.f` are validated
    against the imports (existence and pub; constructors are always importable). Locals bound by
    let/lambda/quantifiers/loop/match, and parameters (in `bound` from the start), shadow module functions.
    A function used as a value (`xs.map(inc)`) is an atom and is treated like a call of it (v0.101).
    `bound` maps a name to what it is called as a value and as the head of a call (v0.103): a local that is no function does not hide the function in
    `size(n)`. Only the checker knows the type of every local, so one that has the name of a function gets the function's new name, and the two stay as they
    were to each other. Parameters keep their names, and their types are declared."""
    if isinstance(e, Sym) and str(e) in bound: return bound[str(e)][0]
    if isinstance(e, Sym):
        if str(e) in fns_own: return Sym(prefix + "." + str(e)) if prefix else e
        modn, dot, fn = str(e).partition(".")
        if dot and modn in imports and fn not in pubmap.get(modn, ()) and f"{modn}.{fn}" not in ctormap.get(modn, ()):
            raise AxError("E_PRIVATE", f"'{e}' is private to module '{modn}'", "",
                          fix=f"declare it `pub` in module '{modn}', or use it only within that module")
    if not isinstance(e, list) or not e:
        return e
    h = e[0]
    rec = lambda x, b=bound: _re_expr(x, fns_own, types_own, prefix, imports, pubmap, b, ctors, ctormap)
    new = lambda n: Sym(prefix + "." + str(n)) if prefix and str(n) in fns_own else n
    binds = lambda ns, b=bound: {**b, **{str(n): (new(n), new(n)) for n in ns}}
    if isinstance(h, Sym) and str(h) in bound: return [bound[str(h)][1]] + [rec(x) for x in e[1:]]
    if isinstance(h, Sym) and (str(h) in fns_own or str(h) in ctors):
        head = Sym((prefix + "." if prefix else "") + str(h))
        return [head] + [rec(x) for x in e[1:]]
    if isinstance(h, Sym) and "." in str(h):
        modn, _, fn = str(h).partition(".")
        if modn not in imports:
            raise AxError("E_IMPORT", f"'{modn}' is not imported here", "",
                          fix=surface_fix(f"add (import {modn}) to the module that references {h}", f"add `import {modn}` after the `module` line"), **line_of(e))
        if fn not in pubmap.get(modn, ()) and f"{modn}.{fn}" not in ctormap.get(modn, ()):
            raise AxError("E_PRIVATE", f"'{h}' is private to module '{modn}'", "",
                          fix=f"declare it `pub` in module '{modn}', or use it only within that module", **line_of(e))
        return [rec(x) for x in e]
    if h == "let" and len(e) == 4:
        return [h, new(e[1]), rec(e[2]), rec(e[3], binds([e[1]]))]
    if h == "let" and len(e) == 3 and isinstance(e[1], list):  # (let ((N1 V1) (N2 V2)...) BODY), only in core
        out, b = [], bound
        for n, v in e[1]: out.append([new(n), rec(v, b)]); b = binds([n], b)
        return [h, out, rec(e[2], b)]
    if h == "field" and len(e) == 3: return [h, rec(e[1]), e[2]]  # the field's name is not a function's
    if h in ("forall", "exists"):
        return [h, [new(e[1][0])] + [rec(x) for x in e[1][1:]], rec(e[2], binds([e[1][0]]))]
    if h == "lambda":
        ps = [new(p) if isinstance(p, Sym) else [new(p[0]), _rt_type(p[1], types_own, prefix)] for p in e[1]]
        return [h, ps, rec(e[2], binds(lam_names(e)))]
    if h in ("nil", "??") and len(e) >= 2:
        return [h, _rt_type(e[1], types_own, prefix)] + e[2:]
    if h == "%type": return [h, _rt_type(e[1], types_own, prefix), rec(e[2])]
    if h == "loop":
        out = [h]
        for c in e[1:]:
            if isinstance(c, list) and c and c[0] == "vars":
                out.append([c[0]] + [[new(n), _rt_type(t, types_own, prefix), rec(init)]
                                     for n, t, init in c[1:]])
                bound = binds([n for n, _, _ in c[1:]])
            elif isinstance(c, list) and c and c[0] == "with":
                b = bound
                ws = [c[0]]
                for n, x in c[1:]: ws.append([new(n), rec(x, b)]); b = binds([n], b)
                out.append(ws); bound = b
            else:
                out.append([c[0]] + [rec(x, bound) for x in c[1:]] if isinstance(c, list) and c else rec(c, bound))
        return out
    if h == "match":
        out = [h, rec(e[1])]
        for c in e[2:]:
            pat = c[1]
            phead = pat[0]
            if isinstance(phead, Sym) and str(phead) in ctors:  # ToDo R6: qualified ctor patterns
                phead = Sym((prefix + "." if prefix else "") + str(phead))
            out.append([c[0], [phead] + [new(b) for b in pat[1:]], rec(c[2], binds(pat[1:]))])
        return out
    if h == "with-resource":
        return [h, new(e[1]), rec(e[2]), rec(e[3], binds([e[1]])), rec(e[4], binds([e[1]]))]
    return [rec(x) for x in e]


def declared_effects(path):
    """{function: set of effects} from the headers of a module, without loading it."""
    with open(path) as fh: src = fh.read()
    out = {}
    if not path.endswith(".axs"):
        for f in parse(src):
            if isinstance(f, list) and len(f) > 2 and f[0] == "fn":
                fx = next((c[1:] for c in f[2:] if isinstance(c, list) and c and c[0] == "effects"), [])
                out[str(f[1])] = {str(x[0]) if isinstance(x, list) and x else str(x) for x in fx}
        return out
    import axon_surface
    toks, cur, on = axon_surface.lex(src), None, False
    for i, (kind, text, _) in enumerate(toks):
        if kind == "KW" and text == "fn" and toks[i + 1][0] == "ID": cur, on = out.setdefault(toks[i + 1][1], set()), False
        elif kind == "OP" and text == "{": cur = None
        elif cur is not None and kind == "KW": on = text == "effects"
        elif cur is not None and on and kind == "ID": cur.add(text)
    return out


def like(node, new):
    """`new` with the surface line of `node`."""
    if id(node) in _lines(): _lines()[id(new)] = _lines()[id(node)]; _KEEP.append(new)
    return new


_KEEP = []  # lines belong to the identity of nodes, so these may not be freed


def line_of(node):
    import axon_surface as AS
    return {"line": AS.LINES[id(node)]} if id(node) in AS.LINES else {}


def locate(e, seen):
    """Add the line and the file to an error that stops the loading of a surface program (v0.106). There is no module yet in which `node_line` could look the
    path up, so this finds the declaration in the source and in it the word that the message is about."""
    import axon_surface as AS
    d, m = e.d, re.match(r"(fn|type|test):([^/]*)", e.d.get("path") or "")
    if m: prefix = m.group(2).rpartition(":" if m.group(1) == "test" else ".")[0] or None
    elif ":import " in (d.get("path") or ""): prefix = next((x["prefix"] for x in seen.values() if d["path"].startswith(x["path"] + ":import ")), None)
    else: return
    entry = next((x for x in seen.values() if x["prefix"] == prefix), None)
    if entry is None or not entry["path"].endswith(".axs"): return
    if prefix: d.setdefault("file", shown_path(entry["path"]))
    if "line" in d: return
    code = [re.sub(r"//.*", "", x) for x in entry["src"].split("\n")]
    if not m:
        name = re.escape(d["path"].partition(":import ")[2])
        line = next((i for i, x in enumerate(code, 1) if re.match(rf"\s*import\s+{name}\s*(;|$)", x)), None)
        if line: d["line"] = line
        return
    first = AS.ITEM_LINES.get(m.group(0))
    if first is None: return
    d["line"] = first
    after = [n for k, n in AS.ITEM_LINES.items() if n > first and path_prefix(k) == prefix]
    word = re.search(r"(?:unknown type |got |field |constructor |constraint |parameter name |type )'?([\w.]+)", d["message"])
    word = re.escape(word.group(1).rpartition(".")[2]) if word else None
    hits = [i for i in range(first, min(after + [len(code) + 1])) for _ in re.findall(rf"\b{word}\b", code[i - 1])] if word else []
    if hits: d["line"] = hits[1 if "twice" in d["message"] and len(hits) > 1 else 0]


def path_prefix(key):
    kind, _, name = key.partition(":")
    return name.rpartition(":" if kind == "test" else ".")[0] or None


def load_file(path):
    seen = {}
    try: return load_graph(path, seen)
    except AxError as e: locate(e, seen); raise


def load_graph(path, seen):
    """Load a module graph (ToDo P1-3): the file at `path` plus its transitive imports, merged
    into one Module. Imported modules' functions/types are registered under `prefix.name` (the
    import name as written); the root module's names stay unprefixed. Modules are memoized by
    absolute path; import cycles are E_IMPORT_CYCLE, missing modules E_IMPORT, non-pub
    cross-module references E_PRIVATE, and a clash between two modules E_DUPLICATE."""
    path = os.path.abspath(path)
    notes = []
    import axon_surface
    axon_surface.INTERNAL.clear()
    axon_surface.reset_lines()

    def go(p, prefix, stack):
        if p in stack:
            raise AxError("E_IMPORT_CYCLE", "import cycle: " +
                          " -> ".join(os.path.basename(x) for x in stack + [p]))
        if p in seen:
            return seen[p]
        src = open(p).read()
        surface = p.endswith(".axs")
        SURFACE["on"] = surface
        if surface:
            def effects_of(name):  # a missing or broken module is reported when it is loaded, below
                q = _find_module(name, os.path.dirname(p))
                try: return declared_effects(q) if q else {}
                except (AxError, OSError, IndexError): return {}
            try: forms = axon_surface.translate(src, effects_of, prefix, keep_lines=True)
            except AxError as e:  # a line number says nothing without the file it is in
                if prefix: e.d.setdefault("file", shown_path(p))
                raise
            notes.extend({**w, "module": prefix} if prefix else w for w in axon_surface.NOTES)
        else:
            forms = parse(src)
        modname, imports, rest = os.path.splitext(os.path.basename(p))[0], [], []  # default: the file name
        for f in forms:
            if isinstance(f, list) and f and f[0] == "module":
                modname = str(f[1])
            elif isinstance(f, list) and f and f[0] == "import":
                imports.append(str(f[1]))
            else:
                rest.append(f)
        kept = drop_option(rest, notes, prefix); has_option = len(kept) < len(rest); rest = kept
        entry = {"option": has_option, "modname": modname, "path": p, "src": src, "prefix": prefix,
                 "fns": set(), "types": set(), "ctors": set(), "pub": set(), "imports": {}}
        seen[p] = entry
        for name in imports:
            q = _find_module(name, os.path.dirname(p))
            if q is None:
                raise AxError("E_IMPORT", f"cannot find module '{name}'", f"{p}:import {name}",
                              fix=f"looked for {name.replace('.', '/')}.axs/.ax next to "
                                  f"{os.path.basename(p)} and in the working directory")
            entry["imports"][name] = go(q, name, stack + [p])
        builtin = {f"{name}.{n}": Sym(n) for name, e in entry["imports"].items() if e["option"] for n in ("Option", "Some", "None")}

        def builtins(x):  # `lib.Option<Int>` for the type that `lib` need not declare; in place, because lines belong to the nodes
            for i, y in enumerate(x):
                if isinstance(y, list): builtins(y)
                elif isinstance(y, Sym) and str(y) in builtin: x[i] = builtin[str(y)]
        if builtin: builtins(rest)
        fns_own = {str(f[1]) for f in rest if isinstance(f, list) and f and f[0] == "fn"}
        types_own = {str(f[1]) for f in rest if isinstance(f, list) and f and f[0] == "type"}
        ctors_own = {str(c[0]) for f in rest if isinstance(f, list) and f and f[0] == "type"
                     for c in (f[3:] if isinstance(f[2], list) and f[2] and f[2][0] == "type-params"
                               else f[2:]) if not is_rule(c)}
        for name in entry["imports"]:
            if name in fns_own or name in types_own:
                raise AxError("E_DUPLICATE", f"import '{name}' clashes with a function or type "
                              f"of the same name in this module", f"{p}:import {name}",
                              fix="rename the import or the local declaration")
        entry["fns"] = {((prefix + ".") if prefix else "") + n for n in fns_own}
        entry["types"] = {((prefix + ".") if prefix else "") + n for n in types_own}
        entry["ctors"] = {((prefix + ".") if prefix else "") + n for n in ctors_own}
        pubmap = {name: e["pub"] for name, e in entry["imports"].items()}
        ctormap = {name: e["ctors"] for name, e in entry["imports"].items()}
        out = []
        for f in rest:
            if f[0] == "type":
                j, head = 2, [f[0], Sym(((prefix + ".") if prefix else "") + str(f[1]))]
                if isinstance(f[2], list) and f[2] and f[2][0] == "type-params":
                    head.append(f[2]); j = 3  # type parameters are scoped to the decl, not renamed
                # constructors are registered qualified too (ToDo R6): two modules may both
                # declare `Circle`, referenced as `mod.Circle` from outside
                pre, fields = (prefix + ".") if prefix else "", {str(c[0]): c[1:] for c in f[j:] if not is_rule(c)}

                def rule(c):  # v0.109: the fields are what parameters are in a function
                    own = {str(p): (p, p if not prefix or str(p) not in fns_own or fn_type(t) else Sym(pre + str(p))) for p, t in fields.get(str(c[1]), ())}
                    return like(c, [c[0], Sym(pre + str(c[1])), *(_re_expr(x, fns_own, types_own, prefix, entry["imports"], pubmap, own, ctors_own, ctormap) for x in c[2:])])
                f = head + [rule(c) if is_rule(c) and len(c) > 2 else [Sym(pre + str(c[0]))] +
                            [[fd[0], _rt_type(fd[1], types_own, prefix)] for fd in c[1:]]
                            for c in f[j:]]
            elif f[0] == "fn":
                if any(isinstance(c, list) and c and c[0] == "pub" for c in f[2:]):
                    entry["pub"].add(str(f[1]))
                nf = [f[0], Sym(((prefix + ".") if prefix else "") + str(f[1]))]
                own = {str(p): (p, p if not prefix or str(p) not in fns_own or fn_type(t) else Sym(prefix + "." + str(p)))
                       for c in f[2:] if c[0] == "params" for p, t in c[1:]}
                for c in f[2:]:
                    if c[0] == "params":
                        nf.append([c[0]] + [[p, _rt_type(t, types_own, prefix)] for p, t in c[1:]])
                    elif c[0] == "returns":
                        nf.append([c[0], _rt_type(c[1], types_own, prefix)])
                    elif c[0] == "effects":
                        nf.append([c[0]] + [
                            [c1[0], _rt_type(c1[1], types_own, prefix)] if isinstance(c1, list) else c1
                            for c1 in c[1:]])
                    elif c[0] in ("requires", "ensures", "fails"):
                        nf.append([c[0]] + [_re_expr(x, fns_own, types_own, prefix,
                                                     entry["imports"], pubmap, {**own, "result": (Sym("result"),) * 2} if c[0] == "ensures" else own, ctors_own, ctormap)
                                          for x in c[1:]])
                    elif c[0] == "body":
                        nf.append([c[0], _re_expr(c[1], fns_own, types_own, prefix,
                                                  entry["imports"], pubmap, own, ctors_own, ctormap)])
                    else:
                        nf.append(c)
                f = nf
            elif f[0] == "test":
                trace = []
                if len(f) == 4 and isinstance(f[2], list) and f[2][:1] == ["replay"] and len(f[2]) == 2:
                    trace, f = [[f[2][0], Str(os.path.join(os.path.dirname(p), str(f[2][1])))]], f[:2] + f[3:]
                f = [f[0], Sym(((prefix + ":") if prefix else "") + str(f[1])), *trace,
                     _re_expr(f[2], fns_own, types_own, prefix, entry["imports"], pubmap,
                              {}, ctors_own, ctormap)]
            elif f[0] == "assume" and prefix:
                f = f[:2] + [Str(prefix)]
            out.append(f)
        entry["rewritten"] = out
        return entry

    root = go(path, None, [])
    SURFACE["on"] = path.endswith(".axs")  # not that of the module loaded last
    order, stack, placed = [], [root], set()
    while stack:
        e = stack.pop(0)
        if e["path"] in placed: continue  # a module that several others import is loaded once (v0.99)
        placed.add(e["path"]); order.append(e)
        stack[0:0] = e["imports"].values()
    forms, modules = [], {}
    for e in order:
        modules[e["prefix"] or ""] = {"name": e["modname"], "path": e["path"], "src": e["src"],
                                      "fns": sorted(e["fns"]), "types": sorted(e["types"])}
        forms += e["rewritten"]
    m = load_forms(forms, root["path"].endswith(".axs"), notes)
    m.name = root["modname"]  # load_forms never sees the (module ...) forms, which are stripped above
    m.modules = modules
    m.fn_mod = {fn: mod for mod, info in modules.items() for fn in info["fns"]}
    return m


TYPE_HASHES = [None, None, None, []]  # the declarations that the hashes below belong to, the hashes, those without the invariants, and the functions that the invariants call (v0.109)


def type_hashes(plain=False):
    """Content hash per type (ToDo R6): constructor names (local), field names and field types
    with type parameters positional and referenced types by their own content hash. Iterated to a
    fixpoint, so mutually recursive types hash as one group — and moving a type between modules
    changes no hash."""
    now = [(tn, cs, len(cs)) for tn, cs in TYPES.items()]
    def texts(f): g = INV_MOD["mod"].fns.get(f); return (g.requires, g.ensures, g.body, g.fails) if g else (None,) * 4
    old = TYPE_HASHES[0]
    if old is not None and len(old) == len(now) and all(a[0] == b[0] and a[1] is b[1] and a[2] == b[2] for a, b in zip(old, now)) \
            and all(x is y for f, *xs in TYPE_HASHES[3] for x, y in zip(xs, texts(f))): return TYPE_HASHES[2 if plain else 1]
    def canon(tn, h):
        tps = TARITY.get(tn, [])
        ren = {p: f"$t{i}" for i, p in enumerate(tps)}

        def rename(x):
            if isinstance(x, tuple) and x[0] == "Adt" and x[1] in h:
                return ("Adt", "@" + h[x[1]], tuple(rename(a) for a in x[2]))
            if isinstance(x, tuple):
                return tuple(rename(a) for a in x)
            return x
        entries = []
        for c, fs in sorted(TYPES[tn].items()):
            local = c.rpartition(".")[2] or c
            fields = [[f, tstr(rename(subst(ren, t)))] for f, t in fs]
            entries.append([local, fields])
        return entries

    def adts(x): return ({x[1]} if x[0] == "Adt" else set()).union(*map(adts, x)) if isinstance(x, tuple) and x else set()
    inside = {tn: {a for fs in cs.values() for _, t in fs for a in adts(t) if a in TYPES} for tn, cs in TYPES.items()}

    def deep(tn):
        """How many steps away the farthest type is that `tn` depends on."""
        far, todo = {tn: 0}, [tn]
        for x in todo:
            for y in inside[x]:
                if y not in far: far[y] = far[x] + 1; todo.append(y)
        return max(far.values())
    h = {tn: "0" * 12 for tn in TYPES}
    # every round brings in what is one step further away; until v0.103 there were always 6, so a change 7 steps down was missed
    for _ in range(max(6, 1 + max(map(deep, TYPES), default=0))):
        nh = {tn: hashlib.sha256(json.dumps(canon(tn, h)).encode()).hexdigest()[:12] for tn in TYPES}
        if nh == h: break
        h = nh
    TYPE_HASHES[:] = now, h, h, []
    if INVS and not plain:
        # v0.109: the invariants are part of a type. The functions that they call are hashed with the types as they are without invariants, because such
        # a function may take a value of the type itself (`type Tree = ... invariant all_less(left, v)`). Types without invariants keep their hashes.
        hs, rules = Hasher(INV_MOD["mod"]), {}
        for tn in TYPES:
            hs.tparams = TARITY.get(tn, []); hs.tvar = {p: ("Var", f"$t{i}") for i, p in enumerate(hs.tparams)}
            for c, fs in sorted(TYPES[tn].items()):
                sc = {f: Slot(f"$p{i}", False) for i, (f, _) in enumerate(fs)}
                if c in INVS: rules.setdefault(tn, []).append([c.rpartition(".")[2] or c, sorted(json.dumps(hs.c(y, sc, "")) for x in INVS[c] for y in ands(x))])
        h = {tn: hashlib.sha256(json.dumps([h[tn], rules[tn]]).encode()).hexdigest()[:12] if tn in rules else h[tn] for tn in TYPES}
        base = h
        for _ in range(1 + max(map(deep, TYPES), default=0)):  # and what contains such a type changes with it
            seen = {tn: sorted(h[x] for x in inside[tn] if h[x] != TYPE_HASHES[1][x] and x != tn) for tn in TYPES}
            nh = {tn: hashlib.sha256(json.dumps([base[tn], seen[tn]]).encode()).hexdigest()[:12] if seen[tn] else base[tn] for tn in TYPES}
            if nh == h: break
            h = nh
        TYPE_HASHES[1], TYPE_HASHES[3] = h, [(f, *texts(f)) for f in hs.memo]
    elif INVS: TYPE_HASHES[0] = None  # the full ones are still to be computed
    return h


def node_line(mod, path):
    """Surface line of the deepest marked AST node on a diagnostic path (surface modules only)."""
    import axon_surface as AS
    if not isinstance(path, str): return None
    if path.startswith("line:"): return int(path[5:])
    parts = path.split("/")
    head = parts[0]
    best = AS.ITEM_LINES.get(head)
    node = None
    if head.startswith("fn:") and head[3:] in mod.fns:
        fn = mod.fns[head[3:]]
        if len(parts) > 1:
            m = re.match(r"(\w+)(?:\[(\d+)\])?$", parts[1])
            if m and m.group(1) == "body": node = fn.body
            elif m and m.group(1) in ("requires", "ensures", "fails") and m.group(2):
                xs = getattr(fn, m.group(1)); i = int(m.group(2))
                node = xs[i] if i < len(xs) else None
        rest = parts[2:]
    elif head.startswith("test:"):
        node = next((e for n, e, _ in mod.tests if n == head[5:]), None); rest = parts[1:]
    else:
        return best
    while node is not None:
        if isinstance(node, list) and id(node) in AS.LINES: best = AS.LINES[id(node)]
        if not rest or not isinstance(node, list): break
        try: node = node[int(rest[0])]
        except (ValueError, IndexError): break
        rest = rest[1:]
    return best


def shown_path(p):
    r = os.path.relpath(p)
    return p if r.startswith("..") else r


def path_file(mod, path):
    """The file of a diagnostic in an imported module; None in the main module."""
    m = re.match(r"(fn|type|test):([^/]*)", path) if isinstance(path, str) else None
    if not m or not mod.modules: return None
    prefix = m.group(2).rpartition(":" if m.group(1) == "test" else ".")[0]
    return shown_path(mod.modules[prefix]["path"]) if prefix and prefix in mod.modules else None


def add_lines(obj, mod):
    if isinstance(obj, dict):
        if "path" in obj and "line" not in obj:
            ln = node_line(mod, obj["path"])
            if ln: obj["line"] = ln
        if "path" in obj and "file" not in obj:
            f = path_file(mod, obj["path"])
            if f: obj["file"] = f
        for v in obj.values(): add_lines(v, mod)
    elif isinstance(obj, list):
        for v in obj: add_lines(v, mod)
    return obj


# ---------------------------------------------------------------- checker

def U(*ds):
    r = {}
    for d in ds:
        for k, v in d.items(): r.setdefault(k, v)
    return r


def join(a, b):
    """Least common type, or None. "Never" (from fail) and "?" (unknown, from [] / None) fit anything,
    and so does an unresolved inference variable (ToDo R7): the fixing happens in the checker's
    `want`, so `join` simply picks the concrete side."""
    if a == "Never" or a == "?": return b
    if b == "Never" or b == "?": return a
    if isinstance(a, tuple) and a[0] == "Flex": return b
    if isinstance(b, tuple) and b[0] == "Flex": return a
    if a == b: return a
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and a[0] in ("List", "Option"):
        j = join(a[1], b[1])
        return None if j is None else (a[0], j)
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == "Adt" and a[1] == b[1] and len(a) == len(b):
        js = [join(x, y) for x, y in zip(a[2], b[2])]
        return None if any(j is None for j in js) else ("Adt", a[1], tuple(js))
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] == "Fn" and len(a[1]) == len(b[1]):
        js = [join(x, y) for x, y in zip(a[1], b[1])] + [join(a[2], b[2])]
        return None if any(j is None for j in js) else ("Fn", tuple(js[:-1]), js[-1])
    return None


def _has_var(t):
    if isinstance(t, tuple):
        if t[0] == "Var": return True
        if t[0] in ("List", "Option"): return _has_var(t[1])
        if t[0] == "Adt": return any(_has_var(a) for a in t[2])
        if t[0] == "Fn": return any(_has_var(a) for a in t[1]) or _has_var(t[2])
    return False


def _vars_of(t):
    if isinstance(t, tuple):
        if t[0] == "Var": return {t[1]}
        if t[0] in ("List", "Option"): return _vars_of(t[1])
        if t[0] == "Adt": return set().union(*(_vars_of(a) for a in t[2])) if t[2] else set()
        if t[0] == "Fn": return set().union(_vars_of(t[2]), *(_vars_of(a) for a in t[1]))
    return set()


def unify(a, b, sub=None, flex=None):
    """Unify two types; returns a substitution {var_name: type} or None. Handles "?" (unknown).
    Only variables named in `flex` may be bound (None: any). The others are rigid — inside a generic
    function its own type parameters stand for an unknown type and match only themselves."""
    if sub is None: sub = {}
    bindable = lambda t: isinstance(t, tuple) and t[0] == "Var" and (flex is None or t[1] in flex)
    if bindable(a): a = sub.get(a[1], a)
    if bindable(b): b = sub.get(b[1], b)
    if a == b or a == "?" or b == "?":
        return sub
    if bindable(a):
        if a[1] in _vars_of(b): return None  # occurs check
        sub[a[1]] = b; return sub
    if bindable(b):
        if b[1] in _vars_of(a): return None
        sub[b[1]] = a; return sub
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] and a[0] in ("List", "Option"):
        return unify(a[1], b[1], sub, flex)
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == "Adt" and a[1] == b[1] and len(a) == len(b):
        for x, y in zip(a[2], b[2]):
            sub = unify(x, y, sub, flex)
            if sub is None: return None
        return sub
    if isinstance(a, tuple) and isinstance(b, tuple) and a[0] == b[0] == "Fn" and len(a[1]) == len(b[1]):
        for x, y in zip(a[1] + (a[2],), b[1] + (b[2],)):
            sub = unify(x, y, sub, flex)
            if sub is None: return None
        return sub
    return None


def _close(t, flex):
    """Replace type variables in `flex` (a callee's, left unbound by a call) with "?" (unknown)."""
    if isinstance(t, tuple) and t[0] == "Var" and t[1] in flex: return "?"
    if isinstance(t, tuple) and t[0] in ("List", "Option"): return (t[0], _close(t[1], flex))
    if isinstance(t, tuple) and t[0] == "Adt": return ("Adt", t[1], tuple(_close(a, flex) for a in t[2]))
    if isinstance(t, tuple) and t[0] == "Fn": return ("Fn", tuple(_close(a, flex) for a in t[1]), _close(t[2], flex))
    return t


def subst(sub, t):
    if isinstance(t, tuple) and t[0] == "Var":
        return sub.get(t[1], t)
    if isinstance(t, tuple) and t[0] in ("List", "Option"):
        return (t[0], subst(sub, t[1]))
    if isinstance(t, tuple) and t[0] == "Adt":
        return ("Adt", t[1], tuple(subst(sub, a) for a in t[2]))
    if isinstance(t, tuple) and t[0] == "Fn":
        return ("Fn", tuple(subst(sub, a) for a in t[1]), subst(sub, t[2]))
    return t


FAILS = ("E_OVERFLOW", "E_REQUIRES", "E_ENSURES", "E_FAILS", "E_INVARIANT", "E_TYPE_INVARIANT", "E_DECREASES", "fail")
# ToDo R8: the codes an expected-failure test may demand, and the substring each one contributes to
# the compiled Rust panic message (the interpreter compares the code itself, not the message)


def mentions(t, part): return t == part or isinstance(t, tuple) and any(mentions(x, part) for x in t)


def subst_flex(flex, t, seen=(), unresolved="?"):
    """ToDo R7: replace flexible inference variables by their recorded resolutions; an unresolved
    variable becomes `?` again (the Rust backend compiles it as `()`). A resolution may itself
    contain variables (R16: a first use as a list fixes `List<fresh>`), so it is substituted too."""
    if isinstance(t, tuple) and t[0] == "Flex":
        r = flex.get(t[1])
        if r is None or t[1] in seen:
            return unresolved
        return subst_flex(flex, r, seen + (t[1],), unresolved)
    if isinstance(t, tuple) and t[0] in ("List", "Option"):
        return (t[0], subst_flex(flex, t[1], seen, unresolved))
    if isinstance(t, tuple) and t[0] == "Adt":
        return ("Adt", t[1], tuple(subst_flex(flex, a, seen, unresolved) for a in t[2]))
    if isinstance(t, tuple) and t[0] == "Fn":
        return ("Fn", tuple(subst_flex(flex, a, seen, unresolved) for a in t[1]),
                subst_flex(flex, t[2], seen, unresolved))
    return t


class Checker:
    """Types are monomorphic and fully annotated at fn boundaries; effects are
    inferred per expression (with the path of their first origin) and compared
    to the declared set."""

    def __init__(self, mod):
        self.mod, self.errors, self.warnings, self.in_test = mod, [], list(getattr(mod, "notes", ())), False
        self.inferred = {}  # v0.105: path -> the type as it was before earlier uses were looked up
        self.holes = {}  # v0.94: path -> (type, environment, number) of the holes of the current item
        self.cur_fail_type = None
        self.cur_fn = None
        self.tparams = ()
        self.compared = set()
        self.in_acquire = self.in_release = False
        # ToDo R7: flexible inference variables for `?`-carrying let bindings (Result<?, Int> ...).
        # The first use fixes each variable; a conflicting later use is E_TYPE with both locations.
        self.flex, self.flex_loc, self.flex_n, self.cur_lets = {}, {}, 0, {}
        self.sorted = []

    def _flexify(self, t):
        """Replace every `?` in `t` with a fresh flexible variable owned by the current fn."""
        if t == "?":
            i = self.flex_n; self.flex_n += 1
            self.flex.setdefault(i, None)
            return ("Flex", i)
        if isinstance(t, tuple) and t[0] in ("List", "Option"):
            return (t[0], self._flexify(t[1]))
        if isinstance(t, tuple) and t[0] == "Adt":
            return ("Adt", t[1], tuple(self._flexify(a) for a in t[2]))
        if isinstance(t, tuple) and t[0] == "Fn":
            return ("Fn", tuple(self._flexify(a) for a in t[1]), self._flexify(t[2]))
        return t

    def _resolve_flex(self, got, want, path):
        """Substitute the recorded resolutions into both sides, fixing still-unresolved variables
        from the matching position of the other side. A conflicting second use raises E_TYPE with
        both paths."""
        def is_soft(b):  # nothing concrete to fix against
            return b == "?" or (isinstance(b, tuple) and b[0] == "Flex")

        def walk(a, b):
            if isinstance(a, tuple) and a[0] == "Flex":
                i = a[1]
                if self.flex.get(i) is None:
                    if b is not None and not is_soft(b):
                        if mentions(self.known(b), a):  # v0.105
                            raise AxError("E_TYPE", f"the type of this value would contain itself: it is used as {tstr(b)} where its own elements are expected", path)
                        self.flex[i] = b; self.flex_loc[i] = path
                        return b
                    return a
                r = self.flex[i]
                if b is not None and not is_soft(b) and join(r, b) is None:
                    raise self._flex_conflict(i, tstr(b), path)
                return r
            if (isinstance(a, tuple) and a[0] in ("List", "Option") and isinstance(b, tuple)
                    and b[0] == a[0]):
                return (a[0], walk(a[1], b[1]))
            if (isinstance(a, tuple) and a[0] == "Adt" and isinstance(b, tuple)
                    and b[0] == "Adt" and a[1] == b[1]):
                return ("Adt", a[1], tuple(walk(x, y) for x, y in zip(a[2], b[2])))
            if (isinstance(a, tuple) and a[0] == "Fn" and isinstance(b, tuple) and b[0] == "Fn"
                    and len(a[1]) == len(b[1])):
                return ("Fn", tuple(walk(x, y) for x, y in zip(a[1], b[1])), walk(a[2], b[2]))
            return a
        return walk(got, want), walk(want, got)

    def meet(self, a, b, path):
        """`join`; when the item has holes, a hole on one side takes the type of the other."""
        if self.holes and "Never" not in (a, b): a, b = self._resolve_flex(a, b, path)
        return join(a, b)

    def warn_once(self, w):
        """The surface translation can duplicate code: one warning per source line."""
        ln = node_line(self.mod, w["path"])
        if ln: w = {**w, "line": ln}
        if not any(x["code"] == w["code"] and (x.get("line") == ln if ln else x["path"] == w["path"])
                   for x in self.warnings): self.warnings.append(w)

    def report_holes(self):
        """W_HOLE for every hole of the item just checked, with what is needed there and what is in scope."""
        found = {}
        for path, (t, env, n) in self.holes.items():
            ty = subst_flex(self.flex, t)
            key = (path.split("/")[0], path if n is None else n)
            if key not in found or has_hole(found[key][1]): found[key] = (path, ty, env)
        types = self.mod.__dict__.setdefault("hole_types", {})
        for key, (path, ty, env) in found.items():
            types[key] = tstr(ty)
            scope = scope_of(env, lambda v: tstr(subst_flex(self.flex, v)))
            self.warnings.append({
                "code": "W_HOLE", "path": path, "expected": tstr(ty),
                "message": "hole: " + ("its type is not determined by its context" if ty == "?" else f"a value of type {tstr(ty)} is needed"),
                "in_scope": [f"{n}: {s}" for n, s in scope.items() if s != "Unit"],
                "fix": "replace `??` with an expression" + ("; `?? : T` states its type" if ty == "?" else "")})
        self.holes = {}

    def _loc(self, path):
        ln = node_line(self.mod, path)
        return f"line {ln} ({path})" if ln else path

    def _flex_conflict(self, i, wanted, path):
        """ToDo R16: name the type the first use fixed and both locations."""
        return AxError("E_TYPE",
                       f"conflicting uses of the same value: it is used as {tstr(self.flex[i])} at "
                       f"{self._loc(self.flex_loc[i])} and as {wanted} at {self._loc(path)}",
                       path, fix="both uses must agree on one type, or annotate the binding "
                                 "explicitly (e.g. `let r: Result<Int, Int> = ...`)")

    def conflict(self, path, wanted, at):
        """The error for a value at `path` whose type only an earlier use has shown (see `known`), if it is one: with both uses."""
        t = self.inferred.get(path); i = t[1] if t and t[0] == "Flex" else None
        while isinstance(self.flex.get(i), tuple) and self.flex[i][0] == "Flex" and self.flex[i][1] != i: i = self.flex[i][1]
        return self._flex_conflict(i, wanted, at) if i in self.flex_loc else None

    def want(self, got, want, path, what):
        got, want = self._resolve_flex(got, want, path)  # ToDo R7: fix `?`-vars at their first use
        if join(got, want) is None:
            raise self.conflict(path, tstr(want), path) or AxError("E_TYPE", f"{what}: expected {tstr(want)}, got {tstr(got)}", path,
                          fix=surface_fix("convert it: (to_str x)", "convert it: `to_str(x)`") if want == "Str" and what.endswith("'+'") else
                          "take the value out: `match r { Ok(v) => ..., Err(e) => ... }`" if isinstance(got, tuple) and got[:2] == ("Adt", RESULT) and join(got[2][0], want) is not None else
                          f"write `Ok(x)`; or let the function fail: `-> {tstr(want[2][0])}`, `effects fail {tstr(want[2][1])}` and `fail(...)`" if isinstance(want, tuple) and want[:2] == ("Adt", RESULT) and join(want[2][0], got) is not None else None)

    def as_declared(self, node, i, got, path, name):
        """`let x: T = value`: the value must have the type T, and x has it (v0.105; the annotation used to be ignored). Returns the type of x."""
        d = getattr(self.mod, "declared", {}).get((id(node), i))
        if d is None or d[0] is not node: return got
        want = parse_type(d[1], path, self.tparams)
        if has_hole(want):  # v0.107: the pattern of `let (a, b) = value` says how many values there are
            got, w = self._resolve_flex(got, want, path); t = join(got, w)
            if t is not None: return t
            raise AxError("E_TYPE", f"the pattern {tstr(want).replace('?', '_')} does not fit {tstr(got)}", path,
                          fix=f"write a name or `_` for each of the {tuple_size(got[1])} values" if isinstance(got, tuple) and got[0] == "Adt" and tuple_size(got[1]) not in (0, tuple_size(want[1])) else None)
        try: self.want(got, want, path, f"the value of '{re.sub(r'__[0-9]+$', '', name)}'" if name != "it" else "a value that nothing reads")
        except AxError as x: x.d.setdefault("fix", f"it is declared {tstr(want)}: convert the value or change the declaration"); raise
        return want

    def elem(self, t, path, what):
        if t in ("Never", "?"): return t
        before = self.inferred.get(path)
        if before and before[0] == "List" and self.known(before) == t: return before[1]
        if isinstance(t, tuple) and t[0] == "Flex":
            # ToDo R16: a `?`-variable used as a list. Unresolved: this first use fixes it as a list
            # of a fresh variable; resolved to a non-list: a conflict naming both uses.
            i = t[1]
            r = self.flex.get(i)
            if r is None:
                e = self._flexify("?")
                self.flex[i] = ("List", e); self.flex_loc[i] = path
                return e
            if isinstance(r, tuple) and r[0] == "List": return r[1]
            if r == "Never": return r
            raise self._flex_conflict(i, f"a list ({what})", path)
        if isinstance(t, tuple) and t[0] == "List": return t[1]
        raise self.conflict(path, f"a list ({what})", path) or AxError("E_TYPE", f"{what}: expected a list, got {tstr(t)}", path, fix=surface_fix("(chars s)", "`s.chars()`") + " is the list of the characters" if t == "Str" else None)

    def _inst_fields(self, st, fields):
        """Instantiate a constructor's declared field types with the type arguments of the use
        (v0.66 generic sum types); non-generic types pass through unchanged."""
        if isinstance(st, tuple) and st[0] == "Adt" and st[2]:
            sub = {p: a for p, a in zip(TARITY.get(st[1], []), st[2])}
            return [(n, subst(sub, t)) for n, t in fields]
        return fields

    def known(self, t, seen=()):
        """t with everything that earlier uses have shown (v0.105): `xs[0] + "a"` after `xs.push("b")` adds strings, though `var xs = []` did not say so."""
        if t[0] == "Flex": r = self.flex.get(t[1]); return t if r is None or t[1] in seen else self.known(r, seen + (t[1],)) if isinstance(r, tuple) else r
        sub = lambda x: self.known(x, seen) if isinstance(x, tuple) else x
        if t[0] in ("List", "Option"): return (t[0], sub(t[1]))
        if t[0] == "Adt" and t[2]: return ("Adt", t[1], tuple(map(sub, t[2])))
        if t[0] == "Fn": return ("Fn", tuple(map(sub, t[1])), sub(t[2]))
        return t

    def sortable(self, el, path):
        """Lists of Int and Str have an order. An element type that is not known yet is checked again at the end of the function (v0.105)."""
        t = subst_flex(self.flex, el, unresolved="?")
        if t not in ("Int", "Str", "?", "Never"): raise AxError("E_TYPE", f"sort needs a list of Int or Str, got {tstr(('List', t))}", path)

    def seq(self, t, path, what):
        """Element type for operations that accept a list or a string (a string's elements are 1-char strings)."""
        if t == "Str": return "Str"
        if isinstance(t, tuple) and t[0] == "Flex" and self.flex.get(t[1]) == "Str": return "Str"
        return self.elem(t, path, what + " (a list or a string)")

    def tc(self, e, env, path):
        t, ef = self._tc(e, env, path)
        if isinstance(t, tuple):
            before, t = t, self.known(t)
            if before != t: self.inferred[path] = before
        if isinstance(e, list) and e and e[0] in ("let", "do") and f"{path}/{len(e) - 1}" in self.inferred: self.inferred[path] = self.inferred[f"{path}/{len(e) - 1}"]
        if isinstance(t, tuple) and fn_nested(t):  # ToDo P1-4 part 2: not supported yet
            raise AxError("E_TYPE", f"function values cannot be stored in lists, options or data types "
                          f"yet (got {tstr(t)})", path, fix="pass the function as a parameter instead")
        return t, ef

    def fn_value_type(self, name, path):
        """ToDo P1-4 part 2: a named function used as a value — pure and non-generic only."""
        fn = self.mod.fns.get(str(name))
        if fn is None or str(name) in CTORS:
            return None
        if getattr(fn, "type_params", None):
            raise AxError("E_TYPE", f"generic function '{name}' cannot be used as a value yet", path,
                          fix=f"wrap it in a lambda with concrete types, e.g. |x: Int| {name}(x)")
        if fn.effects:
            raise AxError("E_EFFECT", f"'{name}' has effects ({', '.join(sorted(fn.effects))}); only pure "
                          "functions can be used as values", path, fix="call it directly, or make it pure")
        return ("Fn", tuple(t for _, t in fn.params), fn.ret)

    def tc_lambda(self, e, env, path, expected):
        """ToDo P1-4 part 2: a lambda used as a value. Untyped parameters take their types from the
        expected function type (a parameter of type Fn, a let annotation, the return type); the
        body must be pure (function types carry no effects)."""
        ps = lam_params(e, path)
        if expected is not None and len(expected[1]) != len(ps):
            raise AxError("E_TYPE", f"the lambda takes {len(ps)} parameter(s), but {tstr(expected)} takes "
                          f"{len(expected[1])}", path)
        env2, ptypes = dict(env), []
        for i, (pn, pt) in enumerate(ps):
            if pn in RESERVED or pn in env2:
                raise AxError("E_SHADOW", f"lambda parameter '{pn}' is reserved or already bound", path)
            want_t = expected[1][i] if expected is not None else None
            if pt is not None:
                t = parse_type(pt, f"{path}/1/{i}", self.tparams)
                if want_t is not None and not self._open(want_t) and join(t, want_t) is None:
                    raise AxError("E_TYPE", f"lambda parameter '{pn}' is {tstr(t)}, but the function type "
                                  f"needs {tstr(want_t)}", path)
            elif want_t is not None and not self._open(want_t) and not has_hole(want_t):
                t = want_t
            else:
                if pn[:7] == "match_t": raise AxError("E_TYPE", "cannot infer the types in the pattern of a lambda", path, fix="annotate a parameter and take it apart in the body: `|p: (Int, Str)| { let (a, b) = p ... }`")  # v0.107
                raise AxError("E_TYPE", f"cannot infer the type of lambda parameter '{pn}'", path,
                              fix=f"annotate it, e.g. |{pn}: Int| ..., or pass the lambda where a function "
                                  "type is expected")
            env2[pn] = t; ptypes.append(t)
        if expected is not None and isinstance(expected[2], tuple) and expected[2][0] == "Fn":
            bt, be = self.tc_expect(e[2], env2, f"{path}/2", expected[2], "lambda result")
        else:
            bt, be = self.tc(e[2], env2, f"{path}/2")
            if expected is not None and not self._open(expected[2]):
                self.want(bt, expected[2], f"{path}/2", "lambda result")
        if be:
            k = sorted(be)[0]
            raise AxError("E_EFFECT", f"a lambda used as a value must be pure; it performs '{k}'", be[k],
                          fix="function types carry no effects: do the effect outside the lambda")
        t = ("Fn", tuple(ptypes), bt)
        self.mod.__dict__.setdefault("lambda_types", {})[id(e)] = t  # for the Rust backend
        return t, {}

    def _open(self, t):
        """Does `t` mention a type variable that is not yet known here? The current function's own
        (rigid) type parameters are known; a callee's still-unbound ones (`A@f`) are not."""
        return any("@" in v or v not in self.tparams for v in _vars_of(t))

    def tc_expect(self, e, env, path, expected, what="value"):
        """Check `e` against a known type; a lambda takes its parameter types from a function type."""
        if isinstance(expected, tuple) and expected[0] == "Fn" and is_lambda(e):
            return self.tc_lambda(e, env, path, expected)
        t, ef = self.tc(e, env, path)
        self.want(t, expected, path, what)
        return t, ef

    def _tc(self, e, env, path):
        if isinstance(e, bool): return "Bool", {}
        if isinstance(e, U64): return "U64", {}
        if isinstance(e, int): return "Int", {}
        if isinstance(e, float): return "Float", {}
        if isinstance(e, Str): return "Str", {}
        if isinstance(e, Sym):
            if e == "unit": return "Unit", {}
            if e in env: return env[e], {}
            fv = self.fn_value_type(e, path)  # ToDo P1-4 part 2: a function used as a value
            if fv is not None: return fv, {}
            raise AxError("E_UNBOUND", f"unbound name '{e}'", path, fix=suggest(e, env))
        if not isinstance(e, list) or not e: raise AxError("E_FORM", "empty expression ()", path)
        h, args = e[0], e[1:]
        if not isinstance(h, Sym): raise AxError("E_FORM", f"call head must be a name, got {show(h)}", path)
        P = lambda i: f"{path}/{i}"
        sub = lambda i, en=None: self.tc(e[i], env if en is None else en, P(i))

        def arity(n):
            if len(args) != n:
                raise AxError("E_ARITY", f"'{h}' takes {n} argument(s), got {len(args)}", path)

        if h == "??":
            if len(args) > 2: raise AxError("E_FORM", "a hole is (??) or (?? TYPE)", path)
            t = parse_type(e[1], P(1), self.tparams) if args and e[1] != "_" else self._flexify("?")
            self.holes[path] = (t, dict(env), e[2] if len(args) == 2 else None)
            return t, {}
        if h in env and isinstance(env[h], tuple) and env[h][0] == "Fn":
            # ToDo P1-4 part 2: a call through a function value (a parameter or local of type Fn);
            # a local of another type does not hide a function or builtin of the same name
            ft = env[h]
            for i, a in enumerate(args, 1):
                if is_kw(a):
                    raise AxError("E_FORM", f"'{h}' is a function value: positional arguments only", P(i))
            if len(args) != len(ft[1]):
                raise AxError("E_ARITY", f"'{h}' takes {len(ft[1])} argument(s), got {len(args)}", path)
            effs = {}
            for i, (a, pt) in enumerate(zip(args, ft[1]), 1):
                _, ef = self.tc_expect(a, env, P(i), pt, f"argument {i} of '{h}'")
                effs = U(effs, ef)
            return ft[2], effs

        if h == "loop":
            lvars, cl = loop_parts(e, path)
            env2, effs, holes = dict(env), {}, []
            for n, t, init, vp in lvars:
                if n in RESERVED or n in env2:
                    raise AxError("E_SHADOW", f"loop variable '{n}' is reserved or already bound", vp,
                                  fix="choose a fresh name")
                it_, ie = self.tc(init, env, vp + "/2")
                if t == "_":  # inferred from the initial value (refined below from the next value if needed)
                    ty = it_
                    if has_hole(ty) or ty == "Never": holes.append((n, vp))
                else:
                    ty = parse_type(t, vp, self.tparams)
                    self.want(it_, ty, vp + "/2", f"initial value of '{n}'")
                env2[n] = ty; effs = U(effs, ie)
            for n, vp in holes:  # e.g. `var out = []`: learn the element type from how the loop updates it
                k_ = [x[0] for x in lvars].index(n)
                try:
                    env3 = dict(env2)
                    for wn, wx in cl.get("with", (0, []))[1]: env3[wn] = self.tc(wx, env3, path)[0]
                    j = join(env2[n], self.tc(cl["next"][1][k_], env3, path)[0])
                    if j is not None: env2[n] = j
                except AxError:
                    pass
                if has_hole(env2[n]) or env2[n] == "Never":
                    raise AxError("E_TYPE", f"cannot infer the type of '{re.sub(r'__[0-9]+$', '', n)}' "
                                  f"({tstr(env2[n])})", vp, fix="annotate it, e.g. var xs: List<Int> = []")
            ii, invs = cl.get("invariant", (0, []))
            for k, inv in enumerate(invs, 1): self.contract(inv, env2, f"{path}/{ii}/{k}")
            di, (dec,) = cl["decreases"]
            if is_guess(dec):  # v0.110: the surface parser does not know the types
                def is_int(x):
                    try: t = self.tc(x, env2, f"{path}/{di}/1")[0]
                    except AxError: return True  # reported below, as for any other expression
                    return t in ("Int", "Never") or has_hole(t)
                import axon_surface; axon_surface.settle(e[di], is_int); dec = e[di][1]
            if unchecked(dec):
                self.warn_once({"code": "W_TERMINATION_UNCHECKED", "path": path,
                                "message": "no termination measure could be inferred for this loop: nothing "
                                           "checks that it ends, and no contract that relies on it can be proved",
                                "fix": "add `decreases EXPR` after the condition: a non-negative Int that "
                                       "shrinks every iteration"})
                dt, de = "Int", {}
            else: dt, de = self.tc(dec, env2, f"{path}/{di}/1")
            self.want(dt, "Int", f"{path}/{di}/1", "decreases measure")
            if de: raise AxError("E_IMPURE_CONTRACT", "decreases measure must be pure", f"{path}/{di}/1")
            ui, (until,) = cl["until"]
            ut, ue = self.tc(until, env2, f"{path}/{ui}/1"); self.want(ut, "Bool", f"{path}/{ui}/1", "until")
            wi, ws = cl.get("with", (0, []))
            env3 = dict(env2)
            for k, (wn, wx) in enumerate(ws, 1):
                if wn in RESERVED or wn in env3:
                    raise AxError("E_SHADOW", f"'{wn}' is reserved or already bound", f"{path}/{wi}/{k}")
                wt, we = self.tc(wx, env3, f"{path}/{wi}/{k}/1")
                wt = self.as_declared(ws[k - 1], 1, self._flexify(wt), f"{path}/{wi}/{k}/1", wn)
                env3[wn] = self.cur_lets[id(ws[k - 1])] = wt; effs = U(effs, we)
            ni, nexts = cl["next"]
            for k, (nx, (n, _, _, _)) in enumerate(zip(nexts, lvars), 1):
                nt, ne = self.tc(nx, env3, f"{path}/{ni}/{k}")
                self.want(nt, env2[n], f"{path}/{ni}/{k}", f"next value of '{n}'"); effs = U(effs, ne)
            ri, (res,) = cl["result"]
            rt, re_ = self.tc(res, env2, f"{path}/{ri}/1")
            return rt, U(effs, ue, re_)
        if h == "if":
            arity(3)
            ct, ce = sub(1); self.want(ct, "Bool", P(1), "if condition")
            (tt, te), (ft, fe) = sub(2), sub(3)
            t = self.meet(tt, ft, path)
            if t is None: raise self.conflict(P(2), tstr(ft), path) or self.conflict(P(3), tstr(tt), path) or AxError("E_TYPE", f"if branches differ: {tstr(tt)} vs {tstr(ft)}", path)
            return t, U(ce, te, fe)
        if h == "let":
            arity(3)
            if not isinstance(e[1], Sym):
                raise AxError("E_FORM", "(let NAME VALUE BODY) needs a name", P(1))
            if e[1] in RESERVED:
                raise AxError("E_RESERVED", f"'{e[1]}' is a reserved builtin and cannot be a local name", P(1),
                              fix=f"rename it, e.g. '{e[1]}1' or another word (the surface syntax renames automatically)")
            if e[1] in env:
                raise AxError("E_SHADOW", f"'{e[1]}' is already bound; shadowing is not allowed", P(1),
                              fix="choose a fresh name")
            vt, ve = sub(2)
            vt = self._flexify(vt)  # ToDo R7: one flexible variable per `?`, fixed by the first use
            vt = self.as_declared(e, 2, vt, P(2), e[1])
            before = self.inferred.get(P(2))
            if before and self.known(before) == vt: vt = before  # its variables still tell where the type comes from
            self.cur_lets[id(e)] = vt
            bt, be = sub(3, {**env, e[1]: vt})
            return bt, U(ve, be)
        if h == "do":
            if not args: raise AxError("E_ARITY", "(do e1 ... en) needs at least one expression", path)
            t, effs = None, {}
            for i in range(1, len(e)):
                t, ef = sub(i); effs = U(effs, ef)
                self.as_declared(e, i, t, P(i), "it")
            return t, effs
        if h == "fail":
            arity(1); t, ef = sub(1)
            if self.cur_fail_type is None:
                raise AxError("E_EFFECT", "this function does not declare fail", path,
                              fix=surface_fix("declare it: (effects fail) or (effects (fail T))", "declare it in the head of the function: `effects fail`"))
            self.want(t, self.cur_fail_type, P(1), "fail payload")
            return "Never", U(ef, {"fail": path})
        if h == "try":  # v0.111: the failure of a call as a value
            arity(1); c = e[1]
            name = c[0] if isinstance(c, list) and c and isinstance(c[0], Sym) else None
            g = self.mod.fns.get(name) if name is not None and name not in env else None
            if g is None or "fail" not in g.effects:
                what = f"'{name}' cannot fail" if g is not None or name is not None and callee_params(self.mod, name) else "`try` takes the call of a function that may fail"
                raise AxError("E_EFFECT", what, path, fix="`try` turns the failure of a function with `effects fail` into a value; "
                              "leave it out here" + (" (a wrong index, an overflow or a broken contract is a mistake in the program: check the values before)" if g is None else ""))
            saved, self.cur_fail_type = self.cur_fail_type, g.fail_type or "Str"
            try: t, ef = sub(1)
            finally: self.cur_fail_type = saved
            for i, x in enumerate(c[1:], 1):
                if may_fail(x, self.mod):
                    raise AxError("E_EFFECT", f"an argument of '{name}' may fail as well, and `try` is about one call", f"{P(1)}/{i}", fix="compute the argument first: `let a = ...`, then `try " + f"{name}(a)`")
            return ("Adt", RESULT, (t, g.fail_type or "Str")), {k: v for k, v in ef.items() if k != "fail"}
        if h == "model":  # v0.112: the whole expression of a test
            from axon_model import clauses
            if path != f"test:{path[5:]}" or "/" in path: raise AxError("E_FORM", "a model is an item of its own: (test NAME (model ...))", path)
            state = None
            for k, x, i in clauses(e, path):
                if k != "init": continue
                t, ef = self.tc(x, env, P(i))
                if not (isinstance(t, tuple) and t[0] == "List") or has_hole(t[1]):
                    raise AxError("E_TYPE", f"`init` is the list of the states that the model starts in, got {tstr(t)}", P(i), fix="init [STATE, ...]")
                state = t[1]
                if ef: raise AxError("E_EFFECT", f"a model is pure; `init` performs '{sorted(ef)[0]}'", P(i))
            for k, x, i in clauses(e, path):
                if k in ("init", "limit"): continue
                exp = ("Fn", (state,), ("List", state) if k == "next" else "Bool")
                if not is_lambda(x) and not isinstance(x, Sym):
                    raise AxError("E_TYPE", f"`{k}` takes a function of the state", P(i), fix=f"`{k} |s| ...`, or the name of a function `fn f(s: {tstr(state)}) -> {tstr(exp[2])}`")
                self.tc_expect(x, env, P(i), exp, f"`{k}`")
            return "Bool", {}
        if h == "with-resource":
            arity(4)
            if not (isinstance(e[1], Sym) and not is_kw(e[1])):
                raise AxError("E_FORM", "(with-resource HANDLE ACQUIRE BODY RELEASE) needs a handle name", path)
            if e[1] in RESERVED or e[1] in env:
                raise AxError("E_SHADOW", f"handle '{e[1]}' is reserved or already bound", P(1))
            env2 = {**env, e[1]: "File"}
            oa, orr = self.in_acquire, self.in_release
            self.in_acquire = True
            at, ae = self.tc(e[2], env, P(2))
            self.in_acquire = False
            self.want(at, "File", P(2), "resource to acquire (must be (open ...))")
            bt, be = self.tc(e[3], env2, P(3))
            self.in_release = True
            rt, re_ = self.tc(e[4], env2, P(4))
            self.in_release = False
            self.want(rt, "Unit", P(4), "release expression (must be (close ...))")
            self.in_acquire, self.in_release = oa, orr
            return bt, U(ae, be, re_)
        if h == "nil":
            arity(1); return ("List", parse_type(e[1], P(1), self.tparams)), {}
        if h == "list":
            if not args: raise AxError("E_FORM", "(list) needs elements", path, fix=surface_fix("use (nil T) for an empty list", "write `[]`"))
            t0, effs = sub(1)
            for i in range(2, len(e)):
                t, ef = sub(i); effs = U(effs, ef)
                j = self.meet(t0, t, P(i))
                if j is None: raise AxError("E_TYPE", f"list elements differ: {tstr(t0)} vs {tstr(t)}", P(i))
                t0 = j
            return ("List", t0), effs

        if h in ("forall", "exists"):
            if not (len(args) == 2 and isinstance(e[1], list) and len(e[1]) == 3 and isinstance(e[1][0], Sym)):
                raise AxError("E_FORM", f"({h} (NAME LO HI) BODY): NAME ranges over LO..HI-1", path)
            n = e[1][0]
            if n in RESERVED or n in env or n in CTORS:
                raise AxError("E_SHADOW", f"'{n}' is reserved or already bound", f"{path}/1/0", fix="choose a fresh name")
            (lt, le), (ht, he) = self.tc(e[1][1], env, f"{path}/1/1"), self.tc(e[1][2], env, f"{path}/1/2")
            self.want(lt, "Int", f"{path}/1/1", f"{h} lower bound"); self.want(ht, "Int", f"{path}/1/2", f"{h} upper bound")
            bt, be = self.tc(e[2], {**env, n: "Int"}, f"{path}/2")
            self.want(bt, "Bool", f"{path}/2", f"{h} body")
            if be: raise AxError("E_IMPURE_CONTRACT", f"{h} body must be pure, found {sorted(be)}", f"{path}/2")
            return "Bool", U(le, he)
        if h == "match":
            if len(args) < 2: raise AxError("E_FORM", "(match EXPR (case (Ctor binder...) BODY)...)", path)
            st, effs = sub(1)
            before = self.inferred.get(P(1))
            if before and before[0] != "Flex": st = before  # the variables of a case still tell where their types come from
            if self.holes: st = subst_flex(self.flex, st)
            if ctors_of(st) is None:
                raise AxError("E_TYPE", f"match needs a value of a declared type or Option, got {tstr(st)}", P(1),
                              fix="state the type of the hole: `?? : T`" if self.holes and st == "?" else
                              "`try` makes a Result of the call: `match try " + f"{e[1][0]}(...) {{ Ok(v) => ..., Err(e) => ... }}`" if isinstance(e[1], list) and e[1] and isinstance(e[1][0], Sym) and e[1][0] in self.mod.fns
                              and "fail" in self.mod.fns[e[1][0]].effects and any(case_parts(c, "")[0] in (OK, ERR) for c in e[2:]) else None)
            ctors, seen, rt = ctors_of(st), set(), "Never"
            for i in range(2, len(e)):
                cp = P(i)
                ctor, binders, body = case_parts(e[i], cp)
                if ctor not in ctors:
                    if tuple_size(ctor) or tuple_size(st[1]):  # v0.107
                        what = f"a pattern for {tuple_size(ctor)} values, `({', '.join('_' * tuple_size(ctor))})`," if tuple_size(ctor) else f"the constructor '{ctor}'"
                        raise AxError("E_TYPE", f"{what} does not fit {tstr(st)}", f"{cp}/1", fix=f"write ({', '.join('_' * tuple_size(st[1]))}) => ..." if tuple_size(st[1]) else
                                      f"its constructors are {', '.join(ctors)}")
                    raise AxError("E_TYPE", f"'{ctor}' is not a constructor of {tstr(st)}", f"{cp}/1",
                                  fix=suggest(ctor, ctors), constructors=list(ctors))
                if ctor in seen: raise AxError("E_REDUNDANT_CASE", f"case '{ctor}' appears twice", cp)
                fields = self._inst_fields(st, ctors[ctor])
                if len(binders) != len(fields):
                    raise AxError("E_ARITY", f"pattern '{ctor}' needs {len(fields)} binder(s)", f"{cp}/1",
                                  fix=surface_fix(f"({ctor}{''.join(' ' + f for f, _ in fields)})", "write " + pattern_text(ctor, fields)))
                env2 = dict(env)
                for b, (_, ft) in zip(binders, fields):
                    if b == "_": continue
                    if b in RESERVED or b in env2 or b in CTORS or is_kw(b):
                        raise AxError("E_SHADOW", f"binder '{b}' is reserved or already bound", f"{cp}/1",
                                      fix="choose a fresh name, or _ to ignore the field")
                    env2[b] = ft
                bt, be = self.tc(body, env2, f"{cp}/2")
                j = self.meet(rt, bt, f"{cp}/2")
                if j is None: raise AxError("E_TYPE", f"match cases differ: {tstr(rt)} vs {tstr(bt)}", f"{cp}/2")
                rt, effs = j, U(effs, be); seen.add(ctor)
            missing = [c for c in ctors if c not in seen]
            if missing:
                raise AxError("E_NONEXHAUSTIVE", f"match on {tstr(st)} does not handle: {', '.join(missing)}", path,
                              fix=surface_fix("add " + " ".join(f"(case ({c}{''.join(' ' + f for f, _ in ctors[c])}) ...)" for c in missing),
                                              "add " + ", ".join(f"`{pattern_text(c, ctors[c])} => ...`" for c in missing)))
            return rt, effs

        if h == "Some":
            arity(1); t, ef = sub(1); return ("Option", t), ef
        if h == "None":
            arity(0); return ("Option", "?"), {}
        if h == "lambda":
            if not is_lambda(e):
                raise AxError("E_FORM", "(lambda (PARAM...) BODY)", path)
            return self.tc_lambda(e, env, path, None)  # ToDo P1-4 part 2: lambdas are values
        if h == "field":
            if not (len(args) == 2 and isinstance(e[2], Sym)): raise AxError("E_FORM", "(field EXPR NAME)", path)
            st, ef = sub(1)
            if self.holes: st = subst_flex(self.flex, st)
            cs = ctors_of(st) if isinstance(st, tuple) and st[0] == "Adt" else None
            if not cs or len(cs) != 1:
                if e[2][:1] == "_" and e[2][1:].isdigit(): raise AxError("E_TYPE", f"`.{e[2][1:]}` needs a tuple, got {tstr(st)}", P(1), fix=f"write xs[{e[2][1:]}]" if st == "Str" or st[0] == "List" else "use match for types with several constructors" if cs else None)
                raise AxError("E_TYPE", f"field access '.{e[2]}' needs a record (a type with one constructor), "
                              f"got {tstr(st)}", P(1), fix="use match for types with several constructors")
            (cname, fields), = cs.items()
            fields = self._inst_fields(st, fields)
            for fname, ft in fields:
                if fname == e[2]: return ft, ef
            if e[2][:1] == "_" and e[2][1:].isdigit() or tuple_size(st[1]):  # v0.107
                raise AxError("E_UNBOUND", f"{tstr(st)} has no `.{e[2].removeprefix('_')}`", path, fix=f"this tuple has .0 to .{len(fields) - 1}" if tuple_size(st[1]) else f"its fields are {', '.join(f for f, _ in fields)}")
            raise AxError("E_UNBOUND", f"{tstr(st)} has no field '{e[2]}'", path, fix=suggest(e[2], [f for f, _ in fields]),
                          fields=[f for f, _ in fields])
        if h in HOF and h not in self.mod.fns:
            n_lam = HOF[h]
            arity(3 if h == "fold" else 2)
            lam = e[-1]
            if is_lambda(lam) and len(lam[1]) != n_lam:
                raise AxError("E_FORM", f"the last argument of '{h}' must be a lambda with {n_lam} parameter(s)",
                              P(len(e) - 1), fix="e.g. |x| x + 1" if n_lam == 1 else "e.g. |acc, x| acc + x")
            xt, effs = sub(1)
            el = self.elem(xt, P(1), h)
            if h == "fold":
                acc_t, ie = sub(2); effs = U(effs, ie)
                ptypes = [acc_t, el]
            else:
                ptypes = [el]
            if is_lambda(lam):
                env2 = dict(env)
                for (pn, ptf), pt in zip(lam_params(lam, P(len(e) - 1)), ptypes):
                    if pn in RESERVED or pn in env2:
                        raise AxError("E_SHADOW", f"lambda parameter '{pn}' is reserved or already bound", P(len(e) - 1))
                    if ptf is not None:  # ToDo P1-4 part 2: an annotated parameter must fit
                        at = parse_type(ptf, P(len(e) - 1), self.tparams)
                        self.want(pt, at, P(len(e) - 1), f"lambda parameter '{pn}'")
                        pt = at
                    env2[pn] = pt
                bt, be = self.tc(lam[2], env2, f"{P(len(e) - 1)}/2")
                if "fail" in be:
                    raise AxError("E_EFFECT", "fail inside a lambda is not supported; use a loop", be["fail"])
                effs = U(effs, be)
            else:  # ToDo P1-4 part 2: any function value of the right arity
                ft, fe = self.tc(lam, env, P(len(e) - 1)); effs = U(effs, fe)
                if not (isinstance(ft, tuple) and ft[0] == "Fn" and len(ft[1]) == n_lam):
                    raise AxError("E_TYPE", f"the last argument of '{h}' must be a lambda or a function of "
                                  f"{n_lam} parameter(s), got {tstr(ft)}", P(len(e) - 1),
                                  fix="e.g. |x| x + 1" if n_lam == 1 else "e.g. |acc, x| acc + x")
                for i, (pt, at) in enumerate(zip(ft[1], ptypes)):
                    self.want(at, pt, P(len(e) - 1), f"parameter {i + 1} of the function passed to '{h}'")
                bt = ft[2]
            if h in ("filter", "any", "all", "count", "position"):
                self.want(bt, "Bool", f"{P(len(e) - 1)}/2", f"{h} predicate")
            if h == "map": return ("List", bt), effs
            if h == "filter": return xt, effs
            if h in ("any", "all"): return "Bool", effs
            if h == "count": return "Int", effs
            if h == "position": return ("Option", "Int"), effs
            j = join(acc_t, bt)
            if j is None: raise AxError("E_TYPE", f"fold: the lambda returns {tstr(bt)}, the accumulator is "
                                        f"{tstr(acc_t)}", f"{P(len(e) - 1)}/2")
            return j, effs

        cp_ = callee_params(self.mod, h)
        if cp_ is not None:
            params, ret, ceffs = cp_
            if "fail" in ceffs and self.cur_fail_type is not None and h in self.mod.fns:
                cft = self.mod.fns[h].fail_type or "Str"
                if cft != self.cur_fail_type:
                    raise AxError("E_EFFECT",
                                  f"'{h}' fails with {tstr(cft)} but this function declares {tstr(self.cur_fail_type)}",
                                  path, fix=surface_fix("make both functions declare the same (effects (fail T)), ", "make both functions declare the same `effects fail T`, ") +
                                            "or introduce a sum type covering both")
            effs = {}
            # Positional is fine in tests (literals), for recursive self-calls, and — since
            # v0.28 — everywhere within a module: the author wrote both the signature and every
            # call site, so a swapped same-typed argument is self-inflicted and immediately
            # visible, not an API-boundary hazard. The rule is therefore a WARNING (the `fix`
            # still shows the named rewrite, which exposes a real swap) rather than a hard error.
            lit_ok = (self.in_test and all(is_literal(x) for x in args)) or h == self.cur_fn
            try:
                resolved = resolve_args(e, params, path, h, allow_positional=lit_ok)
            except AxError as err:
                if err.d.get("code") != "E_NAMED_REQUIRED":
                    raise
                w = dict(err.d); w["code"] = "W_NAMED_REQUIRED"
                self.warnings.append(w)
                resolved = resolve_args(e, params, path, h, allow_positional=True)
            arg_ts, deferred = [], []
            for k_, ((x, xp), (pn, pt)) in enumerate(zip(resolved, params)):
                if is_lambda(x) and isinstance(pt, tuple) and pt[0] == "Fn":
                    if _has_var(pt):  # its parameter types may depend on the other arguments
                        arg_ts.append(None); deferred.append(k_)
                        continue
                    t, ef = self.tc_lambda(x, env, xp, pt)  # ToDo P1-4 part 2
                else:
                    t, ef = self.tc(x, env, xp)
                arg_ts.append(t)
                if not _has_var(pt):
                    self.want(t, pt, xp, f"argument '{pn}' of '{h}'")
                effs = U(effs, ef)
            if any(_has_var(pt) for _, pt in params) or _has_var(ret):
                # The callee's type variables get fresh names ('@' cannot occur in a user type name),
                # so they never clash with the caller's own type parameters, which stay rigid.
                tvs = set(_vars_of(ret)).union(*(_vars_of(pt) for _, pt in params))
                fresh = {v: ("Var", f"{v}@{h}") for v in tvs}
                flex = {f[1] for f in fresh.values()}
                sub = {}
                for t, (pn, pt) in zip(arg_ts, params):
                    if t is None: continue  # a lambda, checked below
                    if self.holes: t = subst_flex(self.flex, t)
                    s2 = unify(subst(fresh, pt), t, dict(sub), flex)
                    if s2 is None:
                        raise AxError("E_TYPE", f"argument '{pn}' of '{h}': {tstr(t)} does not match {tstr(pt)}", path)
                    sub = s2
                for k_ in deferred:  # ToDo P1-4 part 2: lambdas, with the parameter types now known
                    (x, xp), (pn, pt) = resolved[k_], params[k_]
                    t, ef = self.tc_lambda(x, env, xp, subst(sub, subst(fresh, pt)))
                    effs = U(effs, ef)
                    s2 = unify(subst(fresh, pt), t, dict(sub), flex)
                    if s2 is None:
                        raise AxError("E_TYPE", f"argument '{pn}' of '{h}': {tstr(t)} does not match {tstr(pt)}", path)
                    sub = s2
                for v, b in sub.items():
                    if has_fn(b):
                        raise AxError("E_TYPE", f"a function type ({tstr(b)}) cannot instantiate the type "
                                      f"parameter '{v.partition('@')[0]}' of '{h}' yet", path)
                ret = _close(subst(sub, subst(fresh, ret)), flex)
                compared = getattr(self.mod.fns[h], "compared", set()) if h in self.mod.fns else set()
                for v in compared:
                    b = sub.get(fresh[v][1]) if v in fresh else None
                    if b is None:
                        continue  # left unconstrained by this call (e.g. an empty list)
                    if isinstance(b, tuple) and b[0] == "Var":
                        self.compared.add(b[1])  # bound to our own type parameter: we compare it too
                    elif b not in COMPARABLE:
                        declared = "Ord" in (getattr(self.mod.fns.get(h), "tbounds", {}) or {}).get(v, ())
                        raise AxError("E_TYPE", (f"constraint violated: '{h}' requires {v}: Ord, got {tstr(b)}"
                                                 if declared else
                                                 f"'{h}' compares its type parameter '{v}' ({tstr(b)})")
                                      + "; only Int, Float, U64 and Str are comparable", path)
            return ret, U(effs, {k: path for k in ceffs})
        for i, a in enumerate(args, 1):
            if is_kw(a):
                raise AxError("E_FORM", f"builtin '{h}' takes positional arguments only", P(i)) \
                    if h in RESERVED else AxError("E_UNBOUND", f"unknown function '{h}'", path,
                                                  fix=suggest_call(h, self.mod))

        ts, effs = [], {}
        for i in range(1, len(e)):
            t, ef = sub(i); ts.append(t); effs = U(effs, ef)
        if self.holes and len(ts) > 1 and (h in ARITH or h in CMP or h in ("fdiv", "min", "max", "=")):
            # v0.94: `?? * 1.5`: the first operand decides the type of an operator, so ask the others
            soft = lambda t: t == "?" or isinstance(t, tuple) and t[0] == "Flex"
            known = next((t for t in ts if not soft(t)), None)
            if soft(ts[0]) and known is not None: self.want(ts[0], known, P(1), "hole"); ts[0] = known

        def sig(argt, ret, extra=None):
            arity(len(argt))
            for i, (t, w) in enumerate(zip(ts, argt)): self.want(t, w, P(i + 1), f"argument {i + 1} of '{h}'")
            return ret, U(effs, extra or {})

        if h in ("+", "*", "and", "or"):  # variadic, at least 2 arguments
            if len(args) < 2: raise AxError("E_ARITY", f"'{h}' takes 2 or more arguments, got {len(args)}", path)
            want = "Int"
            if h in ("and", "or"): want = "Bool"
            elif h == "+" and ts[0] == "Str": want = "Str"  # string concatenation
            elif h == "+" and isinstance(ts[0], tuple) and ts[0][0] == "List": want = ts[0]  # list concatenation
            elif ts[0] in ("Float", "U64"): want = ts[0]  # float / wrapping u64 arithmetic (+ and *)
            for i, t in enumerate(ts): self.want(t, want, P(i + 1), f"argument {i + 1} of '{h}'")
            return want, effs
        num = ts[0] if ts and ts[0] in ("Float", "U64") else "Int"
        if h in ARITH:  # binary `-`; `+` and `*` are variadic above
            return sig([num, num], num)
        if h == "fdiv":  # surface `/`: truncating for Int, unsigned for U64, real division for Float
            return sig([num, num], num)
        if h == "to_float": return sig(["Int"], "Float")
        if h == "to_u64": return sig(["Int"], "U64")
        if h == "to_int": return sig(["U64"], "Int")
        if h == "neg": return sig([num], num)
        if h in PARTIAL_T and num == "U64": return sig(["U64", "U64"], "U64")
        if h in PARTIAL or h in PARTIAL_T: return sig(["Int", "Int"], "Int")
        if h in CMP:
            arity(2)
            if any(has_fn(t) for t in ts):
                raise AxError("E_TYPE", "functions cannot be compared", path)
            if ts[0] == "Str": return sig(["Str", "Str"], "Bool")  # code-point order
            if _has_var(ts[0]) or _has_var(ts[1]):
                self.compared |= _vars_of(ts[0]) | _vars_of(ts[1])
                self.want(ts[1], ts[0], P(2), f"both operands of '{h}'")
                return "Bool", effs
            if ts[0] in ("Float", "U64"): return sig([ts[0], ts[0]], "Bool")
            return sig(["Int", "Int"], "Bool")
        word = "U64" if ts and ts[0] == "U64" else "Int"
        if h in ("&", "|", "^"): return sig([word, word], word)
        if h in ("<<", ">>", "shl", "shr"): return sig([word, "Int"], word)  # the shift count is an Int
        if h == "~": return sig([word], word)
        if h in WORLD: return sig(*WORLD[h][:2], {WORLD[h][2]: path})
        if h in LIB and h not in self.mod.fns:
            return self.lib_type(h, ts, effs, path, arity, sig)
        if h in ("pop", "last"):
            arity(1); el = self.elem(ts[0], P(1), h)
            return (ts[0] if h == "pop" else el), effs
        if h == "slice":
            arity(3); self.seq(ts[0], P(1), "slice")
            self.want(ts[1], "Int", P(2), "from"); self.want(ts[2], "Int", P(3), "to")
            return ts[0], effs
        if h == "not": return sig(["Bool"], "Bool")
        if h == "concat": return sig(["Str", "Str"], "Str")
        if h == "open":
            if not self.in_acquire:
                raise AxError("E_EFFECT", "'open' must be the ACQUIRE of (with-resource HANDLE (open PATH) BODY (close HANDLE))", path)
            arity(1); t, ef = sub(1); self.want(t, "Str", P(1), "path")
            return "File", U(ef, {"io": path})
        if h == "close":
            if not self.in_release:
                raise AxError("E_EFFECT", "'close' must be the RELEASE of (with-resource HANDLE (open PATH) BODY (close HANDLE))", path)
            arity(1); t, ef = sub(1); self.want(t, "File", P(1), "handle")
            return "Unit", U(ef, {"io": path})
        if h == "read":
            arity(1); t, ef = sub(1); self.want(t, "File", P(1), "handle")
            return "Str", U(ef, {"io": path})
        if h == "print": return sig(["Str"], "Unit", {"io": path})
        if h in ("show", "=") and any(has_fn(t) for t in ts):  # ToDo P1-4 part 2
            raise AxError("E_TYPE", f"functions cannot be {'shown' if h == 'show' else 'compared'}", path)
        if h == "show": arity(1); return "Str", effs
        if h == "=":
            arity(2)
            if join(ts[0], ts[1]) is None:
                raise AxError("E_TYPE", f"'{surface_fix('=', '==')}' compares {tstr(ts[0])} with {tstr(ts[1])}", path)
            return "Bool", effs
        if h == "range": return sig(["Int"] * max(1, min(2, len(args))), ("List", "Int"))
        if h in ("min", "max"):
            num = ts[0] if ts and ts[0] in ("Float", "U64") else "Int"
            return sig([num, num], num)
        if h in STR_BUILTINS: return sig(STR_BUILTINS[h][0], STR_BUILTINS[h][1])
        if h == "len": arity(1); self.seq(ts[0], P(1), "len"); return "Int", effs
        if h == "get":
            arity(2); el = self.seq(ts[0], P(1), "get"); self.want(ts[1], "Int", P(2), "index")
            return el, effs
        if h == "set":
            arity(3); el = self.elem(ts[0], P(1), "set"); self.want(ts[1], "Int", P(2), "index")
            self.want(ts[2], el, P(3), "new element")
            return join(ts[0], ("List", ts[2])), effs
        if h == "push":
            arity(2); el = self.elem(ts[0], P(1), "push"); self.want(ts[1], el, P(2), "pushed element")
            return join(ts[0], ("List", ts[1])), effs
        if h == "cons":
            arity(2); el = self.elem(ts[1], P(2), "cons"); self.want(ts[0], el, P(1), "head")
            return join(ts[1], ("List", ts[0])), effs
        if h == "cat":
            arity(2); el = self.elem(ts[0], P(1), "cat"); self.want(ts[1], ("List", el), P(2), "second list")
            return join(ts[0], ts[1]), effs
        if h in env:  # ToDo P1-4 part 2: a local that is not a function value
            raise AxError("E_TYPE", f"'{h}' is a {tstr(env[h])}, not a function", path,
                          fix="only values of a function type Fn(...) -> T can be called")
        raise AxError("E_UNBOUND", f"unknown function '{h}'", path,
                      fix=suggest_call(h, self.mod))

    def lib_type(self, h, ts, effs, path, arity, sig):
        P = lambda i: f"{path}/{i}"
        if h in ("contains", "find"):
            arity(2)
            el = self.seq(ts[0], P(1), h)
            self.want(ts[1], el, P(2), f"argument 2 of '{h}'")
            return ("Bool" if h == "contains" else ("Option", "Int")), effs
        if h == "sort":
            arity(1); el = self.elem(ts[0], P(1), h)
            self.sorted.append((el, P(1))); self.sortable(el, P(1))
            return ts[0], effs
        if h == "reverse": arity(1); self.seq(ts[0], P(1), h); return ts[0], effs
        if h == "sum": return sig([("List", "Int")], "Int")
        if h == "chars": return sig(["Str"], ("List", "Str"))
        if h == "split": return sig(["Str", "Str"], ("List", "Str"))
        if h == "join": return sig([("List", "Str"), "Str"], "Str")
        if h in ("trim", "upper", "lower"): return sig(["Str"], "Str")
        if h in ("starts_with", "ends_with"): return sig(["Str", "Str"], "Bool")
        if h == "parse_int": return sig(["Str"], ("Option", "Int"))
        if h in _ASCII_P: return sig(["Str"], "Bool")
        if h == "to_str": arity(1); return "Str", effs
        if h == "abs": return sig(["Int"], "Int")
        if h in ("unwrap_or", "is_some", "is_none"):
            arity(2 if h == "unwrap_or" else 1)
            if not (ts[0] == "Never" or (isinstance(ts[0], tuple) and ts[0][0] == "Option")):
                raise AxError("E_TYPE", f"'{h}' needs an Option, got {tstr(ts[0])}", P(1), fix="write `match r { Ok(v) => ..., Err(e) => ... }`" if isinstance(ts[0], tuple) and ts[0][:2] == ("Adt", RESULT) else None)
            if h != "unwrap_or": return "Bool", effs
            inner = ts[0][1] if isinstance(ts[0], tuple) else "?"
            self.want(ts[1], inner, P(2), "default value")
            return join(inner, ts[1]), effs
        raise AxError("E_INTERNAL", f"no type rule for '{h}'", path)

    def contract(self, e, env, path):
        t, effs = self.tc(e, env, path); self.want(t, "Bool", path, "contract")
        if effs: raise AxError("E_IMPURE_CONTRACT", f"contracts must be pure, found {sorted(effs)}", path, fix="`try f(x)` cannot fail: compare it with `Ok(...)`" if set(effs) == {"fail"} else None)

    def check_fn(self, fn):
        p = f"fn:{fn.name}"
        env = dict(fn.params)
        self.cur_fn = fn.name
        self.in_acquire = self.in_release = False  # an error inside with-resource must not leak
        self.tparams = getattr(fn, "type_params", []) or []
        self.compared = set()
        self.cur_fail_type = getattr(fn, "fail_type", None)
        self.flex, self.flex_loc, self.flex_n, self.cur_lets = {}, {}, 0, {}  # ToDo R7: per-fn
        self.sorted = []
        self.holes = {}
        for pn, pt in list(fn.params) + [("result", fn.ret)]:  # ToDo P1-4 part 2
            if fn_nested(pt):
                raise AxError("E_TYPE", f"function values cannot be stored in lists, options or data types "
                              f"yet ('{pn}': {tstr(pt)})", p, fix="pass the function as a parameter instead")
        for i, r in enumerate(fn.requires): self.contract(r, env, f"{p}/requires[{i}]")
        for i, r in enumerate(fn.ensures): self.contract(r, {**env, "result": fn.ret}, f"{p}/ensures[{i}]")
        for i, r in enumerate(fn.fails):
            try: self.contract(r, env, f"{p}/fails[{i}]")
            except AxError as x:
                if x.d["code"] == "E_UNBOUND" and "'result'" in x.d["message"]: x.d["fix"] = "a failure has no result: write the condition about the parameters"
                raise
        t, effs = self.tc_expect(fn.body, env, f"{p}/body", fn.ret, "return value")
        for el, at in self.sorted: self.sortable(el, at)
        # ToDo R7: the resolved types of `?`-carrying let bindings (by node: two branches may use one name, v0.106), for the Rust backend (which
        # re-derives types on its own). A variable no use resolved is unconstrained, so `()` is a
        # valid Rust type for it; `_` is not always inferable (R16: `Result<Rc<Vec<_>>, i64>`).
        self.mod.infer_lets[fn.name] = {n: subst_flex(self.flex, tt, unresolved="Unit")
                                        for n, tt in self.cur_lets.items()}
        # ToDo P1-4 part 3: a type parameter with declared constraints gets exactly those; one
        # without keeps the inferred Comparable (Ord) constraint, with a warning (migration aid)
        tb = getattr(fn, "tbounds", {}) or {}
        inferred = set(self.compared)
        fn.compared_inferred = inferred
        for tp in sorted(inferred):
            if tp in tb and "Ord" not in tb[tp]:
                raise AxError("E_TYPE", f"type parameter '{tp}' is compared (ordered) but declares only "
                              f"{' + '.join(sorted(tb[tp]))}", p, fix=f"add the constraint: {tp}: Ord")
            if tp not in tb:
                self.warnings.append({"code": "W_IMPLICIT_CONSTRAINT", "path": p,
                                      "message": f"type parameter '{tp}' of '{fn.name}' is compared, so it "
                                                 "must be ordered, but the constraint is implicit",
                                      "fix": f"declare it: fn {fn.name}<{tp}: Ord>"})
        fn.compared = inferred | {tp for tp, cs in tb.items() if "Ord" in cs}
        extra = set(effs) - fn.effects
        if extra:
            k = sorted(extra)[0]
            raise AxError("E_EFFECT", f"body performs undeclared effect '{k}'", effs[k],
                          fix=surface_fix(f"declare it: (effects {' '.join(sorted(fn.effects | extra))})", f"declare it in the head of '{fn.name}': `effects {', '.join(sorted(fn.effects | extra))}`"),
                          declared=sorted(fn.effects), inferred=sorted(effs))
        for k in sorted(fn.effects - set(effs)):
            self.warnings.append({"code": "W_UNUSED_EFFECT", "path": p,
                                  "message": f"effect '{k}' is declared but never performed",
                                  "fix": f"remove it: (effects {' '.join(sorted(set(effs)))})"})

    def check_rules(self):
        """The invariants of the types (v0.109): pure and Bool, over the fields alone, and without making a value of the same type, which would need itself."""
        if not INVS: return
        calls, _ = call_graph(self.mod)
        for c, rules in INVS.items():
            tn = CTORS[c]; self.cur_fn, self.tparams, self.compared = f"type:{tn}", list(TARITY.get(tn, [])), set()
            for i, r in enumerate(rules):
                p = f"type:{tn}/invariant[{c}:{i}]"; self.flex, self.flex_loc, self.flex_n, self.cur_lets = {}, {}, 0, {}
                try:
                    self.contract(r, dict(TYPES[tn][c]), p)
                    if self.compared: raise AxError("E_TYPE", f"the invariant orders values of the type parameter {', '.join(sorted(self.compared))}, which may have no order", p, fix="use a concrete type, such as Int, for this field")
                    direct = {n for k, n in refs(r, set(), {f: Slot("", False) for f, _ in TYPES[tn][c]}, rules=False) if k == "fn" and n in self.mod.fns}
                    for n in sorted(set().union(*(reach(calls, d) for d in direct))) + [None]:
                        body = [r] if n is None else [self.mod.fns[n].body, *self.mod.fns[n].contracts()]
                        if any(makes(x, tn) for x in body):
                            raise AxError("E_FORM", f"the invariant of '{tn}' makes a value of '{tn}'" + (f" (in '{n}')" if n else "") + ", whose invariant would have to be checked first, and so on", p,
                                          fix="write the invariant about the fields alone")
                except AxError as err: self.errors.append(err.d)

    def check(self):
        # The Comparable constraint of a generic function depends on the generic functions it calls,
        # so infer it to a fixpoint first; otherwise the result would depend on declaration order.
        self.mod.settled = True  # set first: the hashes of types are needed while checking
        generic = [fn for fn in self.mod.fns.values() if getattr(fn, "type_params", None)]
        for fn in generic:  # a declared Ord holds for callers from the start (ToDo P1-4 part 3)
            fn.compared = {tp for tp, cs in (getattr(fn, "tbounds", {}) or {}).items() if "Ord" in cs}
        saved, changed = (self.errors, self.warnings), True
        while changed:
            changed = False
            for fn in generic:
                before = set(fn.compared)
                self.errors, self.warnings = [], []
                try: self.check_fn(fn)
                except AxError: pass
                fn.compared = set(fn.compared) | before
                changed |= fn.compared != before
        self.errors, self.warnings = saved
        ok, before = set(), len(self.errors)
        self.check_rules()
        broken_rules = len(self.errors) > before
        for fn in self.mod.fns.values():
            try: self.check_fn(fn); ok.add(fn.name)
            except AxError as err: self.errors.append(err.d)
            self.report_holes()
        for ex in getattr(self.mod, "externs", {}).values():  # ToDo P2-6: contracts at the boundary
            self.cur_fn, self.tparams, self.compared = ex.name, [], set()
            self.flex, self.flex_loc, self.flex_n, self.cur_lets = {}, {}, 0, {}
            try:
                for i, r in enumerate(ex.requires): self.contract(r, dict(ex.params), f"extern:{ex.name}/requires[{i}]")
                for i, r in enumerate(ex.ensures):
                    self.contract(r, {**dict(ex.params), "result": ex.ret}, f"extern:{ex.name}/ensures[{i}]")
            except AxError as err: self.errors.append(err.d)
            self.report_holes()
        # Nudge hand-written core toward the surface syntax (or flatter helpers) when a body is
        # deeply nested: that is exactly where parentheses get lost when authoring S-expressions.
        if not getattr(self.mod, "surface", False):
            for fn in self.mod.fns.values():
                d = nest_depth(fn.body)
                if d > DEEP_NEST:
                    self.warnings.append({
                        "code": "W_DEEP_NESTING", "path": f"fn:{fn.name}/body",
                        "message": f"body is deeply nested (depth {d})",
                        "fix": "write it in the surface syntax (.axs), which uses { } blocks, or split it into helper functions"})
        self.cur_fail_type = None
        self.in_test = True
        for name, e, code in self.mod.tests:
            try:
                t, effs = self.tc(e, {}, f"test:{name}")
                if code is None:  # ToDo R8: an expected-failure test may have any type
                    self.want(t, "Bool", f"test:{name}", "test")
                if any(k in effs for _, _, k in WORLD.values()): self.mod.__dict__.setdefault("world_tests", set()).add(name)
                if "io" in effs or ("ffi" in effs and not ffi_runnable(self.mod, Fn(
                        requires=[], ensures=[], body=e, params=[], ret="Unit", fail_type=None))):
                    # ToDo P2-6: ffi is fine when every extern it reaches is bound to C (both backends)
                    raise AxError("E_EFFECT", "tests may not perform io, or ffi through a Rust-only extern",
                                  f"test:{name}")
            except AxError as err: self.errors.append(err.d)
            self.report_holes()
        self.in_test = False
        if self.errors: settle_guesses(self.mod)
        return set() if broken_rules else ok  # code that makes such values cannot run


# ---------------------------------------------------------------- interpreter

DEEP = 3000  # the depth limit until v0.87; a property-test case still this deep after 2 s is E_DEPTH


class Interp:
    MAX_DEPTH = 100000  # ToDo P2-5 (v0.88): was 3000

    def __init__(self, mod, out=sys.stdout, world=None):
        self.world = world  # v0.96; None: a new calm one at the first call
        self.mod, self.depth, self.out, self.stack = mod, 0, out, []
        self.tail_iters, self.tail_top = 0, (None, 0)  # ToDo P2-5: the longest self tail loop

    def ev(self, e, env, path):
        if isinstance(e, bool) or isinstance(e, int) or isinstance(e, float): return e
        if isinstance(e, Str): return str(e)
        if isinstance(e, Sym):
            if e == "unit": return None
            try:
                return env[e]
            except KeyError:
                if e in self.mod.fns: return FnRef(str(e))  # ToDo P1-4 part 2: a function as a value
                raise
        h = e[0]
        if h == "lambda": return Closure(lam_names(e), e[2], env, path)  # ToDo P1-4 part 2
        if h in env and isinstance(env[h], (Closure, FnRef)):  # a call through a function value
            return self.apply(env[h], [self.ev(e[i], env, f"{path}/{i}") for i in range(1, len(e))], path)
        if h == "if": return self.ev(e[2], env, path + "/2") if self.ev(e[1], env, path + "/1") \
            else self.ev(e[3], env, path + "/3")
        if h == "let": return self.ev(e[3], {**env, e[1]: self.ev(e[2], env, path + "/2")}, path + "/3")
        if h == "do":
            r = None
            for i in range(1, len(e)): r = self.ev(e[i], env, f"{path}/{i}")
            return r
        if h == "fail": raise AxFail(self.ev(e[1], env, path + "/1"))
        if h == "try":
            try: v = self.ev(e[1], env, path + "/1")
            except AxFail as f: return Con(ERR, [f.value])
            return Con(OK, [v])
        if h == "model":
            from axon_model import search
            return search(self, e, path)["status"] == "passed"
        if h == "with-resource":
            v = self.ev(e[2], env, path + "/2")
            env2 = {**env, e[1]: v}
            try:
                return self.ev(e[3], env2, path + "/3")
            finally:
                self.ev(e[4], env2, path + "/4")  # release runs on return and on fail
        if h == "loop": return self.loop(e, env, path)
        if h == "??":
            ty = self.mod.__dict__.get("hole_types", {}).get((path.split("/")[0], e[2] if len(e) > 2 else path), "?")
            raise AxError("E_HOLE", "the program reached a hole" + (f": a value of type {ty} is needed here" if ty != "?" else ""),
                          path, expected=ty, in_scope=scope_of(env, dshow), fix="replace `??` with an expression")
        if h == "nil": return []
        if h in ("and", "or"):
            stop = h == "or"  # short-circuit value
            for i in range(1, len(e)):
                if bool(self.ev(e[i], env, f"{path}/{i}")) == stop: return stop
            return not stop
        if h in ("forall", "exists"):
            n, lo, hi = e[1][0], self.ev(e[1][1], env, path + "/1/1"), self.ev(e[1][2], env, path + "/1/2")
            want = h == "forall"
            for i in range(lo, hi):
                if _FIRED[0]: raise _Slow()  # a huge range must not outlive the per-case time
                if bool(self.ev(e[2], {**env, n: i}, path + "/2")) != want: return not want
            return want
        if h == "match":
            v = self.ev(e[1], env, path + "/1")
            for i in range(2, len(e)):
                _, pat, body = e[i]
                if pat[0] == v.ctor:
                    env2 = dict(env)
                    for b, fv in zip(pat[1:], v.fields):
                        if b != "_": env2[b] = fv
                    return self.ev(body, env2, f"{path}/{i}/2")
        if h == "Some": return SOME(self.ev(e[1], env, path + "/1"))
        if h == "None": return NONE()
        if h == "field":
            v = self.ev(e[1], env, path + "/1")
            names = [f for f, _ in TYPES[CTORS[v.ctor]][v.ctor]]
            return v.fields[names.index(e[2])]
        if h in HOF and h not in self.mod.fns:
            lam = e[-1]
            if is_lambda(lam):
                names = lam_names(lam)
                f = lambda *vals: self.ev(lam[2], {**env, **dict(zip(names, vals))}, f"{path}/{len(e) - 1}/2")
            else:  # ToDo P1-4 part 2: a function value
                fv = self.ev(lam, env, f"{path}/{len(e) - 1}")
                f = lambda *vals: self.apply(fv, list(vals), path)
            xs = self.ev(e[1], env, path + "/1")
            if h == "map": return [f(x) for x in xs]
            if h == "filter": return [x for x in xs if f(x)]
            # plain loops: C builtins over generators (any, all, sum, next) would add a level of C
            # recursion per call, and CPython limits that far below MAX_DEPTH (ToDo P2-5)
            if h == "any":
                for x in xs:
                    if f(x): return True
                return False
            if h == "all":
                for x in xs:
                    if not f(x): return False
                return True
            if h == "count":
                k = 0
                for x in xs:
                    if f(x): k += 1
                return k
            if h == "position":
                for i, x in enumerate(xs):
                    if f(x): return SOME(i)
                return NONE()
            acc = self.ev(e[2], env, path + "/2")
            for x in xs: acc = f(acc, x)
            return acc
        cp_ = callee_params(self.mod, h)
        if cp_ is not None:
            if h in getattr(self.mod, "externs", {}) and getattr(self.mod.externs[h], "c", None) is None:
                raise AxError("E_FFI", f"extern '{h}' can only be run in compiled Rust", path,
                              fix="compile with `axon.py rust FILE OUT` and call it from Rust, or bind a C "
                                  "symbol with (c ...) to run it here too")
            key = id(e)
            if key not in self.mod.__dict__.setdefault("argcache", {}):
                self.mod.argcache[key] = (e, resolve_args(e, cp_[0], path, h, allow_positional=True))
            vals = [self.ev(x, env, xp) for x, xp in self.mod.argcache[key][1]]
            if h in getattr(self.mod, "externs", {}): return self.call_c(self.mod.externs[h], vals, path)
            return self.make(h, vals, path) if h in CTORS else self.call(h, vals, path)
        a = [self.ev(e[i], env, f"{path}/{i}") for i in range(1, len(e))]
        if h == "list": return a
        if h in WORLD:
            a = [_flat(x) for x in a]
            if h == "random_int" and a[0] > a[1]:
                raise AxError("E_REQUIRES", "precondition of builtin 'random_int' violated: lo <= hi", path, args=[dshow(x) for x in a])
            if self.world is None:
                import axon_world
                self.world = axon_world.Calm()
            return self.world.call(h, a, path)
        if h in LIB:
            a = [_flat(x) for x in a]
            if h in ("contains", "find"):
                if isinstance(a[0], str): i = a[0].find(a[1])
                else: i = next((k for k, x in enumerate(a[0]) if x == a[1]), -1)
                return i >= 0 if h == "contains" else (SOME(i) if i >= 0 else NONE())
            if h == "sort": return sorted(a[0])
            if h == "reverse": return a[0][::-1]
            if h == "sum":
                acc = 0
                for x in a[0]:
                    acc = _i64(acc + x, "attempt to add with overflow", path)
                return acc
            if h == "chars": return list(a[0])
            if h == "split":
                if a[1] == "":
                    raise AxError("E_REQUIRES", "precondition of builtin 'split' violated: separator is not empty", path)
                return a[0].split(a[1])
            if h == "join": return a[1].join(a[0])
            if h == "trim": return a[0].strip(" \t\n\r")  # what `is_space` calls a space (v0.111); `str-trim` takes only spaces away
            if h == "upper": return "".join(c.upper() if "a" <= c <= "z" else c for c in a[0])
            if h == "lower": return "".join(c.lower() if "A" <= c <= "Z" else c for c in a[0])
            if h == "starts_with": return a[0].startswith(a[1])
            if h == "ends_with": return a[0].endswith(a[1])
            if h == "parse_int":
                r = _str_to_int(a[0]); return SOME(r[0]) if r else NONE()
            if h in _ASCII_P: return a[0] != "" and all(_ASCII_P[h](c) for c in a[0])
            if h == "to_str": return a[0] if isinstance(a[0], str) else vshow(a[0])
            if h == "abs": return _i64(abs(a[0]), "attempt to negate with overflow", path)
            if h == "unwrap_or": return a[0].fields[0] if a[0].ctor == "Some" else a[1]
            if h == "is_some": return a[0].ctor == "Some"
            if h == "is_none": return a[0].ctor == "None"
        if h not in _ROPE_OK:  # every other builtin sees plain str (isinstance checks, Python APIs)
            a = [x._flatten() if isinstance(x, Rope) else x for x in a]
        if h in ARITH:
            if h == "+" and a and isinstance(a[0], (str, Rope)):
                return functools.reduce(lambda x, y: Rope(x, y), a)
            if a and isinstance(a[0], (float, U64, list)):
                if h == "+" and _fresh(a):  # ToDo P2-5: appending to a fresh list
                    for ys in a[1:]: a[0].extend(ys)
                    return a[0]
                return functools.reduce(ARITH[h], a)  # floats, wrapping U64, list concatenation
            acc = a[0]
            for x in a[1:]:  # each step is checked: Rust folds left and panics on the first overflow
                acc = _i64(ARITH[h](acc, x),
                           {"+": "attempt to add with overflow", "-": "attempt to subtract with overflow",
                            "*": "attempt to multiply with overflow"}[h], path)
            return acc
        if h in PARTIAL_T:
            if a[1] == 0:
                raise AxError("E_REQUIRES", f"precondition of builtin '{h}' violated: divisor != 0", path,
                              args=[dshow(x) for x in a])
            if isinstance(a[0], U64): return a[0] // a[1] if h == "quot" else a[0] % a[1]
            if a[0] == I64_MIN and a[1] == -1 and h == "rem":
                # Rust's `i64::MIN % -1` panics (the remainder is computed through the overflowing
                # quotient); match it exactly. quot falls through: (a - r) // b is 2^63, caught
                # below as "attempt to divide with overflow" like Rust's `a / b`.
                raise AxError("E_OVERFLOW", "attempt to calculate the remainder with overflow", path)
            # truncating quot/rem without an overflowing intermediate quotient
            m = a[0] % a[1]
            r = m if m == 0 or (m < 0) == (a[0] < 0) else m - a[1]
            if h == "rem": return r
            return _i64((a[0] - r) // a[1], "attempt to divide with overflow", path)
        if h in ("pop", "last"):
            if not a[0]:
                raise AxError("E_REQUIRES", f"precondition of builtin '{h}' violated: list is not empty", path)
            return a[0][:-1] if h == "pop" else a[0][-1]
        if h == "slice":
            if not 0 <= a[1] <= a[2] <= len(a[0]):
                raise AxError("E_REQUIRES", "precondition of builtin 'slice' violated: 0 <= from <= to <= len",
                              path, args=[dshow(x) for x in a])
            return a[0][a[1]:a[2]]
        if h == "min": return min(a)
        if h == "max": return max(a)
        if h in STR_BUILTINS:
            _, _, pre, impl = STR_BUILTINS[h]
            a = [_flat(x) for x in a]
            if pre:
                ok, why = pre(*a)
                if not ok:
                    raise AxError("E_REQUIRES", f"precondition of builtin '{h}' violated: {why}", path,
                                  args=[dshow(x) for x in a])
            return impl(*a)
        if h == "range":
            if len(a) == 1 and a[0] < 0:
                raise AxError("E_REQUIRES", "precondition of builtin 'range' violated: n >= 0", path, args=[dshow(a[0])])
            return list(range(*a))
        if h == "fdiv":
            if a[1] == 0:
                raise AxError("E_REQUIRES", "precondition of builtin 'fdiv' violated: divisor != 0", path,
                              args=[dshow(x) for x in a], fix="establish the divisor is non-zero before the call")
            if isinstance(a[0], U64): return a[0] // a[1]
            return a[0] / a[1] if isinstance(a[0], float) else _i64(_trunc_div(a[0], a[1]), "attempt to divide with overflow", path)
        if h == "to_float":
            try: return float(a[0])
            except OverflowError:  # only reachable with the interpreter's unbounded Int; i64 always fits
                raise AxError("E_REQUIRES", "precondition of builtin 'to_float' violated: |n| < 2^1024", path,
                              args=[dshow(a[0])], fix="the Int is too large to be represented as a Float")
        if h == "neg":
            if isinstance(a[0], int) and not isinstance(a[0], U64):
                return _i64(-a[0], "attempt to negate with overflow", path)
            return -a[0]  # floats, or U64 (wraps via __neg__)
        if h == "to_u64": return U64(a[0])  # modulo 2^64, like C's (uint64_t) cast
        if h == "to_int":
            if a[0] > 2**63 - 1:
                raise AxError("E_REQUIRES", "precondition of builtin 'to_int' violated: value <= 9223372036854775807",
                              path, args=[dshow(a[0])], fix="reduce it first, e.g. with % or &")
            return int(a[0])
        if h in PARTIAL:
            if a[1] == 0:
                raise AxError("E_REQUIRES", f"precondition of builtin '{h}' violated: divisor != 0", path,
                              args=[dshow(x) for x in a], fix="establish the divisor is non-zero before the call")
            if a[0] == I64_MIN and a[1] == -1 and h == "mod":
                raise AxError("E_OVERFLOW", "attempt to calculate the remainder with overflow", path)
            if h == "div":
                return _i64(a[0] // a[1], "attempt to divide with overflow", path)
            return a[0] % a[1]  # floor mod, like Python and Rust's ax_mod (no intermediate overflow)
        if h in CMP: return CMP[h](*a)
        if h == "not": return not a[0]
        if h == "&": return a[0] & a[1]
        if h == "|": return a[0] | a[1]
        if h == "^": return a[0] ^ a[1]
        if h in ("<<", ">>", "shl", "shr"):
            if not 0 <= a[1] < 64:
                raise AxError("E_REQUIRES", f"precondition of builtin '{h}' violated: 0 <= shift < 64",
                              path, args=[dshow(x) for x in a], fix="keep the shift count in 0..63")
            if h in ("<<", "shl") and isinstance(a[0], int) and not isinstance(a[0], U64):
                return _i64(a[0] << a[1], "attempt to shift left with overflow", path)
            return (a[0] << a[1]) if h in ("<<", "shl") else (a[0] >> a[1])
        if h == "~": return ~a[0]
        if h == "=": return a[0] == a[1]
        if h == "concat": return Rope(a[0], a[1])
        if h == "show": return a[0] if isinstance(a[0], str) else vshow(a[0])
        if h == "open":
            try: return FileHandle(open(a[0]))
            except OSError as ex:
                raise AxError("E_REQUIRES", f"precondition of builtin 'open' violated: cannot open file ({ex})", path)
        if h == "read": return a[0].f.read()
        if h == "close": a[0].f.close(); return None
        if h == "print": print(a[0], file=self.out); return None
        if h == "len": return len(a[0])
        if h == "get":
            if not 0 <= a[1] < len(a[0]):
                raise AxError("E_REQUIRES", "precondition of builtin 'get' violated: 0 <= index < len",
                              path, args=[dshow(x) for x in a])
            return a[0][a[1]]
        if h == "push":
            if _fresh(a): a[0].append(a[1]); return a[0]
            return a[0] + [a[1]]
        if h == "cons": return [a[0]] + a[1]
        if h == "cat":
            if _fresh(a): a[0].extend(a[1]); return a[0]
            return a[0] + a[1]
        if h == "set":
            if not 0 <= a[1] < len(a[0]):
                raise AxError("E_REQUIRES", "precondition of builtin 'set' violated: 0 <= index < len",
                              path, args=[dshow(x) for x in a])
            if _fresh(a): a[0][a[1]] = a[2]; return a[0]
            r = list(a[0]); r[a[1]] = a[2]
            return r
        raise AxError("E_INTERNAL", f"cannot evaluate '{h}'", path)

    def loop(self, e, env, path):
        """Iterative (constant stack). Invariants are checked before every iteration; the
        measure must be >= 0 and strictly decrease whenever the loop continues."""
        lvars, cl = loop_parts(e, path)
        env2 = dict(env)
        for n, _, init, vp in lvars: env2[n] = self.ev(init, env, vp + "/2")
        ii, invs = cl.get("invariant", (0, []))
        di, (dec,) = cl["decreases"]
        if is_guess(dec): ensure_settled(self.mod); dec = e[di][1]
        ui, (until,) = cl["until"]
        wi, ws = cl.get("with", (0, []))
        ni, nexts = cl["next"]
        ri, (res,) = cl["result"]
        # Diagnostics keep *references* (values are immutable) and are rendered only on failure:
        # rendering every step is O(size) per iteration and flattens ropes, making appends O(n²).
        # A list updated in place appears as a _Prev in the previous state (ToDo P2-5).
        snap = lambda: {str(n): env2[n] for n, _, _, _ in lvars}
        render = lambda s: None if s is None else {k: dshow(v.old() if type(v) is _Prev else v)
                                                   for k, v in s.items()}
        plans = self.mod.__dict__.setdefault("inplace_plans", {})
        if id(e) not in plans: plans[id(e)] = (e, _inplace_plan(cl, self.mod))
        plan = plans[id(e)][1]
        nw = len(ws)
        names = [n for n, _, _, _ in lvars]
        prev, prev_snap, step, no_measure = None, None, 0, unchecked(dec)
        while True:
            if _FIRED[0]: raise _Slow()
            for k, inv in enumerate(invs, 1):
                if not self.ev(inv, env2, f"{path}/{ii}/{k}"):
                    raise AxError("E_INVARIANT", f"loop invariant violated: {src_of(inv)}", f"{path}/{ii}/{k}",
                                  iteration=step, state=render(snap()), previous_state=render(prev_snap),
                                  fix="fix the initial values" if step == 0 else "fix (next ...) or the invariant")
            if self.ev(until, env2, f"{path}/{ui}/1"): return self.ev(res, env2, f"{path}/{ri}/1")
            m = None if no_measure else self.ev(dec, env2, f"{path}/{di}/1")
            if no_measure: pass
            elif m < 0 or (prev is not None and m >= prev):
                why = f"is negative ({m})" if m < 0 else f"did not decrease ({prev} -> {m})"
                raise AxError("E_DECREASES", f"loop measure {src_of(dec)} {why}: the loop may not terminate",
                              f"{path}/{di}/1", iteration=step, state=render(snap()),
                              previous_state=render(prev_snap),
                              fix="make (next ...) make progress, or fix the measure / until condition")
            prev, prev_snap = m, snap()
            env3 = dict(env2)
            if plan is None:
                for k, (wn, wx) in enumerate(ws, 1): env3[wn] = self.ev(wx, env3, f"{path}/{wi}/{k}/1")
                new = [self.ev(nx, env3, f"{path}/{ni}/{k}") for k, nx in enumerate(nexts, 1)]
            else:
                for k, (wn, wx) in enumerate(ws, 1):
                    flag, later = plan[k - 1]
                    p = f"{path}/{wi}/{k}/1"
                    env3[wn] = self.ev_upd(wx, env3, p, env2, env3, prev_snap, later) if flag \
                        else self.ev(wx, env3, p)
                new = []
                for k, nx in enumerate(nexts, 1):
                    flag, later = plan[nw + k - 1]
                    p = f"{path}/{ni}/{k}"
                    new.append(self.ev_upd(nx, env3, p, env2, env3, prev_snap, later) if flag
                               else self.ev(nx, env3, p))
            env2.update(zip(names, new))
            new = None  # no lingering reference to an old value (it would defeat in-place updates)
            step += 1

    def ev_upd(self, e, cur, path, env2, env3, snap, later):
        """Evaluate a `with`/`next` expression of a loop iteration like `ev`, except that an update
        in tail position may modify its list in place (ToDo P2-5; see `_inplace_plan`). Iterative,
        so no frame of this method holds the list while its references are counted."""
        while isinstance(e, list) and e:
            h = e[0]
            if h == "if":
                c = self.ev(e[1], cur, path + "/1")
                e, path = (e[2], path + "/2") if c else (e[3], path + "/3")
            elif h == "let":
                if e[3] == e[1]:  # (let x VAL x) is VAL
                    e, path = e[2], path + "/2"
                else:
                    cur = {**cur, e[1]: self.ev(e[2], cur, path + "/2")}
                    e, path = e[3], path + "/3"
            elif h == "do":
                for i in range(1, len(e) - 1): self.ev(e[i], cur, f"{path}/{i}")
                e, path = e[-1], f"{path}/{len(e) - 1}"
            elif h == "match":
                v = self.ev(e[1], cur, path + "/1")
                for i in range(2, len(e)):
                    _, pat, body = e[i]
                    if pat[0] == v.ctor:
                        cur = dict(cur)
                        for b, fv in zip(pat[1:], v.fields):
                            if b != "_": cur[b] = fv
                        e, path = body, f"{path}/{i}/2"
                        break
                else:
                    return self.ev(e, cur, path)
            elif (h in _UPDATES and len(e) >= 3 and isinstance(e[1], Sym) and e[1] in cur
                  and type(cur[e[1]]) is list and callee_params(self.mod, h) is None
                  and not (h in cur and isinstance(cur[h], (Closure, FnRef)))):
                return self.update(h, e, cur, path, env2, env3, snap, later)
            else:
                break
        return self.ev(e, cur, path)

    def update(self, h, e, cur, path, env2, env3, snap, later):
        lst = cur[e[1]]
        rest = [self.ev(e[i], cur, f"{path}/{i}") for i in range(2, len(e))]
        if h == "set" and not 0 <= rest[0] < len(lst):
            raise AxError("E_REQUIRES", "precondition of builtin 'set' violated: 0 <= index < len",
                          path, args=[dshow(x) for x in [lst, *rest]])
        dicts = (env2, env3) if cur is env3 else (env2, env3, cur)
        names = {n for d in dicts for n, v in d.items() if v is lst}
        holders = sum(1 for d in dicts for v in d.values() if v is lst) + \
            sum(1 for v in snap.values() if v is lst or (type(v) is _Prev and v.lst is lst))
        if names.isdisjoint(later) and sys.getrefcount(lst) == _RC_LOCAL + holders:
            undo = ("set", rest[0], lst[rest[0]]) if h == "set" else ("len", len(lst))
            if h == "push": lst.append(rest[0])
            elif h == "set": lst[rest[0]] = rest[1]
            else:
                for ys in rest: lst.extend(ys)
            for k, v in snap.items():  # the previous state must still show the old value
                if v is lst:
                    snap[k] = v = _Prev(lst)
                if type(v) is _Prev and v.lst is lst:
                    v.undo.append(undo)
            return lst
        if h == "push": return lst + [rest[0]]
        if h == "set":
            r = list(lst); r[rest[0]] = rest[1]
            return r
        return functools.reduce(lambda a, b: a + b, rest, lst)

    def call_c(self, ext, vals, site):
        """ToDo P2-6: call a C extern through ctypes, with its contracts checked at the boundary.
        Marshalling matches the compiled Rust wrapper: a byte list passes `x & 0xff`, scalars convert
        like Rust's `as` casts, and a result that does not fit an Int is E_OVERFLOW."""
        env = {p: v for (p, _), v in zip(ext.params, vals)}
        shown = lambda: {p: dshow(v) for p, v in env.items()}
        for i, r in enumerate(ext.requires):
            if not self.ev(r, env, f"extern:{ext.name}/requires[{i}]"):
                raise AxError("E_REQUIRES", f"precondition of '{ext.name}' violated: {src_of(r)}", site,
                              callee=f"extern:{ext.name}/requires[{i}]", args=shown(),
                              fix="the caller must establish this condition")
        c, args, keep = ext.c, [], []
        for v, k in zip(vals, c["kinds"]):
            if k == "bytes":
                b = _flat(v).encode("utf-8") if isinstance(v, (str, Rope)) else bytes(x & 0xFF for x in v)
                keep.append(b); args += [b, len(b)]
            elif k == "double": args.append(float(v))
            else: args.append(int(v))
        res = c["fn"](*args)
        if ext.ret == "U64": res = U64(res & _M64)
        elif ext.ret == "Int": res = _i64(int(res), "the C result does not fit in Int", site)
        env["result"] = res
        for i, r in enumerate(ext.ensures):
            if not self.ev(r, env, f"extern:{ext.name}/ensures[{i}]"):
                raise AxError("E_ENSURES", f"postcondition of '{ext.name}' violated: {src_of(r)}",
                              f"extern:{ext.name}/ensures[{i}]", args=shown(), result=dshow(res),
                              fix="the C function does not behave as declared, or the contract is wrong")
        return res

    def apply(self, fv, vals, site):
        """ToDo P1-4 part 2: call a function value (a lambda closure or a named function)."""
        if isinstance(fv, Closure):
            return self.ev(fv.body, {**fv.env, **dict(zip(fv.params, vals))}, fv.path + "/2")
        return self.call(fv.name, vals, site)

    def make(self, c, vals, site="<entry>"):
        """A value of a declared type. The invariants of its constructor are checked here and nowhere else (v0.109)."""
        for i, r in enumerate(INVS.get(c, ())):
            names = [f for f, _ in TYPES[CTORS[c]][c]]
            if not self.ev(r, dict(zip(names, vals)), f"type:{CTORS[c]}/invariant[{c}:{i}]"):
                raise AxError("E_TYPE_INVARIANT", f"'{c}' breaks the invariant of its type: {src_of(r)}", site, invariant=f"type:{CTORS[c]}/invariant[{c}:{i}]",
                              args={f: dshow(v) for f, v in zip(names, vals)}, fix="every value of the type must satisfy this, so compute all the fields that it mentions together, or check the inputs before")
        return Con(c, vals)

    def call(self, name, args, site="<entry>"):
        fn = self.mod.fns[name]
        # ToDo P2-5: a self call in tail position does not recurse: the body returns a _TailCall
        # and this loop rebinds the parameters, so tail recursion runs in constant stack. Each
        # tail-called frame keeps its parameters while the function has ensures: they are checked
        # on the way out, innermost first, exactly as the recursive evaluation did.
        frames, tail_n = [], 0
        while True:
            if _FIRED[0]: raise _Slow()  # the property tester's / difftest's per-case time is up
            env = {p: v for (p, _), v in zip(fn.params, args)}
            params = dict(env)
            for i, r in enumerate(fn.requires):
                if not self.ev(r, env, f"fn:{name}/requires[{i}]"):
                    raise AxError("E_REQUIRES", f"precondition of '{name}' violated: {src_of(r)}", site,
                                  callee=f"fn:{name}/requires[{i}]",
                                  args={p: dshow(v) for p, v in params.items()},
                                  fix="the caller must establish this condition")
            due = next((i for i, r in enumerate(fn.fails) if self.ev(r, env, f"fn:{name}/fails[{i}]")), None)
            self.depth += 1
            self.stack.append((name, params))
            if self.depth > self.MAX_DEPTH:
                raise self.depth_error()
            try: res = self.ev_tail(fn.body, env, f"fn:{name}/body", name)
            except _Slow as slow:  # the innermost call records how deep the case was (ToDo P2-5)
                if not hasattr(slow, "deep"):
                    slow.deep = self.depth_error(slow_secs=CASE_SECONDS).d if self.depth > DEEP else None
                raise
            except AxFail as f:
                for ps, at in [(params, due)] + frames[::-1]:
                    if fn.fails and at is None: raise self.not_due(fn, ps, f.value) from None
                raise
            finally: self.depth -= 1; self.stack.pop()
            if not isinstance(res, _TailCall):
                break
            if fn.ensures or fn.fails:
                frames.append((params, due))
            args, site = res.args, res.site
            tail_n += 1
            if tail_n > self.tail_iters:
                self.tail_iters, self.tail_top = tail_n, (name, tail_n)
        for params, due in [(params, due)] + frames[::-1]:
            if due is not None:
                raise AxError("E_FAILS", f"'{name}' returned, although it says that it fails if {src_of(fn.fails[due])}", f"fn:{name}/fails[{due}]", args={p: dshow(v) for p, v in params.items()},
                              result=dshow(res), fix="fail in this case, or correct the condition")
            env = {**params, "result": res}
            for i, r in enumerate(fn.ensures):
                if not self.ev(r, env, f"fn:{name}/ensures[{i}]"):
                    raise AxError("E_ENSURES", f"postcondition of '{name}' violated: {src_of(r)}",
                                  f"fn:{name}/ensures[{i}]", args={p: dshow(v) for p, v in params.items()},
                                  result=dshow(res), fix="the function body is wrong, or the contract is")
        return res

    def not_due(self, fn, params, value):
        """v0.111: a failure that no `fails if` of the function announces."""
        return AxError("E_FAILS", f"'{fn.name}' failed, although none of its `fails if` conditions holds: {', '.join(map(src_of, fn.fails))}", f"fn:{fn.name}/fails[0]",
                       args={p: dshow(v) for p, v in params.items()}, failure=dshow(value), fix="the conditions must name every case in which the function fails: add `fails if ...`, or correct the body")

    def depth_error(self, slow_secs=None):
        """E_DEPTH: blame the function that dominates the stack, not the one that happened to hit the
        limit, with its last 3 argument sets."""
        names = [n for n, _ in self.stack]
        culprit = max(set(names), key=names.count)
        recent = [{p: dshow(v) for p, v in a.items()} for n, a in self.stack if n == culprit][-3:]
        msg = (f"call depth exceeded {self.MAX_DEPTH} in '{culprit}': non-terminating or too deep"
               if slow_secs is None else
               f"call depth was {self.depth} in '{culprit}' when the case ran out of time ({slow_secs} s): "
               "non-terminating or too deep")
        return AxError("E_DEPTH", msg, f"fn:{culprit}", recent_calls=recent,
                       fix="if it terminates, rewrite the recursion as a (loop ...); otherwise check that "
                           "something strictly decreases on every recursive call")

    def ev_tail(self, e, env, path, fname):
        """Evaluate `e` in tail position of `fname`'s body: through if/let/do/match, and a call of
        `fname` itself becomes a _TailCall instead of a nested evaluation (ToDo P2-5)."""
        while isinstance(e, list) and e:
            h = e[0]
            if h == "if":
                c = self.ev(e[1], env, path + "/1")
                e, path = (e[2], path + "/2") if c else (e[3], path + "/3")
            elif h == "let":
                env = {**env, e[1]: self.ev(e[2], env, path + "/2")}
                e, path = e[3], path + "/3"
            elif h == "do":
                for i in range(1, len(e) - 1): self.ev(e[i], env, f"{path}/{i}")
                e, path = e[-1], f"{path}/{len(e) - 1}"
            elif h == "match":
                v = self.ev(e[1], env, path + "/1")
                for i in range(2, len(e)):
                    _, pat, body = e[i]
                    if pat[0] == v.ctor:
                        env = dict(env)
                        for b, fv in zip(pat[1:], v.fields):
                            if b != "_": env[b] = fv
                        e, path = body, f"{path}/{i}/2"
                        break
                else:
                    return self.ev(e, env, path)
            elif h == fname and h not in env:
                key = id(e)
                if key not in self.mod.__dict__.setdefault("argcache", {}):
                    self.mod.argcache[key] = (e, resolve_args(e, self.mod.fns[fname].params, path, h,
                                                              allow_positional=True))
                return _TailCall([self.ev(x, env, xp) for x, xp in self.mod.argcache[key][1]], path)
            else:
                break
        return self.ev(e, env, path)


# ---------------------------------------------------------------- content hashing

class Hasher:
    """Hash = sha256 of the canonical form: names of params/locals become
    positional indices, calls to other fns become their hashes, docs are excluded.
    Renaming anything therefore never changes a hash."""

    def __init__(self, mod):
        self.mod, self.memo, self.groups, self.labels = mod, {}, None, {}
        self.tparams, self.tvar = (), {}
        self.plain = False  # types without their invariants
        ensure_settled(mod)

    def ty(self, t):
        """A type in canonical form: type parameters positional, and every Adt reference by the
        type's *content* hash (ToDo R6), so a type moving between modules changes no function hash."""
        t = subst(self.tvar, t)

        def rename(x):
            if isinstance(x, tuple) and x[0] == "Adt" and x[1] in TYPES:
                return ("Adt", "@" + type_hashes(self.plain)[x[1]], tuple(rename(a) for a in x[2]))
            if isinstance(x, tuple):
                return tuple(rename(a) for a in x)
            return x
        return tstr(rename(t))

    def group(self, name):
        """The functions that call each other in a cycle with `name`, and how many steps apart they can be."""
        if self.groups is None:
            self.groups = {}
            calls = {f: [m for k, m in fn_refs(g) if k == "fn" and m in self.mod.fns] for f, g in self.mod.fns.items()}
            back = {f: [] for f in calls}
            for f, ms in calls.items():
                for m in ms: back[m].append(f)

            def reach(f, edges, within=None):
                far, todo = {f: 0}, [f]
                for x in todo:
                    for y in edges[x]:
                        if y not in far and (within is None or y in within): far[y] = far[x] + 1; todo.append(y)
                return far
            done, order = set(), []
            for f in calls:  # Kosaraju: finish times first, then the callers, without recursion
                todo = [(f, iter(calls[f]))] if f not in done else []
                done.add(f)
                while todo:
                    x, it = todo[-1]
                    y = next((y for y in it if y not in done), None)
                    if y is None: order.append(x); todo.pop()
                    else: done.add(y); todo.append((y, iter(calls[y])))
            left = set(calls)
            for f in reversed(order):
                if f not in left: continue
                g = set(reach(f, back, left)); left -= g
                steps = max(max(reach(x, calls, g).values()) for x in g) if len(g) > 1 else 0
                for x in g: self.groups[x] = g, steps
        return self.groups[name]

    def h(self, name):
        if name in self.memo: return self.memo[name]
        if name not in self.mod.fns: return self.one(name)
        group, steps = self.group(name)
        if len(group) == 1: self.memo[name] = self.one(name); return self.memo[name]
        # v0.101: functions that call each other are hashed together. Every round adds what is one call further away, so in the end each hash
        # depends on the whole group, and not on names or on the order of the definitions. Before, a change in one could leave the others' hashes as they were.
        outer = self.labels
        self.labels = {**outer, **{f: "" for f in group}}
        try:
            for _ in range(steps + 1): self.labels = {**self.labels, **{f: self.one(f) for f in sorted(group)}}
            for f in group: self.memo[f] = self.labels[f]
        finally: self.labels = outer
        return self.memo[name]

    def one(self, name):
        """The hash of one function, given those of the functions that it calls."""
        fn = self.mod.fns[name]
        outer = self.tparams, self.tvar
        self.tparams = getattr(fn, "type_params", []) or []
        # type parameters are positional, like params: renaming T to U keeps the hash
        self.tvar = {tp: ("Var", f"$t{i}") for i, tp in enumerate(self.tparams)}
        sc = {p: Slot(f"$p{i}", fn_type(t) or False) for i, (p, t) in enumerate(fn.params)}
        effs = sorted(fn.effects)
        ft = getattr(fn, "fail_type", None)
        if "fail" in fn.effects and ft and ft != "Str":
            effs = [e for e in effs if e != "fail"] + [f"fail:{re.sub(r'[\w.]*[.](?=\w)', '', tstr(ft))}"]  # without its module
        try:
            canon = ["fn", [self.ty(t) for _, t in fn.params], self.ty(fn.ret), effs,
                     [self.c(r, sc, name) for r in fn.requires],
                     [self.c(r, {**sc, "result": Slot("$r", fn_type(fn.ret))}, name) for r in fn.ensures],
                     self.c(fn.body, sc, name)]
            if fn.fails: canon.append(["fails", *(self.c(r, sc, name) for r in fn.fails)])  # v0.111
            # ToDo P1-4 part 3: only an Ord the body does not already imply restricts the interface
            # beyond the body's meaning, so only that is hashed: making an inferred constraint
            # explicit changes no hash; Eq and Show hold for every instantiation
            decl_ord = [tp for tp, cs in (getattr(fn, "tbounds", {}) or {}).items() if "Ord" in cs]
            if decl_ord:
                if getattr(fn, "compared_inferred", None) is None:
                    Checker(self.mod).check()  # the inferred constraints come from the checker
                    if getattr(fn, "compared_inferred", None) is None:
                        fn.compared_inferred = set()  # it did not check: hash the declared Ord
                extra = [self.tvar[tp][1] for tp in decl_ord if tp not in (fn.compared_inferred or set())]
                if extra:
                    canon.append(["ord", sorted(extra)])
        finally:
            self.tparams, self.tvar = outer  # hashing a callee must not leak its type parameters
        return "#" + hashlib.sha256(json.dumps(canon).encode()).hexdigest()[:12]

    def c(self, e, sc, me):
        if isinstance(e, bool): return ["b", e]
        if isinstance(e, U64): return ["u", int(e)]
        if isinstance(e, int): return ["i", e]
        if isinstance(e, float): return ["f", repr(e)]
        if isinstance(e, Str): return ["s", str(e)]
        if isinstance(e, Sym):
            if e not in sc and e in self.mod.fns and e not in CTORS:
                # ToDo P1-4 part 2: a function used as a value hashes by the callee's content, like a
                # call head, so renaming the callee changes no hash
                if e == me: return ["fnval", "@self"]
                return ["fnval", "@cycle:" + self.labels[str(e)] if str(e) in self.labels else "@" + self.h(str(e))]
            return str(sc.get(e, e))
        # v0.53 lowers surface `-x` to (neg x) and `/` to (fdiv a b); for Int these mean exactly the
        # former (- 0 x) and (quot a b), so hash them as such. The Float forms of those spellings
        # are type errors, so no two valid programs share a hash.
        if e[0] == "neg" and len(e) == 2: e = [Sym("-"), 0, e[1]]
        elif e[0] == "fdiv": e = [Sym("quot")] + e[1:]
        h = e[0]
        if h == "let":
            return ["let", self.c(e[2], sc, me), self.c(e[3], {**sc, e[1]: Slot(f"$l{len(sc)}", fn_value(e[2], sc, self.mod))}, me)]
        if h == "with-resource":
            sc2 = {**sc, e[1]: Slot(f"$l{len(sc)}", False)}
            return ["with-resource", self.c(e[2], sc, me), self.c(e[3], sc2, me), self.c(e[4], sc2, me)]
        if h == "nil": return ["nil", self.ty(parse_type(e[1], "", self.tparams))]
        if h == "??": return ["??", self.ty(parse_type(e[1], "", self.tparams)) if len(e) > 1 and e[1] != "_" else "_"]
        if h == "lambda":
            sc2 = dict(sc)
            ps = lam_params(e)
            for n, t in ps: sc2[n] = Slot(f"$l{len(sc2)}", fn_type(t))
            if all(t is None for _, t in ps):  # the v0.77 form: untyped lambdas keep their hashes
                return ["lambda", len(e[1]), self.c(e[2], sc2, me)]
            return ["lambda", [self.ty(parse_type(t, "", self.tparams)) if t is not None else "?" for _, t in ps],
                    self.c(e[2], sc2, me)]
        if h == "field": return ["field", self.c(e[1], sc, me), str(e[2])]
        if h in ("forall", "exists"):
            sc2 = {**sc, e[1][0]: Slot(f"$l{len(sc)}", False)}
            return [str(h), self.c(e[1][1], sc, me), self.c(e[1][2], sc, me), self.c(e[2], sc2, me)]
        if h == "loop":
            lvars, cl = loop_parts(e, "")
            sc2 = dict(sc)
            inits = [["_" if t == "_" else self.ty(parse_type(t, "", self.tparams)), self.c(init, sc, me)] for _, t, init, _ in lvars]
            for n, t, init, _ in lvars: sc2[n] = Slot(f"$l{len(sc2)}", fn_value(init, sc, self.mod) if t == "_" else fn_type(t))
            g = lambda k, scope: [self.c(x, scope, me) for x in cl.get(k, (0, []))[1]]
            sc3, withs = dict(sc2), []
            for wn, wx in cl.get("with", (0, []))[1]:
                withs.append(self.c(wx, sc3, me)); sc3[wn] = Slot(f"$l{len(sc3)}", fn_value(wx, sc3, self.mod))
            return ["loop", inits, g("invariant", sc2), g("decreases", sc2), g("until", sc2),
                    withs, g("next", sc3), g("result", sc2)]
        if h == "match":
            cases = []
            for c in e[2:]:
                ctor, binders, body = c[1][0], c[1][1:], c[2]
                sc2 = dict(sc)
                known = binder_slots(ctor, binders)
                for b in binders: sc2[b] = Slot(f"$l{len(sc2)}", known[b].fn)
                # ToDo R6: pattern constructors hash by their type's content + their index, so a
                # type moving between modules changes no function hash
                if ctor in CTORS:
                    tn = CTORS[ctor]
                    ctor = f"{type_hashes()[tn]}.{sorted(TYPES[tn]).index(str(ctor))}"
                cases.append([str(ctor), self.c(body, sc2, me)])
            return ["match", self.c(e[1], sc, me), sorted(cases)]
        head = str(h)
        cp_ = callee_params(self.mod, h)
        if h in sc and sc[h].fn is not False:
            # v0.103: a call through a local variable. It had the hash of a call to the function of that name, so two programs with
            # different results could have the same hash, and the name of a parameter was part of it.
            by_name = cp_ is not None or h in RESERVED or h in LIB
            if sc[h].fn or not by_name: return ["callval", str(sc[h])] + [self.c(x, sc, me) for x in e[1:]]
            return ["callval?", str(sc[h]), self.c(e, {n: s for n, s in sc.items() if n != h}, me), [self.c(x, sc, me) for x in e[1:]]]  # one or the other
        if cp_ is not None:
            try: args = [x for x, _ in resolve_args(e, cp_[0], "", h, allow_positional=True)]  # named -> decl. order
            except AxError: args = e[1:]
            if h in CTORS:
                # ToDo R6: constructors hash by their type's *content* plus their index — never by
                # the module the type lives in, so moving a type changes no function hash
                tn = CTORS[h]
                cidx = sorted(TYPES[tn]).index(str(h))
                head = f"ctor:{type_hashes()[tn]}.{cidx}"
            elif h in getattr(self.mod, "externs", {}):
                ex = self.mod.externs[h]
                head = (f"ffi:{ex.rust_path}" if ex.c is None else  # ToDo P2-6: a C symbol and its ABI
                        f"ffi:c:{ex.c['lib']}:{ex.c['sym']}:{','.join(ex.c['kinds'])}:{ex.c['ret']}")
            elif h == me: head = "@self"
            else: head = "@cycle:" + self.labels[str(h)] if str(h) in self.labels else "@" + self.h(h)
            return [head] + [self.c(x, sc, me) for x in args]
        return [head] + [self.c(x, sc, me) for x in e[1:]]


# ---------------------------------------------------------------- property testing

SHAPES = {}  # type -> what `shape` found out, for as long as the declarations stay the same


def shape(t):
    """How values of the type `t` end (v0.100): (reaches a type that contains itself, reaches one of which every constructor
    contains it again, {constructor: number of levels of its smallest value}). List and Option can always be empty.
    A constructor without any finite value has math.inf levels."""
    if t in SHAPES and SHAPES[t][0] is TYPES.get(t[1]): return SHAPES[t][1]

    def adts(x):  # the declared types directly inside a type
        if not isinstance(x, tuple): return []
        if x[0] == "Adt": return [x]
        return [a for y in x[1:] for a in adts(y)]
    fields, todo = {}, [t]
    while todo and len(fields) < 500:  # a type may contain itself with ever larger type arguments
        x = todo.pop()
        if x in fields: continue
        sub = dict(zip(TARITY.get(x[1], []), x[2]))
        fields[x] = {c: [subst(sub, ft) for _, ft in fs] for c, fs in TYPES[x[1]].items()}
        todo += [a for fs in fields[x].values() for f in fs for a in adts(f)]
    inside = {x: {a for fs in cs.values() for f in fs for a in adts(f)} for x, cs in fields.items()}

    def reachable(x):
        seen, todo = set(), list(inside.get(x, ()))
        while todo:
            y = todo.pop()
            if y not in seen: seen.add(y); todo += inside.get(y, ())
        return seen
    cyclic = [x for x in fields if x in reachable(x)]
    if len(fields) >= 500: cyclic = cyclic or [t]
    endless = [x for x in cyclic if all(any(x[1] == a[1] for f in fs for a in adts(f)) for fs in fields[x].values())]
    levels = {x: math.inf for x in fields}

    def height(f): return levels.get(f, 0) if isinstance(f, tuple) and f[0] == "Adt" else 0
    changed = True
    while changed:
        changed = False
        for x, cs in fields.items():
            n = min((1 + max(map(height, fs), default=0) for fs in cs.values()), default=math.inf)
            if n < levels[x]: levels[x] = n; changed = True
    res = bool(cyclic), bool(endless), {c: 1 + max(map(height, fs), default=0) for c, fs in fields[t].items()}
    SHAPES[t] = TYPES[t[1]], res
    return res


def no_value(t):
    """Whether the type has no finite value at all, such as `type T { t: T }`."""
    return isinstance(t, tuple) and t[0] == "Adt" and min(shape(t)[2].values(), default=math.inf) == math.inf


LENGTHS, FEWER, FEW = [0, 1, 2, 3, 5, 8], [0, 1, 2, 3], [0, 0, 0, 1, 1, 2]


def lengths(t, depth):
    """The lengths to choose from for a random List of `t`: shorter ones, and in the end only 0, where values of `t` would grow without end."""
    while isinstance(t, tuple) and t[0] in ("List", "Option"): t = t[1]
    if not isinstance(t, tuple) or t[0] != "Adt": return LENGTHS
    cyclic, endless, levels = shape(t)
    if min(levels.values(), default=math.inf) == math.inf or depth > 6 and cyclic: return [0]
    return LENGTHS if not endless or depth < 1 else FEWER if depth < 3 else FEW


def gen(t, rnd, depth=0):
    if t == "File": return None  # io functions are skipped by property testing
    if t == "Int":
        return rnd.choice([0, 1, -1, 2, -2, I64_MAX, I64_MIN, I64_MAX - 1, I64_MIN + 1,
                           rnd.randint(-10, 10), rnd.randint(-1000, 1000)])
    if t == "U64": return U64(rnd.choice([0, 1, 2, _M64, 2**63, rnd.randint(0, 1000), rnd.getrandbits(64)]))
    if t == "Float":
        return rnd.choice([0.0, 1.0, -1.0, 0.5, -0.5, -0.0, float("nan"), float("inf"),
                           float("-inf"), 5e-324, 2.2250738585072014e-308, 1e308, -1e308,
                           rnd.uniform(-10, 10), rnd.uniform(-1000, 1000)])
    if t == "Bool": return rnd.random() < 0.5
    if t == "Str":
        return rnd.choice(["", "a", "ab", "Hello", "héllo", "日本語", 'a"b\\c', "x\ty", "\r", "\x1d",
                           "\u2028", "-12", "007",
                           "".join(rnd.choice("xyz -1") for _ in range(rnd.randint(1, 6)))])
    if t == "Unit": return None
    if t[0] == "Option": return SOME(gen(t[1], rnd, depth + 1)) if rnd.random() < 0.7 and lengths(t[1], depth) != [0] else NONE()
    if t[0] == "Adt":
        if no_value(t): raise AxError("E_TYPE", f"no value of type {tstr(t)} can be built: each one needs another one first", f"type:{t[1]}")
        ctors = TYPES[t[1]]
        tps = TARITY.get(t[1], [])
        sub = dict(zip(tps, t[2]))  # v0.66: substitute the type arguments into the field types
        names = list(ctors)
        if depth > 3:  # bound recursive types: prefer constructors that don't mention the type itself
            flat = [c for c in names if not any(t[1] in tstr(ft) for _, ft in ctors[c])]
            names = flat or names
            if depth > 6 and shape(t)[0]:  # types that contain each other: the shortest way to an end
                levels = shape(t)[2]; least = min(levels.values()); names = [c for c in ctors if levels[c] == least]
        c = rnd.choice(names)
        vals = [gen(subst(sub, ft), rnd, depth + 1) for _, ft in ctors[c]]
        return Con(c, settle(c, vals, [subst(sub, ft) for _, ft in ctors[c]], rnd, depth) if c in INVS else vals)
    if t[0] == "Fn":
        raise AxError("E_FORM", "no random generator for function values", "")
    return [gen(t[1], rnd, depth + 1) for _ in range(rnd.choice(lengths(t[1], depth)))]


class NoValue(AxError):
    """The generator found no value that satisfies the invariant of its type (v0.109)."""


def ands(x): return [z for y in x[1:] for z in ands(y)] if isinstance(x, list) and x[:1] == ["and"] else [x]


SETTLE_STEPS, SETTLE_SECONDS = 400, 0.5


def settle(c, vals, types=None, rnd=None, depth=0):
    """Change random fields until they satisfy the invariants of the constructor `c` (v0.109). Random values alone would almost never do: in
    `total == sum_of(items)` one field follows from the others, so it is computed. For anything else, a field that a broken part of the invariant mentions
    gets another value. Without `rnd`, only computed fields may change, and the answer is None if that is not enough."""
    names, rules = [f for f, _ in TYPES[CTORS[c]][c]], [y for x in INVS[c] for y in ands(x)]
    env, it, end = dict(zip(names, vals)), Interp(INV_MOD["mod"]), time.process_time() + SETTLE_SECONDS

    def mentions(x): return {str(x)} & set(names) if isinstance(x, Sym) else set().union(*map(mentions, x)) if isinstance(x, list) else set()

    def value(x):
        try: return True, it.ev(x, env, "")
        except (AxError, AxFail, RecursionError): return False, None

    def broken():
        for x in rules:
            ok, v = value(x)
            if ok and v: continue
            if isinstance(x, list) and len(x) == 3 and x[0] == "=":
                for a, b in ((x[1], x[2]), (x[2], x[1])):
                    if isinstance(a, Sym) and str(a) in names and str(a) not in mentions(b) and str(a) not in done:
                        ok, v = value(b)
                        if ok: env[str(a)] = v; done.add(str(a)); return x
            return x
        return None
    done = set()
    for step in range(SETTLE_STEPS if rnd else len(names) + 1):
        n, x = len(done), broken()
        if x is None: return [env[f] for f in names]
        if len(done) > n: continue  # a field was computed: look again
        if not rnd: return None
        done = set()  # another value changes what follows from it
        if time.process_time() > end: break
        f = rnd.choice(sorted(mentions(x)) or names); t, v = types[names.index(f)], env[f]
        k = rnd.random()
        if t == "Int" and k < .5: env[f] = rnd.randint(0, 20) if k < .35 or v == I64_MIN else abs(v)
        elif isinstance(t, tuple) and t[0] == "List" and v and k < .6:
            if k < .25 and t[1] in ("Int", "Str"): env[f] = sorted(v)
            elif k < .35 and t[1] in ("Int", "Str"): env[f] = sorted(set(v))
            else: i = rnd.randrange(len(v)); env[f] = v[:i] + v[i + 1:]
        else: env[f] = gen(t, rnd, depth + 1)
    raise NoValue("E_TYPE", f"found no random value of type {CTORS[c]} that satisfies its invariant: {src_of(x)}", f"type:{CTORS[c]}",
                  fix="test through a function that builds valid values")


def valid(mod, v):
    """Does a value satisfy the invariants of the types in it? (For values that no program made.)"""
    if isinstance(v, list): return all(valid(mod, x) for x in v)
    if not isinstance(v, Con): return True
    if not all(valid(mod, x) for x in v.fields): return False
    if v.ctor not in INVS: return True
    try: Interp(mod).make(v.ctor, v.fields); return True
    except (AxError, AxFail, RecursionError): return False


WEAK_COVERAGE = 0.9


CASE_SECONDS, FN_SECONDS = 2.0, 30.0


class _Slow(Exception): pass


_FIRED = [False]


def _alarm(signum, frame):
    """The per-case timer only sets a flag; the interpreter polls it (Interp.call, Interp.loop) and
    raises _Slow there, inside the case. Python runs a signal handler late, after a long C operation
    such as freeing a 100,000-frame traceback, so raising here could land in whatever handler or
    `finally` runs next (R.2 F26)."""
    _FIRED[0] = True


def arm(secs):
    _FIRED[0] = False
    signal.setitimer(signal.ITIMER_REAL, secs)


def disarm():
    signal.setitimer(signal.ITIMER_REAL, 0)
    _FIRED[0] = False


def gen_param(name, t, fn, rnd):
    lo_hi = getattr(fn, "domain", {}).get(name)
    if lo_hi and t == "Int": return rnd.choice([lo_hi[0], lo_hi[1], rnd.randint(*lo_hi)])
    if lo_hi and t == ("List", "Int"):
        return [rnd.randint(*lo_hi) for _ in range(rnd.choice([0, 1, 2, 3, 5, 8]))]
    return gen(t, rnd)


def _shrink_int(v):
    if v == 0: return
    yield 0
    if v > 0:
        if v // 2: yield v // 2
        if v - 1: yield v - 1
    else:
        if -(abs(v) // 2): yield -(abs(v) // 2)
        if v + 1: yield v + 1


def _shrink_str(v):
    if not v: return
    yield ""
    if len(v) > 1:
        yield v[1:]
        yield v[:-1]
    if len(v) > 2: yield v[:len(v) // 2]


def _shrink_list(v):
    if not v: return
    yield []
    for i in range(len(v)):
        yield v[:i] + v[i + 1:]
    if len(v) > 1: yield v[:len(v) // 2]


def shrink_value(t, v):
    """Structurally smaller candidates for a counterexample value of type t."""
    if t == "Int": yield from _shrink_int(v)
    elif t == "U64":
        if v: yield from (U64(0), U64(v // 2), U64(v - 1))
    elif t == "Bool": yield not v
    elif t == "Str": yield from _shrink_str(v)
    elif t == "Unit": return
    elif t[0] == "List":
        for s in _shrink_list(v): yield s
        if v:
            for e in shrink_value(t[1], v[0]): yield [e] + v[1:]
    elif t[0] == "Option":
        if getattr(v, "ctor", None) == "Some":
            yield NONE()
            for e in shrink_value(t[1], v.fields[0]): yield SOME(e)
    elif t[0] == "Adt":
        for i, (_, ft) in enumerate(TYPES[t[1]][v.ctor]):
            for e in shrink_value(ft, v.fields[i]):
                nf = list(v.fields); nf[i] = e
                if v.ctor in INVS:
                    nf = settle(v.ctor, nf)
                    if nf is None or tuple(nf) == v.fields: continue
                yield Con(v.ctor, nf)


MAX_SHRINK = 500
SHRINK_SECONDS = 10.0  # ToDo P2-5: an E_DEPTH candidate can take ~2 s now that the limit is 100,000


def _shrink(mod, fn, args, code):
    """Minimize a counterexample: keep it valid (satisfies requires) and still raising the
    same error code, while making each value structurally smaller. Returns (args, error_dict)
    so the reported error matches the minimal input."""
    import axon_world
    names = [p for p, _ in fn.params]
    types = [t for _, t in fn.params]

    def run(cand):
        it = Interp(mod, world=axon_world.for_input(cand))
        env = dict(zip(names, cand))
        arm(CASE_SECONDS)  # the precondition can run a loop without a termination measure (v0.94)
        try:
            if not all(it.ev(r, env, "") for r in fn.requires): return None
        except (AxError, AxFail): return None
        # re-arm the one-shot timer per candidate: a slow candidate must not hang the shrinker; it
        # ends the shrinking (ToDo P2-5: the counterexample found so far is kept)
        arm(CASE_SECONDS)
        try:
            it.call(fn.name, cand); return None
        except AxFail: return None
        except AxError as e:
            return with_world(e, it).d if e.d.get("code") == code else None
        finally:
            disarm()

    try:
        best = run(args)
    except _Slow:
        return args, None
    if best is None: return args, None
    cur, steps = list(args), 0
    improved, deadline = True, time.time() + SHRINK_SECONDS
    try:
        while improved and steps < MAX_SHRINK and time.time() < deadline:
            improved = False
            for i, t in enumerate(types):
                for c in shrink_value(t, cur[i]):
                    if time.time() >= deadline: break
                    steps += 1
                    cand = cur[:i] + [c] + cur[i + 1:]
                    d = run(cand)
                    if d is not None:
                        cur, best, improved = cand, d, True
                        break
                if improved: break
    except _Slow:
        pass
    return cur, best


TEST_SECONDS = 10.0


def run_test_expr(mod, e, name):
    """Loops have a checked measure and recursion a depth limit, so a test ends; only a loop without a
    measure (v0.94) can run forever, so tests of a module that has one get a time limit."""
    from axon_model import is_model, run_model
    if is_model(e): return run_model(mod, name, e)["status"] == "passed"  # with its own time limit
    if not any("loop" in g for g in [*gaps(mod).values(), own_gaps(e, set())]): return _run_test_expr(mod, e, name)
    old = signal.signal(signal.SIGALRM, _alarm)
    arm(TEST_SECONDS)
    try: return _run_test_expr(mod, e, name)
    except _Slow:
        raise AxError("E_TIMEOUT", f"the test was still running after {TEST_SECONDS:g} s, and it can run a loop whose "
                      "termination is not checked", f"test:{name}",
                      fix="add `decreases EXPR` to the loop: the error then shows the iteration that makes no progress") from None
    finally: disarm(); signal.signal(signal.SIGALRM, old)


def run_unit_test(mod, name, e, code):
    """The report entry of one unit test."""
    from axon_model import is_model, run_model
    if is_model(e): return run_model(mod, name, e)
    try:
        ok = run_test_expr(mod, e, name)
        if code is not None:  # ToDo R8: an expected-failure test passes iff the exact error is raised
            return {"test": name, "status": "failed", "expected": code, "got": "a value (no error)"}
        return {"test": name, "status": "passed"} if ok else {
            "test": name, "status": "failed", **explain_failure(mod, e, name)}
    except (AxError, AxFail) as err:
        if isinstance(err, AxError) and err.d["code"] == "E_HOLE":
            return {"test": name, "status": "incomplete", "error": err.d}
        if code is None:
            return {"test": name, "status": "error", "error": err.d if isinstance(err, AxError) else vshow(err.value)}
        got = "fail" if isinstance(err, AxFail) else err.d["code"]
        entry = {"test": name, "status": "passed" if got == code else "failed", "expected": code, "got": got}
        if got != code and isinstance(err, AxError): entry["message"] = err.d["message"]
        return entry
    except Exception as ex:  # never leak a Python traceback
        return {"test": name, "status": "error",
                "error": {"code": "E_INTERNAL", "message": f"{type(ex).__name__}: {ex}"}}


def _run_test_expr(mod, e, name):
    import axon_world
    trace = getattr(mod, "traces", {}).get(name)
    it = Interp(mod, world=axon_world.Replay(trace) if trace else axon_world.Calm())
    try:
        r = it.ev(e, {}, f"test:{name}")
        it.world.end()
        return r
    except AxError as err: raise with_world(err, it)
    except RecursionError:  # Python's own limit (e.g. a value nested deeper than it can show)
        raise AxError("E_DEPTH", "recursion too deep for the interpreter (Python's recursion limit)",
                      f"test:{name}") from None


def prop_test(mod, fn, n=300, seed=0, quiet=False):
    t0 = time.time()
    res = _prop_test(mod, fn, n, seed)
    res["secs"] = round(time.time() - t0, 2)
    if not quiet:
        shown_name = fn.name if not getattr(mod, "surface", False) else re.sub(r"__\d+$", "", fn.name)
        print(f"[test] {shown_name}: {res['status']} ({res.get('cases', 0)} cases, {res['secs']} s)", file=sys.stderr)
    return res


def ffi_runnable(mod, fn):
    """ToDo P2-6: every extern `fn` can reach is bound to C, so the interpreter can run it."""
    seen, todo = set(), [fn]
    while todo:
        f = todo.pop()
        for k, m in fn_refs(f):
            if k != "fn" or m in seen: continue
            seen.add(m)
            if m in getattr(mod, "externs", {}):
                if getattr(mod.externs[m], "c", None) is None: return False
            elif m in mod.fns:
                todo.append(mod.fns[m])
    return True


def _prop_test(mod, fn, n, seed):
    if getattr(fn, "type_params", None):
        return {"fn": fn.name, "status": "skipped", "reason": "generic: tested through its concrete instantiations"}
    if "io" in fn.effects or ("ffi" in fn.effects and not ffi_runnable(mod, fn)):
        return {"fn": fn.name, "status": "skipped", "reason": "performs io/ffi"}
    if any(has_fn(t) for _, t in fn.params):  # ToDo P1-4 part 2: no generator for function values
        return {"fn": fn.name, "status": "skipped", "reason": "takes a function: tested through its callers"}
    empty = next((t for _, t in fn.params if no_value(t)), None)
    if empty: return {"fn": fn.name, "status": "skipped", "reason": f"no value of type {tstr(empty)} can be built: each one needs another one first"}
    rnd, tried, rejected, start = random.Random(seed), 0, 0, time.time()
    old = signal.signal(signal.SIGALRM, _alarm)
    try:
        return _prop_loop(mod, fn, n, rnd, start)
    finally:
        disarm(); signal.signal(signal.SIGALRM, old)


def with_world(err, it):
    """The error with what the outside world answered on the way to it."""
    if it.world is not None and it.world.log: err.d["world"] = it.world.shown()
    return err


def hole_input(env, err):
    return {"input": {p: dshow(v) for p, v in env.items()}, "error": err.d}


def _prop_loop(mod, fn, n, rnd, start):
    import axon_world
    tried = rejected = holes = 0
    unmade = None
    while tried < n and rejected < n * 20:
        if time.time() - start > FN_SECONDS:
            return {"fn": fn.name, "status": "passed", "cases": tried, "warning": {
                "code": "W_SLOW", "path": f"fn:{fn.name}", "message": f"time budget of {FN_SECONDS:.0f} s used up after "
                f"{tried} cases", "fix": "bound the inputs with (domain (param LO HI)) or speed up the function"}}
        try: args = [gen_param(pn, t, fn, rnd) for pn, t in fn.params]
        except NoValue as err:
            rejected += 20; unmade = err.d
            if rejected < n * 20: continue
            break
        it = Interp(mod, world=axon_world.for_input(args))
        env = {p: v for (p, _), v in zip(fn.params, args)}
        arm(CASE_SECONDS)
        try:
            if not all(it.ev(r, env, "") for r in fn.requires): rejected += 1; continue
        except (AxError, AxFail, _Slow): rejected += 1; continue
        tried += 1
        arm(CASE_SECONDS)
        try: it.call(fn.name, args)
        except AxFail: continue  # allowed: fn declares the fail effect (checker guarantees it)
        except AxError as err:
            if err.d.get("code") == "E_HOLE": holes += 1; hole = hole_input(env, err); continue
            shrunk, sd = _shrink(mod, fn, args, err.d.get("code"))
            return {"fn": fn.name, "status": "counterexample",
                    "input": {p: dshow(v) for p, v in zip([n for n, _ in fn.params], shrunk)},
                    "minimal": shrunk != args, "error": sd or with_world(err, it).d}
        except _Slow as slow:
            if getattr(slow, "deep", None):  # deeper than the old 3000-frame limit and still running
                return {"fn": fn.name, "status": "counterexample",
                        "input": {p: dshow(v) for p, v in env.items()}, "minimal": False, "error": slow.deep}
            msg = f"one case took more than {CASE_SECONDS} s (interpreter); property testing stopped"
            fix = "bound the inputs with (domain (param LO HI)), or check the algorithm's complexity"
            if it.tail_iters >= 10000:  # ToDo P2-5: tail calls no longer hit the depth limit
                culprit, k = it.tail_top
                msg += (f"; the self tail call of '{culprit}' ran {k} times without finishing — it may "
                        "not terminate")
                fix = ("check that an argument strictly decreases toward the base case on every tail "
                       "call (`axon.py prove` checks termination), or bound the inputs")
            return {"fn": fn.name, "status": "passed", "cases": tried - 1, "warning": {
                "code": "W_SLOW", "path": f"fn:{fn.name}", "input": {p: dshow(v) for p, v in env.items()},
                "message": msg, "fix": fix}}
        except RecursionError:
            return {"fn": fn.name, "status": "counterexample", "input": {p: dshow(v) for p, v in env.items()},
                    "error": {"code": "E_DEPTH", "message": "interpreter recursion limit reached"}}
        except Exception as ex:  # never leak a Python traceback
            return {"fn": fn.name, "status": "counterexample", "input": {p: dshow(v) for p, v in env.items()},
                    "error": {"code": "E_INTERNAL", "message": f"{type(ex).__name__}: {ex}"}}
        finally:
            disarm()
    res = {"fn": fn.name, "status": "passed", "cases": tried}
    if holes:  # v0.94: neither passed nor wrong; the cases that stayed clear of the hole did pass
        res = {"fn": fn.name, "status": "incomplete", "cases": tried - holes, "reached_hole": holes, **hole}
    ratio = rejected / max(1, tried + rejected)
    if ratio > WEAK_COVERAGE or tried < n:
        res["warning"] = {
            "code": "W_WEAK_COVERAGE", "path": f"fn:{fn.name}/requires",
            "message": f"{ratio:.0%} of generated inputs were rejected by requires; only {tried} cases ran, "
                       "so 'passed' means little" if not unmade else f"{unmade['message']}; only {tried} cases ran, so 'passed' means little",
            "fix": "test through a harness function that builds valid inputs (e.g. sorts a random list), "
                   "or weaken the precondition"}
    return res


# ---------------------------------------------------------------- call graph & context

class Slot(str):
    """The canonical name of a local variable, with what is known about its value: `fn` is True for a function, False for something else,
    None if only the checker could tell. `f(x)` calls the local `f` if that is a function, and otherwise the function or builtin `f`."""
    __slots__ = ("fn",)

    def __new__(cls, name, fn=None): s = str.__new__(cls, name); s.fn = fn; return s


NOT_FN = (set(ARITH) | set(PARTIAL) | set(PARTIAL_T) | set(CMP) | set(STR_BUILTINS) | {"and", "or", "not", "=", "concat", "show", "len", "range", "unit",
          "list", "nil", "fdiv", "neg", "to_float", "to_u64", "to_int", "push", "set", "slice", "cons", "cat", "&", "|", "^", "<<", ">>", "~", "shl", "shr",
          "forall", "exists", "Some", "None", "filter", "any", "all", "count", "position", "map"})  # their results are never functions


def fn_type(t):
    """Is a value of this type (parsed or as written) a function? None: not known here."""
    if t is None or t == "_" or isinstance(t, tuple) and t[0] == "Var": return None
    return isinstance(t, (list, tuple)) and len(t) > 0 and t[0] == "Fn"


def fn_value(e, sc, mod=None):
    """Is the value of this expression a function? None: not known here."""
    if isinstance(e, Sym): return sc[e].fn if e in sc else None
    if not isinstance(e, list) or not e: return False
    h = e[0]
    if h == "lambda": return True
    if not isinstance(h, Sym) or h in sc and sc[h].fn is not False: return None
    if h in CTORS or h in NOT_FN: return False
    if h in RESERVED or mod is None: return None
    p = callee_params(mod, h)
    return fn_type(p[1]) if p else None


def binder_slots(ctor, binders, name=lambda i: ""):
    """The slots of the variables of a match pattern."""
    fs = TYPES[CTORS[ctor]][ctor] if ctor in CTORS else []
    return {b: Slot(name(i), fn_type(fs[i][1]) if i < len(fs) else None) for i, b in enumerate(binders) if isinstance(b, Sym)}


def makes(e, tn):
    """Does the expression call a constructor of the type? (Patterns do not.)"""
    if not isinstance(e, list) or not e: return False
    if e[0] == "case" and len(e) == 3: return makes(e[2], tn)
    return isinstance(e[0], Sym) and CTORS.get(str(e[0])) == tn or any(makes(x, tn) for x in e)


def makes_checked(e):
    """Does the expression make a value of a type with an invariant? Then there is something to prove, also without a contract."""
    return any(makes(e, tn) for tn in {CTORS[c] for c in INVS})


def refs(e, out, sc=None, rules=True):
    """See `_refs`. Whoever makes a value of a type with an invariant runs the invariant, so its functions count too (v0.109)."""
    _refs(e, out, sc)
    todo = [t for k, t in out if k == "type"] if rules and INVS else []
    while todo:
        tn = todo.pop()
        for c in TYPES.get(tn, ()):
            for r in INVS.get(c, ()):
                more = _refs(r, set(), {f: Slot("", False) for f, _ in TYPES[tn][c]}) - out
                out |= more; todo += [t for k, t in more if k == "type"]
    return out


def _refs(e, out, sc=None):
    """Collect names of user functions and types referenced by an expression. The name of a field, and one that is bound around the expression
    (in `sc`: a parameter, a local variable), are not references to the function of that name (v0.103). Where only the checker could tell, they count."""
    sc = sc or {}
    if isinstance(e, Sym):
        if e in sc or is_kw(e): return out
        if e in TYPES: out.add(("type", str(e)))
        elif e not in RESERVED: out.add(("fn", str(e)))  # ToDo P1-4 part 2: maybe a function used as a value (callers filter)
        return out
    if not isinstance(e, list) or not e: return out
    h, part = e[0], lambda i: e[i] if i < len(e) and isinstance(e[i], list) else []
    if isinstance(h, Sym):
        if h in CTORS: out.add(("type", CTORS[h]))
        elif h not in RESERVED and not (h in sc and sc[h].fn): out.add(("fn", str(h)))
    if h == "field": return _refs(e[1], out, sc) if len(e) > 1 else out
    if h == "let" and len(e) == 4: _refs(e[2], out, sc); return _refs(e[3], out, {**sc, str(e[1]): Slot("", fn_value(e[2], sc))})
    if h == "with-resource" and len(e) == 5:
        _refs(e[2], out, sc)
        for x in e[3:]: _refs(x, out, {**sc, str(e[1]): Slot("", False)})
        return out
    if h == "lambda" and len(e) == 3:
        ps = [p if isinstance(p, list) else [p] for p in part(1)]
        for p in ps: _refs(p[1:], out, sc)  # its type
        return _refs(e[2], out, {**sc, **{str(p[0]): Slot("", fn_type(p[1]) if len(p) > 1 else None) for p in ps if p}})
    if h in ("forall", "exists") and len(e) == 3:
        for x in part(1)[1:]: _refs(x, out, sc)
        return _refs(e[2], out, {**sc, **{str(x): Slot("", False) for x in part(1)[:1]}})
    if h == "case" and len(e) == 3 and part(1): _refs(part(1)[:1], out, sc); return _refs(e[2], out, {**sc, **binder_slots(part(1)[0], part(1)[1:])})
    if h == "loop":
        cl = {str(c[0]): c[1:] for c in e[1:] if isinstance(c, list) and c}
        for v in cl.get("vars", []): _refs(v[1:] if isinstance(v, list) else v, out, sc)
        inner = {**sc, **{str(v[0]): Slot("", fn_value(v[2], sc) if v[1] == "_" else fn_type(v[1])) for v in cl.get("vars", []) if isinstance(v, list) and len(v) == 3}}
        after = inner
        for w in cl.get("with", []):
            if isinstance(w, list) and w:
                for x in w[1:]: _refs(x, out, after)
                after = {**after, str(w[0]): Slot("", fn_value(w[-1], after))}
        for k, xs in cl.items():
            for x in xs if k not in ("vars", "with") else (): _refs(x, out, after if k == "next" else inner)
        return out
    for x in e[1:]: _refs(x, out, sc)
    return out


def fn_refs(fn, part="all"):
    out = set()
    exprs = fn.contracts() + ([fn.body] if part == "all" else [])
    for x in exprs: refs(x, out, {str(p): Slot("", fn_type(t) or False) for p, t in fn.params})
    ts = [t for _, t in fn.params] + [fn.ret]
    if getattr(fn, "fail_type", None) is not None: ts.append(fn.fail_type)
    for t in ts:
        for tn in TYPES:
            if tn in tstr(t).replace("(", " ").replace(")", " ").split(): out.add(("type", tn))
    return out


def type_sexpr(tn):
    tps = TARITY.get(tn, [])
    head = f"(type {tn}"
    if tps:
        head += " (type-params" + "".join(f" {p}" for p in tps) + ")"
    return head + " " + " ".join(
        "(" + " ".join([c] + [f"({f} {tstr(t)})" for f, t in fs]) + ")" for c, fs in TYPES[tn].items()) + "".join(
        f"\n  (invariant {c} {show(x)})" for c, x in invariants_of(tn)) + ")"


def effects_sexpr(fn):
    """The (effects ...) clause as written; a typed fail shows as (fail T)."""
    if not fn.effects: return ""
    names = sorted(e for e in fn.effects if e != "fail")
    if "fail" in fn.effects:
        ft = getattr(fn, "fail_type", None)
        names.append(f"(fail {tstr(ft)})" if ft and ft != "Str" else "fail")
    return " (effects" + "".join(" " + x for x in names) + ")"


def header_sexpr(fn, hs):
    parts = [f"(fn {fn.name}", "  (params " + " ".join(f"({p} {tstr(t)})" for p, t in fn.params) + ")",
             f"  (returns {tstr(fn.ret)}){effects_sexpr(fn)}"]
    if fn.requires: parts.append("  (requires " + " ".join(show(r) for r in fn.requires) + ")")
    if fn.ensures: parts.append("  (ensures " + " ".join(show(r) for r in fn.ensures) + ")")
    if fn.fails: parts.append("  (fails " + " ".join(show(r) for r in fn.fails) + ")")
    if getattr(fn, "assumes", None): parts.append("  (assumes " + " ".join(ax_quote(a) for a in fn.assumes) + ")")
    if fn.doc: parts.append(f"  (doc {json.dumps(fn.doc)})")
    return "\n".join(parts) + f")  ; {hs.h(fn.name)}"


def lexemes(text): return len(tokenize(text))


def context(mod, name, src):
    """Everything needed to edit `name` without reading other bodies: its own definition, the
    headers of its direct callees (their contracts summarize them), headers of functions those
    contracts mention (transitively), the types involved, and the direct callers."""
    hs, fn = Hasher(mod), mod.fns[name]
    direct = {n for k, n in fn_refs(fn) if k == "fn" and n in mod.fns and n != name}
    headers, todo, types = [], sorted(direct), {n for k, n in fn_refs(fn) if k == "type"}
    seen = set(todo)
    while todo:
        n = todo.pop(0); headers.append(n)
        for k, m in fn_refs(mod.fns[n], part="header"):
            if k == "type": types.add(m)
            elif m in mod.fns and m not in seen and m != name: seen.add(m); todo.append(m)
    callers = sorted(f for f, g in mod.fns.items() if f != name and ("fn", name) in fn_refs(g))
    out = ["; --- callee headers (bodies omitted; contracts are the interface)"]
    for n in headers:
        g = mod.fns[n]
        if g.ensures: out.append(header_sexpr(g, hs))
        else:  # without a postcondition the body is the only specification, so include it
            h_ = header_sexpr(g, hs)
            out.append(h_[:-len(f"  ; {hs.h(n)}") - 1] + f"\n  (body {show(g.body)}))  ; {hs.h(n)} "
                       "(no ensures: body included as its specification)")
            for k, m in fn_refs(g):
                if k == "type": types.add(m)
                elif m in mod.fns and m not in seen and m != name: seen.add(m); headers.append(m)
    out = [f"; context for {name}"] + [type_sexpr(t) for t in sorted(types) if not tuple_size(t)] + out
    out += ["; --- target (full definition)", header_sexpr(fn, hs)[:-len(f"  ; {hs.h(name)}") - 1]
            + f"\n  (body {show(fn.body)}))  ; {hs.h(name)}"]
    out += [f"; --- called by: {', '.join(f'{c} {hs.h(c)}' for c in callers) or '(none)'}"]
    text = re.sub(r"\(Tuple__\d+(?= )", "(tuple", "\n".join(out))  # v0.107: as in results
    return text + f"\n; size: {lexemes(text)} lexemes vs {lexemes(src)} for the whole file\n"


# ---------------------------------------------------------------- impact analysis


def call_graph(mod):
    """Direct call edges: calls[f] = callees of f, callers[f] = functions that call f."""
    calls = {f: set() for f in mod.fns}
    callers = {f: set() for f in mod.fns}
    for f, g in mod.fns.items():
        for k, m in fn_refs(g):
            if k == "fn" and m in mod.fns and m != f:
                calls[f].add(m); callers[m].add(f)
    return calls, callers


def reach(adj, start):
    """Transitive closure of `start` over an adjacency dict {node: successors}."""
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n)
        for m in adj.get(n, ()):
            if m not in seen: todo.append(m)
    return seen


def impact(mod, name, src):
    """What changes when `name` changes: the transitive dependents (whose hashes follow it and
    whose contracts are at risk), the tests affected, and the callees that form its interface."""
    hs = Hasher(mod)
    calls, callers = call_graph(mod)
    deps = sorted(reach(callers, name) - {name})
    lines = [f"; impact of editing `{name}`  ({hs.h(name)})"]
    lines.append("; dependents whose hash changes with it (and the contracts at risk):")
    lines += [header_sexpr(mod.fns[d], hs) for d in deps] or [";   (none) -- nothing calls it"]
    affected = []
    for tn, te, _ in mod.tests:
        direct = {m for k, m in refs(te, set()) if k == "fn" and m in mod.fns}
        if name in direct or any(name in reach(calls, d) for d in direct):
            affected.append(tn)
    lines.append("; affected tests: " + (", ".join(affected) if affected else "(none)"))
    callees = sorted(reach(calls, name) - {name})
    lines.append("; transitive callees (its interface): " +
                 (", ".join(f"{c} {hs.h(c)}" for c in callees) if callees else "(none)"))
    text = "\n".join(lines)
    return text + f"\n; size: {lexemes(text)} lexemes vs {lexemes(src)} for the whole file\n"


def impact_overview(mod):
    """The whole call graph at a glance: per-function dependents, plus entry points and isolates."""
    hs = Hasher(mod)
    calls, callers = call_graph(mod)
    lines = [f"; module `{mod.name}` call graph ({len(mod.fns)} functions)"]
    for f in sorted(mod.fns):
        dep = len(reach(callers, f)) - 1
        cb = ", ".join(sorted(callers[f])) or "-"
        cc = ", ".join(sorted(calls[f])) or "-"
        lines.append(f"; {f} {hs.h(f)}  dependents={dep}  called_by={cb}  calls={cc}")
    roots = sorted(f for f in mod.fns if not callers[f])
    leaves = sorted(f for f in mod.fns if not calls[f] and not callers[f])
    lines.append("; entry points (nothing calls them): " + (", ".join(roots) if roots else "(none)"))
    lines.append("; isolated (call nothing and are called by nothing): " + (", ".join(leaves) if leaves else "(none)"))
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- incremental verify


def verify_baseline_path(src_path):
    return src_path + ".verify.json"


def load_baseline(path):
    """(function hashes, test hashes) that passed. Version 1 files also recorded functions that failed
    or were never tested, so they are not trusted."""
    try:
        with open(path) as fh: d = json.load(fh)
        if isinstance(d, dict) and d.get("version") == 2: return d.get("hashes", {}), d.get("tests", {})
    except (OSError, ValueError):
        pass
    return {}, {}


def save_baseline(path, mod, hashes, tests):
    with open(path, "w") as fh:
        json.dump({"version": 2, "module": mod.name, "hashes": hashes, "tests": tests}, fh, indent=2)


def verdict(ok, errors, unit_tests, props):
    """OK, FAIL, or INCOMPLETE when only holes stand in the way."""
    bad = (errors or any(t["status"] not in ("passed", "skipped", "incomplete") for t in unit_tests)
           or any(p["status"] == "counterexample" for p in props))
    return "OK" if ok else "FAIL" if bad else "INCOMPLETE"


def reaches_broken(mod, broken, start):
    """The first of the functions `start`, or of those they call, directly or not, that has errors (or None)."""
    seen, todo = set(), list(start)
    while todo:
        f = todo.pop()
        if f in broken: return f
        if f in seen: continue
        seen.add(f); todo += [n for k, n in fn_refs(mod.fns[f]) if k == "fn" and n in mod.fns]
    return None


def verify(mod, src_path, names=None):
    """Hash-keyed incremental verification. Content hashing embeds callee hashes, so the set
    of functions whose hash changed since the last verify is exactly the edited functions plus
    their transitive callers. Only that slice is re-tested; everything else is known-good.
    The baseline only ever records what passed (v0.93): a failure is reported again until it is fixed.
    `names` (optional) focuses the report on those functions and their dependents."""
    ck = Checker(mod); good = ck.check()
    hs = Hasher(mod)
    cur = {n: hs.h(n) for n in mod.fns}
    base, base_tests = load_baseline(verify_baseline_path(src_path))
    def recording(n):  # v0.96: a test also changes with the recording it replays
        try:
            with open(mod.traces[n], "rb") as fh: return [hashlib.sha256(fh.read()).hexdigest()]
        except KeyError: return []
        except OSError: return ["missing"]
    cur_tests = {n: hashlib.sha256(json.dumps([hs.c(e, {}, ""), code, *recording(n)]).encode()).hexdigest()[:12]
                 for n, e, code in mod.tests}
    changed = [n for n in sorted(mod.fns) if base.get(n) != cur[n]]
    removed = [n for n in base if n not in cur]
    if names:
        calls, callers = call_graph(mod)
        keep = set()
        for n in names:
            keep |= reach(callers, n)  # the function and everything that calls it
        changed = [n for n in changed if n in keep]
        removed = [n for n in removed if n in keep]
    changed_set, reached_by = set(changed), {}
    calls, callers = call_graph(mod)
    called = {m for f, g in mod.fns.items() for k, m in fn_refs(g) if k == "fn" and m != f}
    broken, stuck = set(mod.fns) - good, set()
    warnings = list(ck.warnings)
    # Property tests: only the changed functions (same skip rule as `test`).
    props = []
    for n in changed:
        f = mod.fns[n]
        if n not in good:
            continue
        if n in called and not f.contracts():
            props.append({"fn": n, "status": "skipped",
                          "reason": "helper without contracts: tested through its callers"})
            continue
        culprit = reaches_broken(mod, broken, [n])
        if culprit:  # running it would only show the same error again, as a crash (v0.99)
            stuck.add(n)
            props.append({"fn": n, "status": "skipped", "reason": f"calls '{culprit}', which has errors"})
            continue
        p = prop_test(mod, f)
        if "warning" in p:
            warnings.append(p.pop("warning"))
        props.append(p)
    # Unit tests that (transitively) reach a changed function.
    ut = []
    for name, e, code in mod.tests:
        callees = set()
        for d in (m for k, m in refs(e, set()) if k == "fn" and m in mod.fns):
            callees |= reach(calls, d)
        reached_by[name] = callees
        if not (callees & changed_set) and (names or base_tests.get(name) == cur_tests[name]):
            continue  # (a new or edited test runs even when no function changed)
        culprit = reaches_broken(mod, broken, callees)
        if culprit:
            ut.append({"test": name, "status": "skipped",
                       "reason": f"calls '{culprit}', which has errors"})
            continue
        ut.append(run_unit_test(mod, name, e, code))
    holes = [w for w in warnings if w["code"] == "W_HOLE"]
    ok = (not ck.errors and not holes and all(t["status"] == "passed" for t in ut)
          and all(p["status"] != "counterexample" for p in props))
    # What must be verified again next time: whatever failed, and whatever this run did not look at.
    bad_tests = {t["test"] for t in ut if t["status"] != "passed"}
    suspect = {p["fn"] for p in props if p["status"] in ("counterexample", "incomplete")} | broken | stuck
    suspect |= {n for n, g in gaps(mod).items() if "hole" in g}
    suspect |= {f for t in bad_tests for f in reached_by.get(t, ())}
    ran = {t["test"] for t in ut}
    save_baseline(verify_baseline_path(src_path), mod,
                  {n: h for n, h in cur.items() if n not in suspect and (n in changed_set or base.get(n) == h)},
                  {n: h for n, h in cur_tests.items()
                   if n not in bad_tests and (n in ran or base_tests.get(n) == h)})
    changed_info = [{"fn": n, "old": base.get(n), "new": cur[n]} for n in changed]
    changed_info += [{"fn": n, "old": base.get(n), "new": None, "removed": True} for n in removed]
    cex = [p["fn"] for p in props if p["status"] == "counterexample"]
    tested = [p for p in props if p["status"] != "skipped"]
    skipped = sum(p["status"] == "skipped" for p in props)
    if not changed and not removed and not ut:
        summary = ("OK: no changes since last verify" if ok else f"FAIL: {len(ck.errors)} errors" if ck.errors
                   else f"INCOMPLETE: {len(holes)} hole(s)")
    else:
        summary = (f"{verdict(ok, ck.errors, ut, props)}: {len(changed)} changed; "
                   f"{sum(p['status'] == 'passed' for p in tested)}/{len(tested)} functions passed"
                   + (f", {skipped} skipped" if skipped else "")
                   + f", {sum(t['status'] == 'passed' for t in ut)}/{len(ut)} tests"
                   + (f", counterexamples in {', '.join(cex)}" if cex else "")
                   + (f", {len(holes)} hole(s)" if holes else ""))
    out = {"summary": summary, "ok": ok, "changed": changed_info, "errors": ck.errors,
           "warnings": warnings,
           "counterexamples": [p for p in props if p["status"] == "counterexample"],
           "failed_tests": [{**t, "path": f"test:{t['test']}"} for t in ut if t["status"] not in ("passed", "skipped")]}
    out = {k: v for k, v in out.items() if v or k in ("ok", "changed")}
    return with_assumptions(out, mod)


# ---------------------------------------------------------------- symbolic proof (linear arithmetic)
# A sound decision procedure for the linear-integer-arithmetic fragment: prove `requires => ensures`
# for *unbounded* Int parameters by checking symbolically that no counterexample exists. Anything
# outside the fragment (non-linear *, rem, quot, Str, List) yields "unknown", never a false "proved".
# This is the deterministic precursor to a full SMT backend.

def _aff(e, varset, lenvars=None, obl=None):
    """Linear Int expression -> (const, {var: coeff}), or None if not linear in `varset`.
    `lenvars` maps List<Int> parameter names to their symbolic-length variable. If `obl` is a list,
    the runtime preconditions of partial operations (slice bounds) are appended to it as boolean
    expressions; a caller claiming "proved" must discharge them."""
    lenvars = lenvars or {}
    if isinstance(e, (bool, U64)):  # U64 arithmetic wraps: outside linear integer arithmetic
        return None
    if isinstance(e, int):
        return (e, {})
    if isinstance(e, Sym):
        return (0, {e: 1}) if e in varset else None
    if not isinstance(e, list) or not e:
        return None
    h = e[0]
    if h == "len" and len(e) == 2:
        return _aff_len(e[1], varset, lenvars, obl)
    if h == "+":
        c, cs = 0, {}
        for x in e[1:]:
            a = _aff(x, varset, lenvars, obl)
            if a is None: return None
            c += a[0]
            for v, k in a[1].items(): cs[v] = cs.get(v, 0) + k
        return (c, {v: k for v, k in cs.items() if k})
    if h == "-":
        if len(e) == 2:
            a = _aff(e[1], varset, lenvars, obl)
            return None if a is None else (-a[0], {v: -k for v, k in a[1].items()})
        if len(e) == 3:
            a, b = _aff(e[1], varset, lenvars, obl), _aff(e[2], varset, lenvars, obl)
            if a is None or b is None: return None
            cs = dict(a[1])
            for v, k in b[1].items(): cs[v] = cs.get(v, 0) - k
            return (a[0] - b[0], {v: k for v, k in cs.items() if k})
    if h == "neg" and len(e) == 2:
        a = _aff(e[1], varset, lenvars, obl)
        return None if a is None else (-a[0], {v: -k for v, k in a[1].items()})
    if h == "*" and len(e) == 3:
        a, b = _aff(e[1], varset, lenvars, obl), _aff(e[2], varset, lenvars, obl)
        if a is None or b is None: return None
        if not a[1]:
            return (a[0] * b[0], {v: a[0] * k for v, k in b[1].items()})
        if not b[1]:
            return (a[0] * b[0], {v: b[0] * k for v, k in a[1].items()})
        return None
    return None


def _inert(x):
    """An expression whose evaluation cannot fail and whose value the length fragment ignores."""
    return isinstance(x, (int, Str, Sym))


def _aff_len(e, varset, lenvars, obl=None):
    """Length of a list or string expression as an affine Int form, or None if outside the length
    fragment. Slice bounds are appended to `obl` (see `_aff`); elements whose value is not tracked
    (cons/push/list) must be inert, so evaluating them cannot fail unnoticed."""
    if isinstance(e, Str): return (len(str(e)), {})
    if isinstance(e, Sym) and e in lenvars:
        return (0, {lenvars[e]: 1})
    if not isinstance(e, list) or not e:
        return None
    h = e[0]
    if h in ("+", "cat"):  # string / list concatenation; `+` is variadic
        if len(e) < 3: return None
        c, cs = 0, {}
        for x in e[1:]:
            a = _aff_len(x, varset, lenvars, obl)
            if a is None: return None
            c += a[0]
            for v, k in a[1].items(): cs[v] = cs.get(v, 0) + k
        return (c, {v: k for v, k in cs.items() if k})
    if h in ("cons", "push") and len(e) == 3:
        elem, lst = (e[1], e[2]) if h == "cons" else (e[2], e[1])
        if not _inert(elem): return None
        a = _aff_len(lst, varset, lenvars, obl)
        return None if a is None else (a[0] + 1, a[1])
    if h == "slice" and len(e) == 4:
        base = _aff_len(e[1], varset, lenvars, obl)
        f, t = _aff(e[2], varset, lenvars, obl), _aff(e[3], varset, lenvars, obl)
        if base is None or f is None or t is None: return None
        if obl is not None:  # builtin precondition: 0 <= from <= to <= len
            obl += [["<=", 0, e[2]], ["<=", e[2], e[3]], ["<=", e[3], ["len", e[1]]]]
        cs = dict(t[1])
        for v, k in f[1].items(): cs[v] = cs.get(v, 0) - k
        return (t[0] - f[0], {v: k for v, k in cs.items() if k})
    if h == "nil": return (0, {})
    if h == "list":
        return (len(e) - 1, {}) if all(_inert(x) for x in e[1:]) else None
    return None


def _scale(cs, k):
    return {v: x * k for v, x in cs.items()}


def _sub_aff(a, b):
    """a - b as (coeffs, bound): a <= b  <=>  sum(coeffs*var) <= bound."""
    cs = dict(a[1])
    for v, k in b[1].items(): cs[v] = cs.get(v, 0) - k
    return ({v: k for v, k in cs.items() if k}, b[0] - a[0])


def _lin_lits(e, varset, lenvars=None, obl=None):
    """Boolean expr over linear comparisons -> DNF (list of conjunctions of (coeffs, bound) <=).
    Returns None if anything is non-linear. Slice obligations go to `obl` (see `_aff`); they are
    collected unconditionally, ignoring and/or short-circuiting, which is conservative."""
    lenvars = lenvars or {}
    if isinstance(e, bool):
        return [[( {}, 0 )]] if e else None
    if not isinstance(e, list) or not e:
        return None
    h = e[0]
    if h == "and":
        parts = [_lin_lits(x, varset, lenvars, obl) for x in e[1:]]
        if any(p is None for p in parts): return None
        out = [[]]
        for p in parts:
            out = [a + b for a in out for b in p]
        return out
    if h == "or":
        parts = [_lin_lits(x, varset, lenvars, obl) for x in e[1:]]
        if any(p is None for p in parts): return None
        return sum(parts, [])
    if h == "not":
        return _neg(_lin_lits(e[1], varset, lenvars, obl))
    if h in ("<", "<=", ">", ">=", "=", "!="):
        a, b = _aff(e[1], varset, lenvars, obl), _aff(e[2], varset, lenvars, obl)
        if a is None or b is None: return None
        cs, c = _sub_aff(a, b)  # a - b <= c
        if h == "<": return [[(cs, c - 1)]]
        if h == "<=": return [[(cs, c)]]
        if h == ">": return [[(_scale(cs, -1), -c - 1)]]
        if h == ">=": return [[(_scale(cs, -1), -c)]]
        if h == "=": return [[(cs, c), (_scale(cs, -1), -c)]]
        if h == "!=": return [[(cs, c - 1)], [(_scale(cs, -1), -c - 1)]]
    return None


def _neg_lit(lit):
    cs, bound = lit
    return (_scale(cs, -1), -bound - 1)


def _neg(conjs):
    """Negate a DNF (list of conjunctions) -> DNF of the negation."""
    if conjs is None: return None
    out = [[]]
    for conj in conjs:
        out = [a + [_neg_lit(lit)] for a in out for lit in conj]
    return out


def _fm_unsat(constraints):
    """Fourier-Motzkin: is a conjunction of linear (<=) constraints unsatisfiable?
    Each constraint is (coeffs: {var: int}, bound: int): sum(coeff*var) <= bound.
    Sound for the rational relaxation, hence for integers too (UNSAT carries over)."""
    cs = [({v: k for v, k in c.items() if k}, b) for c, b in constraints]
    vs = set()
    for c, _ in cs: vs |= set(c)
    for var in sorted(vs):
        up = [(c, b) for c, b in cs if c.get(var, 0) > 0]
        lo = [(c, b) for c, b in cs if c.get(var, 0) < 0]
        rest = [(c, b) for c, b in cs if c.get(var, 0) == 0]
        new = list(rest)
        for cu, bu in up:
            for cl, bl in lo:
                ku, m = cu[var], -cl[var]  # both > 0
                cnew, bnew = {}, ku * bl + m * bu
                for v, x in cl.items():
                    if v != var: cnew[v] = cnew.get(v, 0) + ku * x
                for v, x in cu.items():
                    if v != var: cnew[v] = cnew.get(v, 0) + m * x
                new.append(({v: x for v, x in cnew.items() if x}, bnew))
        cs = new
    return any(not c and b < 0 for c, b in cs)


def _and_(exprs):
    if not exprs: return True
    if len(exprs) == 1: return exprs[0]
    return ["and"] + exprs


def _dnf_and(a, b):
    return [x + y for x in a for y in b]


def _aff_to_expr(aff):
    const, cs = aff
    terms = [const] if const else []
    for v, k in sorted(cs.items()):
        terms.append(Sym(v) if k == 1 else ["*", k, Sym(v)])
    if not terms: return 0
    if len(terms) == 1: return terms[0]
    return ["+"] + terms


def _subst_result(e, aff):
    def go(x):
        if isinstance(x, Sym) and x == "result":
            return _aff_to_expr(aff)
        if isinstance(x, list):
            return [go(y) for y in x]
        return x
    return go(e)


def _body_paths(body, varset, lenvars=None, obls=None):
    """Enumerate (path_condition_DNF, result_aff) leaves of a linear `if/else` body. Partial-operation
    preconditions are appended to `obls` as (path_condition_DNF, [boolean exprs])."""
    lenvars = lenvars or {}
    out = []
    if obls is None: obls = []
    def walk(e, cond):
        if isinstance(e, list) and e and e[0] == "if":
            if len(e) != 4:
                out.append((None, None)); return
            c, a, b = e[1], e[2], e[3]
            o = []
            clit = _lin_lits(c, varset, lenvars, o)
            if clit is None:
                out.append((None, None)); return
            obls.append((cond, o))
            walk(a, _dnf_and(cond, clit))
            walk(b, _dnf_and(cond, _neg(clit)))
        else:
            o = []
            out.append((cond, _aff(e, varset, lenvars, o)))
            obls.append((cond, o))
    walk(body, [[]])
    return out if all(c is not None and r is not None for c, r in out) else None


def _len_nonneg(lenvars):
    """DNF stating every symbolic length is >= 0 (a fact of the abstraction, always sound to assume)."""
    return [[({lv: -1}, 0) for lv in lenvars.values()]]


def _implies(hyp, goal, varset, lenvars):
    """Does the DNF `hyp` entail the boolean expression `goal`? False when outside the fragment."""
    g = _lin_lits(goal, varset, lenvars)
    neg = _neg(g)
    if neg is None:
        return False
    return all(_fm_unsat(h + n) for h in hyp for n in neg)


def _obligations_hold(hyp, obls, varset, lenvars):
    """Every collected partial-operation precondition holds under `hyp` and its path condition."""
    return all(_implies(_dnf_and(hyp, cond), goal, varset, lenvars) for cond, goals in obls for goal in goals)


def _find_cex(fn, mod, window=64, budget=50_000):
    """Concrete integer counterexample search (a sound witness), or None. Only for all-Int
    signatures: other parameter types have no concrete enumeration here."""
    from itertools import product
    if any(t != "Int" for _, t in fn.params):
        return None
    int_params = [n for n, t in fn.params]
    dom = getattr(fn, "domain", {})
    free = sum(1 for n in int_params if n not in dom)
    if free:  # shrink the window so the search stays within budget
        fixed = 1
        for n in int_params:
            if n in dom: fixed *= dom[n][1] - dom[n][0] + 1
        while window > 0 and fixed * (2 * window + 1) ** free > budget: window //= 2
    ranges = []
    for n in int_params:
        d = dom.get(n)
        ranges.append(range(d[0], d[1] + 1) if d else range(-window, window + 1))
    for args in product(*ranges):
        env = {p: v for (p, _), v in zip(fn.params, args)}
        it = Interp(mod)
        try:
            if not all(it.ev(r, env, "") for r in fn.requires): continue
            it.call(fn.name, args)
        except (AxError, AxFail):
            return {p: dshow(v) for p, v in env.items()}
    return None


def symbolic_prove(fn, mod):
    """Prove `requires => ensures` for *all* unbounded inputs, symbolically. Returns ("proved", None),
    ("refuted", cex) with a concrete counterexample, or ("unknown", None). Sound by construction:
    "proved" only when every counterexample constraint is unsatisfiable (Fourier-Motzkin over the
    linear fragment); "refuted" only with a concrete failing input. Int params are symbolic; a
    List<Int> param is represented by its *length* (a fresh Int), and only length properties are
    provable — anything element-inspecting yields "unknown"."""
    if not fn.ensures or fn.ret != "Int":
        return ("unknown", None)
    if any(t not in ("Int", ("List", "Int"), "Str") for _, t in fn.params):
        return ("unknown", None)
    lenvars = {n: Sym(f"$len${n}") for n, t in fn.params if t in (("List", "Int"), "Str")}
    varset = set(n for n, t in fn.params if t == "Int") | set(lenvars.values())
    if not varset:
        return ("unknown", None)
    req_obl = []
    req = _lin_lits(_and_(fn.requires), varset, lenvars, req_obl)
    if req is None or not _obligations_hold(_len_nonneg(lenvars), [([[]], req_obl)], varset, lenvars):
        return ("unknown", None)
    req = _dnf_and(req, _len_nonneg(lenvars))
    obls = []
    paths = _body_paths(fn.body, varset, lenvars, obls)
    if paths is None or not _obligations_hold(req, obls, varset, lenvars):
        return ("unknown", None)
    conj = (fn.ensures[0][1:] if len(fn.ensures) == 1 and isinstance(fn.ensures[0], list)
            and fn.ensures[0][0] == "and" else fn.ensures)
    for path_cond, result_aff in paths:
        for en in conj:
            en2 = _subst_result(en, result_aff)
            en_obl = []
            en2lit = _lin_lits(en2, varset, lenvars, en_obl)
            if en2lit is None or not _obligations_hold(req, [(path_cond, en_obl)], varset, lenvars):
                return ("unknown", None)
            neg = _neg(en2lit)
            if neg is None:
                return ("unknown", None)
            for ralt in req:
                for palt in path_cond:
                    for nalt in neg:
                        if not _fm_unsat(ralt + palt + nalt):
                            cex = _find_cex(fn, mod)
                            return ("refuted", cex) if cex is not None else ("unknown", None)
    return ("proved", None)



def _self_calls(e, fname, out):
    """Collect every call node `(fname ...)` in e, including calls nested in arguments."""
    if isinstance(e, list) and e:
        if e[0] == fname: out.append(e)
        for x in e: _self_calls(x, fname, out)
    return out


def _replace_node(e, node, repl):
    """Replace the (identity-matched) subexpression `node` with `repl`."""
    if e is node: return repl
    if isinstance(e, list): return [_replace_node(x, node, repl) for x in e]
    return e


def _subst_many(e, mapping):
    """Simultaneously replace parameter symbols by expressions."""
    if isinstance(e, Sym): return mapping.get(e, e)
    if isinstance(e, list): return [_subst_many(x, mapping) for x in e]
    return e


def inductive_prove(fn, mod):
    """Structural induction over a single List<Int> parameter, for the length fragment. Handles the
    pattern `f(xs, ...) = if len(xs) == 0 then BASE else STEP(f(xs.slice(1, len(xs)), a1, ...))`
    with exactly one self-call. The induction hypothesis is the contract instantiated at the
    recursive call's *actual* arguments, and is only assumed after proving the call satisfies
    `requires`. Returns ("proved", None) or ("unknown", None); never a false "proved"."""
    if fn.ret != "Int" or not fn.ensures:
        return ("unknown", None)
    if any(t not in ("Int", ("List", "Int")) for _, t in fn.params):
        return ("unknown", None)
    list_params = [n for n, t in fn.params if t == ("List", "Int")]
    body = fn.body
    if not (isinstance(body, list) and len(body) == 4 and body[0] == "if"):
        return ("unknown", None)
    cond, base, step = body[1], body[2], body[3]
    xs = None
    if (isinstance(cond, list) and len(cond) == 3 and cond[0] == "=" and cond[2] == 0
            and not isinstance(cond[2], bool) and isinstance(cond[1], list) and len(cond[1]) == 2
            and cond[1][0] == "len" and isinstance(cond[1][1], Sym) and cond[1][1] in list_params):
        xs = cond[1][1]
    if xs is None or _self_calls(cond, fn.name, []) or _self_calls(base, fn.name, []):
        return ("unknown", None)
    calls = _self_calls(step, fn.name, [])
    if len(calls) != 1:
        return ("unknown", None)
    call = calls[0]
    args = call[1:]
    if len(args) != len(fn.params) or any(is_kw(a) for a in args):
        return ("unknown", None)
    xi = [n for n, _ in fn.params].index(xs)
    if args[xi] != ["slice", Sym(xs), 1, ["len", Sym(xs)]]:
        return ("unknown", None)
    actual = {Sym(n): a for (n, _), a in zip(fn.params, args)}
    ih = Sym("$ih$")
    replaced = _replace_node(step, call, ih)
    lenvars = {n: Sym(f"$len${n}") for n in list_params}
    varset = set(n for n, t in fn.params if t == "Int") | set(lenvars.values()) | {ih}
    nonneg = _len_nonneg(lenvars)
    req_obl = []
    req = _lin_lits(_and_(fn.requires), varset, lenvars, req_obl)
    if req is None or not _obligations_hold(nonneg, [([[]], req_obl)], varset, lenvars):
        return ("unknown", None)
    req = _dnf_and(req, nonneg)
    conj = (fn.ensures[0][1:] if len(fn.ensures) == 1 and isinstance(fn.ensures[0], list)
            and fn.ensures[0][0] == "and" else fn.ensures)

    def contract_ok(hyp, result_aff):
        for en in conj:
            o = []
            if _lin_lits(_subst_result(en, result_aff), varset, lenvars, o) is None: return False
            if not _obligations_hold(hyp, [([[]], o)], varset, lenvars): return False
        return _check_contract(hyp, [[]], conj, result_aff, varset, lenvars)

    # base case: len(xs) == 0
    zero = _dnf_and(req, _lin_lits(["=", ["len", Sym(xs)], 0], varset, lenvars))
    base_obl = []
    base_aff = _aff(base, varset, lenvars, base_obl)
    if (base_aff is None or not _obligations_hold(zero, [([[]], base_obl)], varset, lenvars)
            or not contract_ok(zero, base_aff)):
        return ("unknown", None)
    # step case: len(xs) >= 1; the recursive call's arguments must be in the fragment and satisfy
    # `requires`, then the hypothesis is ensures[params := actual arguments, result := ih]
    pos = _dnf_and(req, _lin_lits([">=", ["len", Sym(xs)], 1], varset, lenvars))
    arg_obl = []
    for (n, t), a in zip(fn.params, args):
        ok = _aff(a, varset, lenvars, arg_obl) if t == "Int" else _aff_len(a, varset, lenvars, arg_obl)
        if ok is None: return ("unknown", None)
    if not _obligations_hold(pos, [([[]], arg_obl)], varset, lenvars):
        return ("unknown", None)
    if not all(_implies(pos, _subst_many(r, actual), varset, lenvars) for r in fn.requires):
        return ("unknown", None)
    ih_ensures = [_subst_result(_subst_many(en, actual), (0, {ih: 1})) for en in fn.ensures]
    ih_lit = _lin_lits(_and_(ih_ensures), varset, lenvars)
    if ih_lit is None:
        return ("unknown", None)
    hyp = _dnf_and(pos, ih_lit)
    step_obl = []
    step_aff = _aff(replaced, varset, lenvars, step_obl)
    if (step_aff is None or not _obligations_hold(hyp, [([[]], step_obl)], varset, lenvars)
            or not contract_ok(hyp, step_aff)):
        return ("unknown", None)
    return ("proved", None)


def _term_key(x):
    """A hashable key for a string term: a parameter name, or a string literal."""
    if isinstance(x, Str): return repr(str(x))
    if isinstance(x, Sym): return str(x)
    return None


def _str_terms(e, terms):
    """Collect string *literals* (not operator symbols) as terms; params are added separately."""
    if isinstance(e, Str):
        terms.add(repr(str(e)))
    elif isinstance(e, list):
        for x in e: _str_terms(x, terms)


def _atom_true(atom, rank):
    """Evaluate a comparison atom `(< | <= | > | >= | = | !=) t1 t2` under a rank assignment."""
    h = atom[0]
    a, b = _term_key(atom[1]), _term_key(atom[2])
    if a is None or b is None or a not in rank or b not in rank:
        return None
    ra, rb = rank[a], rank[b]
    if h == "<": return ra < rb
    if h == "<=": return ra <= rb
    if h == ">": return ra > rb
    if h == ">=": return ra >= rb
    if h == "=": return ra == rb
    if h == "!=": return ra != rb
    return None


def _bool_true(e, rank):
    """Evaluate a boolean expression over comparison atoms under a rank assignment. Returns None
    when any part is outside the order fragment; None propagates (never treated as True/False)."""
    if isinstance(e, bool): return e
    if not isinstance(e, list) or not e: return None
    h = e[0]
    if h in ("not", "and", "or"):
        vals = [_bool_true(x, rank) for x in e[1:]]
        if any(v is None for v in vals) or (h == "not" and len(vals) != 1): return None
        if h == "not": return not vals[0]
        return all(vals) if h == "and" else any(vals)
    if h in ("<", "<=", ">", ">=", "=", "!=") and len(e) == 3: return _atom_true(e, rank)
    return None


def _subst_term(e, var, repl):
    if isinstance(e, Sym):
        return repl if e == var else e
    if isinstance(e, list):
        return [_subst_term(x, var, repl) for x in e]
    return e


def ordered_prove(fn, mod):
    """Decision procedure for the theory of equality + linear order over a finite set of string
    terms: proves `max`/`min`/`clamp`-style contracts over Str by enumerating every total preorder
    of the terms. Sound and complete for the order fragment; returns ("proved", None) or
    ("unknown", None)."""
    from itertools import product
    if fn.ret != "Str" or not fn.ensures or any(t != "Str" for _, t in fn.params):
        return ("unknown", None)
    terms = set()
    _str_terms(fn.body, terms)
    for en in fn.ensures: _str_terms(en, terms)
    for n, _ in fn.params: terms.add(n)
    terms = sorted(terms)
    n = len(terms)
    if n > 4 or n == 0:  # combinatorial guard
        return ("unknown", None)
    conj = (fn.ensures[0][1:] if len(fn.ensures) == 1 and isinstance(fn.ensures[0], list)
            and fn.ensures[0][0] == "and" else fn.ensures)
    req = _and_(fn.requires)
    for ranks in product(range(n), repeat=n):
        rank = dict(zip(terms, ranks))
        if not _check_ordered_body(fn.body, req, conj, rank):
            return ("unknown", None)
    return ("proved", None)


def _check_ordered_body(body, req, conj, rank):
    """For every path through `if/else`, `requires => ensures` holds under this rank assignment."""
    def walk(e, cond):
        if isinstance(e, list) and e and e[0] == "if":
            if len(e) != 4: return False
            c, a, b = e[1], e[2], e[3]
            return walk(a, cond + [c]) and walk(b, cond + [["not", c]])
        # leaf: e is the result term; anything not decidable here makes the proof fail
        r = _bool_true(req, rank)
        if r is None: return False
        if r is False:
            return True  # precondition false: contract holds vacuously
        cv = [_bool_true(x, rank) for x in cond]
        if any(v is None for v in cv): return False
        if not all(cv):
            return True  # path not taken under this assignment
        for en in conj:
            en2 = _subst_term(en, Sym("result"), e)
            if _bool_true(en2, rank) is not True:
                return False
        return True
    return walk(body, [])


def _check_contract(extra, path, conj, result_aff, varset, lenvars):
    """Is `extra ∧ path ∧ ¬(every ensures conjunct with result_aff)` unsatisfiable?"""
    for en in conj:
        en2 = _subst_result(en, result_aff)
        en2lit = _lin_lits(en2, varset, lenvars)
        if en2lit is None:
            return False
        neg = _neg(en2lit)
        if neg is None:
            return False
        for rextra in extra:
            for palt in path:
                for nalt in neg:
                    if not _fm_unsat(rextra + palt + nalt):
                        return False
    return True



# ---------------------------------------------------------------- proof (bounded exhaustive)


PROVE_MAX_LIST = 4  # lists are enumerated up to this length (a domain bounds elements, not length)


def _domain_bounds(fn, budget=200_000):
    """The values to enumerate per parameter for an exhaustive proof, or None. Returns (bounds,
    total): bounds is None when a parameter has no domain or when the case count exceeds the
    budget (huge domains are counted, never materialized — materializing e.g. 2e9 elements would
    exhaust memory), with `total` distinguishing the two None cases."""
    from itertools import product
    total = 1
    counts = []
    for name, t in fn.params:
        if t == "Bool":
            counts.append(2)
        elif t == "Int":
            d = getattr(fn, "domain", {}).get(name)
            if not d: return None, None
            lo, hi = d
            counts.append(hi - lo + 1)
        elif t == ("List", "Int"):
            d = getattr(fn, "domain", {}).get(name)
            if not d: return None, None
            lo, hi = d
            n = sum((hi - lo + 1) ** L for L in range(PROVE_MAX_LIST + 1))
            counts.append(n)
        else:
            return None, None
        total *= counts[-1]
        if total > budget:
            return None, total
    out = []
    for name, t in fn.params:
        if t == "Bool":
            out.append([False, True])
        elif t == "Int":
            lo, hi = getattr(fn, "domain", {}).get(name)
            out.append(list(range(lo, hi + 1)))
        else:
            lo, hi = getattr(fn, "domain", {}).get(name)
            elems = list(range(lo, hi + 1))
            lsts = []
            for L in range(PROVE_MAX_LIST + 1):
                lsts += [list(p) for p in product(elems, repeat=L)]
            out.append(lsts)
    return out, total


def _smt_or_legacy(fn, mod, proved=None):
    """Primary: the SMT backend (`z3`). The hand-written symbolic/inductive/ordered provers are
    kept only as a refutation cross-check: they may report "refuted" only with a counterexample
    confirmed by the interpreter replay, and they may NEVER be the only reason for "proved"
    (ToDo P0-1 G6, R4). An SMT crash is an honest unknown with an `internal:` reason (ToDo R3)."""
    import axon_smt
    if axon_smt.z3 is not None:
        try:
            status, cex = _z3_prove_walled(fn, mod, proved)
        except Exception as e:
            return "unbounded", f"internal: smt error: {type(e).__name__}: {e}", None
        if status in ("proved", "refuted"):
            if status == "refuted" and isinstance(cex, dict):  # ToDo R10: the LLM report fields
                extra = {}
                for k in ("_obligation", "_fix", "_error", "_path"):
                    if cex.get(k) is not None:
                        extra[k[1:]] = cex.pop(k)
                if extra.get("path"):
                    extra["line"] = node_line(mod, extra["path"])
                cex.update(extra)
            return status, cex or {}, "smt"
        for prover, how in ((symbolic_prove, "symbolic"), (inductive_prove, "inductive"),
                            (ordered_prove, "ordered")):
            s, c = prover(fn, mod)
            ok, err = axon_smt._replay_fails(fn, mod, c) if c else (False, None)
            if s == "refuted" and c and ok:
                return "refuted", _replay_report(c, err), how
        # keep the SMT's reason: an `internal:` reason is a prover bug and must fail the gate
        return "unbounded", cex if isinstance(cex, str) else None, None
    # Without z3 (R4): the hand-written provers may only *refute*, gated by the replay — never
    # "proved". The bounded (domain ...) prover remains the only prover that can say "proved".
    for prover, how in ((symbolic_prove, "symbolic"), (inductive_prove, "inductive"),
                        (ordered_prove, "ordered")):
        s, c = prover(fn, mod)
        ok, err = axon_smt._replay_fails(fn, mod, c) if c else (False, None)
        if s == "refuted" and c and ok:
            return "refuted", _replay_report(c, err), how
    return "unbounded", axon_smt.Z3_REASON or "z3 not available", None


def _z3_prove_walled(fn, mod, proved):
    """ToDo R13: with AXON_PROVE_WALL=N (seconds), each function is proved in a forked child that
    is killed after N seconds — the only way out of a solver that hangs without honouring its own
    timeout (z3 < 4.9.0's scoped_timer deadlock). Off by default (a fork per function)."""
    import axon_smt
    wall = float(os.environ.get("AXON_PROVE_WALL") or 0)
    if wall <= 0 or not hasattr(os, "fork"):
        return axon_smt.z3_prove(fn, mod, proved=proved)
    import pickle, select, signal as _signal
    rfd, wfd = os.pipe()
    pid = os.fork()
    if pid == 0:  # child: prove, send the result, exit without running any cleanup
        os.close(rfd)
        try:
            data = pickle.dumps(("ok", axon_smt.z3_prove(fn, mod, proved=proved)))
        except BaseException as e:
            data = pickle.dumps(("err", f"{type(e).__name__}: {e}"))
        with os.fdopen(wfd, "wb") as fh:
            fh.write(data)
        os._exit(0)
    os.close(wfd)
    chunks, deadline, done = [], time.time() + wall, False
    with os.fdopen(rfd, "rb") as fh:
        while True:
            left = deadline - time.time()
            if left <= 0 or not select.select([fh], [], [], left)[0]:
                break
            b = os.read(fh.fileno(), 1 << 16)
            if not b:
                done = True
                break
            chunks.append(b)
    if not done:
        os.kill(pid, _signal.SIGKILL)
        os.waitpid(pid, 0)
        return "unknown", f"solver did not return within {wall:g}s (AXON_PROVE_WALL)"
    os.waitpid(pid, 0)
    kind, val = pickle.loads(b"".join(chunks))
    if kind == "err":
        raise RuntimeError(val)
    return val


def _replay_report(c, err):
    """ToDo R10: a hand-written prover's refutation, confirmed by the replay, names what failed
    (the replay's error), where (its path, turned into a line by the caller) and the fix."""
    if err is None:
        return c
    c = {**c, "_error": err.d.get("code"), "_path": err.d.get("path")}
    if c.get("_obligation") is None:
        c["_obligation"] = f"{err.d.get('message')} ({err.d.get('code')})"
    if c.get("_fix") is None and err.d.get("fix"):
        c["_fix"] = err.d.get("fix")
    return c


def prove(mod, names, budget=200_000):
    """Exhaustively check every contract over its declared (domain ...): report each function as
    proved (all inputs checked), refuted (a counterexample), or unbounded (add (domain ...)).
    This is bounded model checking, the deterministic precursor to an SMT backend."""
    import axon_smt  # ToDo R10: fix hints for the reported reasons
    import axon_evidence
    from itertools import product
    ck = Checker(mod); good = ck.check()
    if ck.errors:
        return {"ok": False, "errors": ck.errors}
    results = []
    # ToDo R5: prove callees before callers — a caller may assume a callee's contract only if the
    # callee is already proved. Mutual recursion (a cycle of length > 1) stays unknown.
    calls, _callers = call_graph(mod)
    smt_status, visiting = {}, set()
    gap = {n: ((f"reaches a hole in '{g['hole']}'", "replace `??` with an expression") if "hole" in g else
               (f"termination is unchecked: a loop in '{g['loop']}' has no measure", "add `decreases EXPR` to that loop"))
           for n, g in gaps(mod).items()}  # v0.94: decided before any prover sees the function

    def deps_status(name):
        """(status, cex, how) of the fn after its callees have been decided; memoized."""
        if name in smt_status:
            return smt_status[name]
        if name in gap: return "unbounded", gap[name][0], None
        if name in visiting:  # a cycle: both fns stay unknown
            return "unbounded", f"mutual recursion with {name}", None
        visiting.add(name)
        proved_callees = set()
        for callee in sorted(calls.get(name, ()) - {name}):
            st, cex, _ = deps_status(callee)
            if st == "proved":
                proved_callees.add(callee)
        seen, todo = {name}, [name]  # v0.115: and what those call, because a helper without `ensures` is read through
        while todo:
            for g in calls.get(todo.pop(), ()):
                if g not in seen:
                    seen.add(g); todo.append(g)
                    if smt_status.get(g, ("",))[0] == "proved": proved_callees.add(g)
        visiting.discard(name)
        fn = mod.fns[name]
        st, cex, how = _smt_or_legacy(fn, mod, proved=proved_callees)
        smt_status[name] = (st, cex, how)
        return st, cex, how

    for name in names:
        fn = mod.fns[name]
        if fn.effects & OUTSIDE or name not in good or not (fn.contracts() or makes_checked(fn.body)):
            results.append({"fn": name, "status": "skipped",
                            "reason": "performs io/ffi" if fn.effects & {"io", "ffi"} else
                                      "depends on the outside world" if fn.effects & OUTSIDE else
                                      ("does not type-check" if name not in good else "no contracts")})
            continue
        if name in gap:
            results.append({"fn": name, "status": "unbounded", "reason": gap[name][0], "fix": gap[name][1]})
            continue
        bounds, total = _domain_bounds(fn)
        if bounds is None and total is not None:
            results.append({"fn": name, "status": "unbounded", "cases": total,
                            "fix": f"the domain has {total} cases; narrow it or raise the budget"})
            continue
        if bounds is None:
            status, cex, how = deps_status(name)
            if status == "proved":
                results.append({"fn": name, "status": "proved", how: True,
                                "cases": "all inputs"})
            elif status == "refuted":
                if isinstance(cex, dict):  # ToDo R10: the LLM report fields, from any prover
                    extra = {}
                    for k in ("_obligation", "_fix", "_error", "_path"):
                        if cex.get(k) is not None:
                            extra[k[1:]] = cex.pop(k)
                    if extra.get("path"):
                        extra["line"] = node_line(mod, extra["path"])
                    cex.update(extra)
                results.append({"fn": name, "status": "refuted", how: True, **cex})
            else:
                entry = {"fn": name, "status": "unbounded",
                         "fix": surface_fix("add (domain (param LO HI)) for every Int / (List Int) parameter", "add `domain a in LO..HI` for every Int / List<Int> parameter: every case is tried then")}
                if axon_smt.z3 is None:
                    entry["fix"] = f"{axon_evidence.solver_fix()}; or " + entry["fix"]
                if isinstance(cex, str) and cex:  # the SMT's reason, e.g. `internal: ...` (ToDo R1)
                    entry["reason"] = cex
                    hint = axon_smt.fix_hint(cex)  # ToDo R10: a fix hint for the reason
                    if hint:
                        entry["hint"] = hint
                results.append(entry)
            continue
        total = 1
        for b in bounds: total *= len(b)
        if total > budget:
            results.append({"fn": name, "status": "unbounded", "cases": total,
                            "fix": f"the domain has {total} cases; narrow it or raise the budget"})
            continue
        tried = rejected = 0
        bad = None
        for args in product(*bounds):
            env = {p: v for (p, _), v in zip(fn.params, args)}
            it = Interp(mod)
            try:
                if not all(it.ev(r, env, "") for r in fn.requires): rejected += 1; continue
            except (AxError, AxFail): rejected += 1; continue
            tried += 1
            try:
                it.call(fn.name, args)
            except AxFail:
                continue  # a declared fail is a valid outcome, not a refutation
            except AxError as e:
                bad = {"input": {p: dshow(v) for p, v in env.items()}, "error": e.d}
                break
        if bad:
            results.append({"fn": name, "status": "refuted", **bad})
        else:
            results.append({"fn": name, "status": "proved", "cases": tried, "rejected": rejected})
    ref = [r for r in results if r["status"] == "refuted"]
    done, left = (sum(r["status"] == s for r in results) for s in ("proved", "unbounded"))
    # v0.93: "OK" means every contract was proved. A run that proved nothing is not a success either
    # (without z3 it used to be "OK: 0 proved"), so it is not `ok`.
    word = "FAIL" if ref else "OK" if not left else "INCOMPLETE" if done else "NOTHING PROVED"
    summary = (f"{word}: "
               f"{done} proved, "
               f"{len(ref)} refuted, "
               f"{left} unbounded, "
               f"{sum(r['status'] == 'skipped' for r in results)} skipped"
               + (f", refuted: {', '.join(r['fn'] for r in ref)}" if ref else ""))
    out = {"ok": word in ("OK", "INCOMPLETE"), "complete": word == "OK", "summary": summary, "functions": results}
    if left and axon_evidence.solver_note(): out["note"] = axon_evidence.solver_note()
    return with_assumptions(out, mod)


# ---------------------------------------------------------------- mutation testing

MUT_HEAD = {"+": ["-"], "-": ["+"], "*": ["+"], "<": ["<=", ">"], "<=": ["<", ">="],
            ">": [">=", "<"], ">=": [">", "<="], "and": ["or"], "or": ["and"]}


def src_of(e):
    """An expression as the author wrote it: surface notation (with generated name suffixes removed) for
    .axs modules, S-expressions otherwise."""
    return re.sub(r"__\d+\b", "", strip(rx(e))) if SURFACE["on"] else show(e)


def snip(x, n=60):
    t = src_of(x)
    return t if len(t) <= n else t[:n - 3] + "..."


def mutants(e, p):
    """Yield (path, description, new_tree) for every single-point mutation of e.
    Contracts, loop invariants and measures are never mutated: they are the judges."""
    if isinstance(e, bool): yield p, f"{show(e)} -> {show(not e)}", (not e); return
    if isinstance(e, int):
        for d in (1, -1): yield p, f"{e} -> {e + d}", e + d
        return
    if not isinstance(e, list) or not e: return
    h = e[0]
    if isinstance(h, Sym) and h in MUT_HEAD:
        for r in MUT_HEAD[h]:
            m = [Sym(r)] + e[1:]
            yield p, f"{snip(e)} -> {snip(m)}", m
    if h == "=": yield p, f"{snip(e)} -> (not ...)", [Sym("not"), e]
    if h == "neg" and len(e) == 2: yield p, f"{snip(e)} -> {snip(e[1])}", e[1]  # drop the negation
    if h == "if": yield p, f"{snip(e)}: swap then/else", [e[0], e[1], e[3], e[2]]
    if h in ("invariant", "decreases", "nil"): return
    for i in range(1, len(e)):
        for sp, d, r in mutants(e[i], f"{p}/{i}"):
            new = e[:i] + [r] + e[i + 1:]
            if not isinstance(e[i], list): d = f"{snip(e)} -> {snip(new)}"  # literals: show the enclosing form
            yield sp, d, new


MUTATE_SECONDS = 240.0


def mutation_test(mod, names, n=40):
    t_start = time.time()
    good = Checker(mod).check()
    callers = {f: {g for g, gf in mod.fns.items() if g != f and ("fn", f) in fn_refs(gf)} for f in mod.fns}
    results = []
    for name in names:
        fn = mod.fns[name]
        if fn.effects & {"io", "ffi"} or name not in good:
            results.append({"fn": name, "status": "skipped",
                            "reason": "performs io/ffi" if fn.effects & {"io", "ffi"} else "does not type-check"})
            continue
        # The mutated function itself, then everything that (transitively) depends on it.
        judges, todo = [name], [name]
        while todo:
            for c in sorted(callers[todo.pop()]):
                if c not in judges: judges.append(c); todo.append(c)
        killed = static = 0
        survivors = []
        skipped_budget = 0
        for sp, desc, body in mutants(fn.body, f"fn:{name}/body"):
            if time.time() - t_start > MUTATE_SECONDS:
                skipped_budget += 1; continue
            m = copy_module(mod, {**mod.fns, name: Fn(**{**fn.__dict__, "body": body})})
            ck = Checker(m); mgood = ck.check()
            if ck.errors: static += 1; continue
            dead = False
            for tn, te, code in m.tests:  # ToDo R8: a test may expect an error code
                try:
                    v = run_test_expr(m, te, tn)
                    dead = code is not None or not v
                except AxError as err: dead = err.d["code"] != code
                except AxFail: dead = code != "fail"
                if dead: break
            for j in judges:
                if dead: break
                if j in mgood: dead = prop_test(m, m.fns[j], n=n, quiet=True)["status"] == "counterexample"
            if dead: killed += 1
            else: survivors.append({"path": sp, "mutation": desc})
        total = killed + static + len(survivors)
        if skipped_budget:
            results.append({"fn": name, "warning": {
                "code": "W_SLOW", "path": f"fn:{name}", "message": f"time budget of {MUTATE_SECONDS:.0f} s used up: "
                f"{skipped_budget} mutants of '{name}' were not run (results are partial)",
                "fix": "mutate one function at a time (mutate FILE FN), or make slow tests (brute-force checks) smaller"}})
        res = {"fn": name, "mutants": total, "killed": killed + static, "survived": len(survivors),
               "score": round((killed + static) / total, 2) if total else 1.0}
        if survivors:
            res["survivors"] = survivors
            res["fix"] = ("no contract, test or caller noticed these changes: strengthen (ensures ...), "
                          "add a (test ...), or confirm the mutant is equivalent")
        results.append(res)
    return results


# ---------------------------------------------------------------- optional renderer

INFIX = {"+": "+", "-": "-", "*": "*", "div": "/", "mod": "%", "<": "<", "<=": "<=",
         ">": ">", ">=": ">=", "=": "==", "and": "and", "or": "or"}


def rx(e):
    if isinstance(e, bool): return "true" if e else "false"
    if isinstance(e, Str): return ax_quote(e)
    if isinstance(e, U64): return f"{int(e)}u64"
    if not isinstance(e, list): return str(e)
    h = e[0]
    if h in INFIX: return "(" + f" {INFIX[h]} ".join(rx(x) for x in e[1:]) + ")"
    if h == "not": return f"not {rx(e[1])}"
    if h == "if": return f"({rx(e[2])} if {rx(e[1])} else {rx(e[3])})"
    if h == "let": return f"(let {e[1]} = {rx(e[2])} in {rx(e[3])})"
    if h == "list": return "[" + ", ".join(rx(x) for x in e[1:]) + "]"
    if h == "nil": return f"[]: {_type_text(e[1])}"
    if h == "??": return "??" if len(e) == 1 or e[1] == "_" else f"(?? : {_type_text(e[1])})"
    if h == "get": return f"{rx(e[1])}[{rx(e[2])}]"
    if h == "set": return f"{rx(e[1])}[{rx(e[2])} := {strip(rx(e[3]))}]"
    if h == "lambda":
        ps = [str(n) if t is None else f"{n}: {_type_text(t)}" for n, t in lam_params(e)]
        return f"|{', '.join(ps)}| {strip(rx(e[2]))}"
    if h in ("forall", "exists"):
        return f"({h} {e[1][0]} in {strip(rx(e[1][1]))}..{strip(rx(e[1][2]))}: {strip(rx(e[2]))})"
    if h == "do": return "{ " + "; ".join(rx(x) for x in e[1:]) + " }"
    if h == "loop":
        out = []; rs(e, 0, False, out); return "(" + " | ".join(x.strip() for x in out) + ")"
    if h == "match":
        return "(match " + rx(e[1]) + " | " + " | ".join(
            f"{rcase(c[1])} -> {strip(rx(c[2]))}" for c in e[2:]) + ")"
    if tuple_size(h): return "(" + ", ".join(rx(x) for x in e[1:]) + ")"
    if h == "field" and len(e) == 3 and str(e[2])[:1] == "_" and str(e[2])[1:].isdigit(): return f"{rx(e[1])}.{str(e[2])[1:]}"
    if h == "with-resource":
        return f"(with-resource {e[1]} {rx(e[2])} {strip(rx(e[3]))} {strip(rx(e[4]))})"
    if any(is_kw(a) for a in e[1:]):
        parts, i = [], 1
        while i < len(e):  # named and positional arguments may be mixed in one call (v0.117)
            if is_kw(e[i]) and i + 1 < len(e): parts.append(f"{e[i][1:]}={strip(rx(e[i + 1]))}"); i += 2
            else: parts.append(strip(rx(e[i]))); i += 1
        return f"{h}(" + ", ".join(parts) + ")"
    return f"{h}(" + ", ".join(rx(x) for x in e[1:]) + ")"


def rcase(c): return ("" if tuple_size(c[0]) else str(c[0])) + f"({', '.join(c[1:])})"


def strip(s): return s[1:-1] if s.startswith("(") and s.endswith(")") and not is_tuple_text(s) else s


def is_tuple_text(s):
    """`(a, b)`: these parentheses belong to a tuple (v0.107)."""
    if ", " not in s: return False
    depth, i = 0, 0
    while i < len(s):
        c = s[i]
        if c == '"':
            i += 1
            while s[i:i + 1] not in ('"', ""): i += 2 if s[i] == "\\" else 1
        elif c in "([{": depth += 1
        elif c in ")]}": depth -= 1
        elif c == "," and depth == 1: return True
        elif c == "|" and depth == 1: return False  # the parameters of a lambda
        i += 1
    return False


def rs(e, ind, tail, out):
    pad = "    " * ind
    if isinstance(e, list) and e and e[0] == "let":
        out.append(f"{pad}{e[1]} = {strip(rx(e[2]))}"); rs(e[3], ind, tail, out)
    elif isinstance(e, list) and e and e[0] == "if":
        out.append(f"{pad}if {strip(rx(e[1]))}:"); rs(e[2], ind + 1, tail, out)
        els = e[3]
        while isinstance(els, list) and els and els[0] == "if":
            out.append(f"{pad}elif {strip(rx(els[1]))}:"); rs(els[2], ind + 1, tail, out); els = els[3]
        out.append(f"{pad}else:"); rs(els, ind + 1, tail, out)
    elif isinstance(e, list) and e and e[0] == "do":
        for x in e[1:-1]: rs(x, ind, False, out)
        rs(e[-1], ind, tail, out)
    elif isinstance(e, list) and e and e[0] == "loop":
        lvars, cl = loop_parts(e, "")
        out.append(f"{pad}loop " + ", ".join((f"{n} = " if t == "_" else f"{n}: {_type_text(t)} = ") + strip(rx(i))
                                             for n, t, i, _ in lvars) + ":")
        for inv in cl.get("invariant", (0, []))[1]: out.append(f"{pad}    invariant {strip(rx(inv))}")
        dec = cl["decreases"][1][0]
        out.append(f"{pad}    decreases " + ("(unchecked)" if unchecked(dec) else strip(rx(dec))))
        out.append(f"{pad}    until {strip(rx(cl['until'][1][0]))} -> "
                   f"{'return ' if tail else ''}{strip(rx(cl['result'][1][0]))}")
        for wn, wx in cl.get("with", (0, []))[1]: out.append(f"{pad}    with {wn} = {strip(rx(wx))}")
        out.append(f"{pad}    next " + ", ".join(f"{n} = {strip(rx(x))}"
                                                 for (n, _, _, _), x in zip(lvars, cl["next"][1])))
    elif isinstance(e, list) and e and e[0] == "match":
        out.append(f"{pad}match {strip(rx(e[1]))}:")
        for c in e[2:]:
            out.append(f"{pad}    case {rcase(c[1])}:"); rs(c[2], ind + 2, tail, out)
    elif isinstance(e, list) and e and e[0] == "fail":
        out.append(f"{pad}fail {rx(e[1])}")
    else:
        out.append(f"{pad}{'return ' if tail else ''}{strip(rx(e))}")


def _type_text(t):
    """A type for display. A generic function's type parameter is not a known type outside its
    function, and its S-expression already reads the same, e.g. (List T)."""
    try: return tstr(parse_type(t, ""))
    except AxError: return show(t)


def render(mod):
    hs, out = Hasher(mod), [f"# module {mod.name}   (rendered view; the .ax file is the source of truth)", ""]
    for tn, ctors in mod.types.items():
        if tuple_size(tn) or tn == RESULT: continue
        tps = TARITY.get(tn, [])
        out.append(f"type {tn}" + (f"<{', '.join(tps)}>" if tps else "") + " = " + " | ".join(
            f"{c}({', '.join(f'{f}: {tstr(t)}' for f, t in fs)})" + "".join(f" invariant {strip(rx(x))}" for x in INVS.get(c, ())) for c, fs in ctors.items()))
    if mod.types: out.append("")
    for a in getattr(mod, "assumed", []): out += [f"assume {ax_quote(a['text'])}", ""]
    for fn in mod.fns.values():
        if fn.doc: out.append(f"# {fn.doc}")
        ps = ", ".join(f"{p}: {tstr(t)}" for p, t in fn.params)
        effs = ", ".join(sorted(e for e in fn.effects if e != "fail"))
        ft = getattr(fn, "fail_type", None)
        if "fail" in fn.effects:
            effs = (effs + ", " if effs else "") + ("fail " + tstr(ft) if ft and ft != "Str" else "fail")
        out.append(f"def {fn.name}({ps}) -> {tstr(fn.ret)}" + (f"   [{effs}]" if effs else "") + f"   {hs.h(fn.name)}")
        for r in fn.requires: out.append(f"    requires {strip(rx(r))}")
        for r in fn.ensures: out.append(f"    ensures  {strip(rx(r))}")
        for r in fn.fails: out.append(f"    fails if {strip(rx(r))}")
        for a in getattr(fn, "assumes", None) or []: out.append(f"    assume   {ax_quote(a)}")
        rs(fn.body, 1, True, out); out.append("")
    import axon_model
    for name, e, code in mod.tests:
        if axon_model.is_model(e): out += axon_model.render(name, e, lambda x: strip(rx(x))); continue
        t = getattr(mod, "traces", {}).get(name)
        out.append(f"test {name}" + (f" replay {ax_quote(t)}" if t else "") + (f" fails {code}" if code else "") + f": {strip(rx(e))}")
    return "\n".join(out).rstrip() + "\n"


# ---------------------------------------------------------------- CLI

CURRENT = {"mod": None}


def generated_names(mod):
    """ToDo P3-7: the identifiers the surface translator generated (a `__N` suffix: a user function
    named like a builtin, `max` -> `max__0`, or a reassigned variable, `best` -> `best__1`), mapped
    back to the names the author wrote. Only these exact tokens are rewritten in output."""
    if not getattr(mod, "surface", False): return {}
    names = {RESULT, OK, ERR} | set(mod.fns) | {p for fn in mod.fns.values() for p, _ in fn.params}

    def walk(e):
        if isinstance(e, Sym): names.add(str(e))
        elif isinstance(e, list):
            for x in e: walk(x)
    for fn in mod.fns.values():
        for x in [fn.body, *fn.contracts()]: walk(x)
    for _, e, _ in mod.tests: walk(e)
    return {n: re.sub(r"__\d+$", "", n) for n in names if re.search(r"[A-Za-z0-9_]__\d+$", n)}


def undecorate(text, mod):
    gen = generated_names(mod) if mod is not None else {}
    if not gen: return text
    alt = "|".join(re.escape(n) for n in sorted(gen, key=len, reverse=True))
    return re.sub(r"(?<![\w.])(" + alt + r")(?!\w)", lambda m: gen[m.group(1)], text)


def emit(obj):
    if CURRENT["mod"] is not None and getattr(CURRENT["mod"], "surface", False): add_lines(obj, CURRENT["mod"])
    print(undecorate(json.dumps(obj, indent=2, ensure_ascii=False), CURRENT["mod"]))


def main(argv):
    usage = ("usage: axon.py (check|test|verify|prove|evidence|mutate|context|impact|run|hash|render|rust) FILE [FN [ARGS...] | OUTDIR]\n"
             "       axon.py diff OLD NEW [FN...] | diff FILE --rev REV [FN...]")
    if len(argv) < 2: print(usage, file=sys.stderr); return 2
    cmd, path = argv[0], argv[1]
    if cmd == "diff":
        import axon_diff  # noqa: E402  (shares this module's state: see sys.modules alias below)
        r = axon_diff.cli(argv[1:])
        emit(r); return 0 if r["ok"] else 1
    try:
        mod = load_file(path)
        src = mod.modules.get("", {}).get("src", "")
    except AxError as err:
        where = f" (in {err.d['file']})" if err.d.get("file") else ""
        emit({"summary": f"FAIL: cannot load module{where}: {err.d['message']}", "ok": False, "errors": [err.d]}); return 1
    CURRENT["mod"] = mod
    if getattr(mod, "surface", False):  # a function named like a builtin is `get__0` inside, but `get` to its author
        last = 3 if cmd == "run" else len(argv)
        argv = argv[:2] + [n + "__0" if n not in mod.fns and n + "__0" in mod.fns else n for n in argv[2:last]] + argv[last:]
    if cmd == "render": sys.stdout.write(undecorate(render(mod), mod)); return 0
    ck = Checker(mod); good = ck.check()
    hs = Hasher(mod)
    if cmd == "rust":
        if ck.errors: emit({"ok": False, "errors": ck.errors,
                            "message": "only modules that pass `check` can be transpiled"}); return 1
        if len(argv) < 3:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": "usage: rust FILE OUTDIR"}]}); return 1
        import axon_rust  # noqa: E402  (shares this module's state: see sys.modules alias below)
        try: emit(axon_rust.transpile(mod, argv[2])); return 0
        except AxError as err: emit({"ok": False, "errors": [err.d]}); return 1
    if cmd == "context":
        if len(argv) < 3 or argv[2] not in mod.fns:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": "usage: context FILE FN",
                                           "fix": suggest(argv[2] if len(argv) > 2 else "", mod.fns)}]}); return 1
        msrc = mod.modules.get(mod.fn_mod.get(argv[2], ""), {}).get("src", src)
        sys.stdout.write(context(mod, argv[2], msrc)); return 0
    if cmd == "impact":
        if len(argv) >= 3:
            if argv[2] not in mod.fns:
                emit({"ok": False, "errors": [{"code": "E_USAGE", "message": "usage: impact FILE [FN]",
                                               "fix": suggest(argv[2], mod.fns)}]}); return 1
            msrc = mod.modules.get(mod.fn_mod.get(argv[2], ""), {}).get("src", src)
            sys.stdout.write(impact(mod, argv[2], msrc)); return 0
        sys.stdout.write(impact_overview(mod)); return 0
    if cmd == "verify":
        names = [a for a in argv[2:] if not a.startswith("--")]
        bad = [n for n in names if n not in mod.fns]
        if bad:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": f"unknown function '{bad[0]}'",
                                           "fix": suggest(bad[0], mod.fns)}]}); return 1
        r = verify(mod, path, names or None)
        emit(r); return 0 if r["ok"] else 1
    if cmd == "prove":
        if ck.errors: emit({"ok": False, "errors": ck.errors}); return 1
        names = [a for a in argv[2:] if not a.startswith("--")]
        bad = [n for n in names if n not in mod.fns]
        if bad:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": f"unknown function '{bad[0]}'",
                                           "fix": suggest(bad[0], mod.fns)}]}); return 1
        r = prove(mod, names or list(mod.fns))
        emit(r); return 0 if r["ok"] else 1
    if cmd == "evidence":
        import axon_evidence  # noqa: E402
        names = [n for n in argv[2:] if n != "--full"]
        bad = [n for n in names if n not in mod.fns]
        if bad:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": f"unknown function '{bad[0]}'",
                                           "fix": suggest(bad[0], mod.fns)}]}); return 1
        r = axon_evidence.evidence(mod, names, "--full" in argv)
        emit(r); return 0 if r["ok"] else 1
    if cmd == "mutate":
        if ck.errors: emit({"ok": False, "errors": ck.errors}); return 1
        names = [a for a in argv[2:] if a != "--full"] or list(mod.fns)
        if any(w["code"] == "W_HOLE" for w in ck.warnings):
            emit({"ok": False, "errors": [{"code": "E_HOLE", "message": "a module with holes cannot be mutation-tested",
                                           "fix": "fill the holes first (`check` lists them)"}]}); return 1
        bad = [n for n in names if n not in mod.fns]
        if bad: emit({"ok": False, "errors": [{"code": "E_USAGE", "message": f"unknown function '{bad[0]}'",
                                               "fix": suggest(bad[0], mod.fns)}]}); return 1
        res = mutation_test(mod, names)
        tested = [r for r in res if "mutants" in r]
        tot = sum(r["mutants"] for r in tested); kil = sum(r["killed"] for r in tested)
        surv = [f"{r['fn']} ({r['survived']})" for r in tested if r["survived"]]
        partial = any("warning" in r for r in res)
        if "--full" not in argv: res = [r for r in res if r.get("survived") or "warning" in r]
        emit({"summary": (f"mutation score {round(kil / tot, 2) if tot else 1.0} ({kil}/{tot} killed)" if tot else "NOTHING TESTED: `mutate` found nothing here that it can change")
                         + (f"; survivors in {', '.join(surv)}" if surv else "; no survivors" if tot else "")
                         + ("; PARTIAL (time budget reached)" if partial else ""),
              "ok": all(r["survived"] == 0 for r in tested), "score": round(kil / tot, 2) if tot else 1.0,
              "mutants": tot, "killed": kil, "functions": res})
        return 0
    if cmd == "hash":
        by = {}
        for n in mod.fns: by.setdefault(hs.h(n), []).append(n)
        emit({"hashes": {n: hs.h(n) for n in mod.fns},
              "duplicates": [v for v in by.values() if len(v) > 1]}); return 0
    if cmd == "check":
        nh = sum(w["code"] == "W_HOLE" for w in ck.warnings)
        emit(with_assumptions({
            "summary": f"{'OK' if not ck.errors else 'FAIL'}: {len(ck.errors)} errors, {len(ck.warnings)} warnings, "
                       f"{len(good)}/{len(mod.fns)} functions check" + (f", {nh} hole(s) to fill" if nh else ""),
            "ok": not ck.errors, "errors": ck.errors,
            "warnings": ck.warnings, "functions": {n: hs.h(n) for n in sorted(good)}}, mod))
        return 0 if not ck.errors else 1
    if cmd == "test":
        names = [a for a in argv[2:] if a != "--full"]
        bad = [n for n in names if n not in mod.fns]
        if bad:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": f"unknown function '{bad[0]}'",
                                           "fix": suggest(bad[0], mod.fns)}]}); return 1
        from axon_model import report
        res = {"errors": ck.errors, "warnings": ck.warnings, "unit_tests": [], "properties": []}
        bad_test_paths = {e.get("path") for e in ck.errors}
        broken = set(mod.fns) - good

        for name, e, code in mod.tests:
            if f"test:{name}" in bad_test_paths: continue
            b = reaches_broken(mod, broken, [n for k, n in refs(e, set()) if k == "fn" and n in mod.fns])
            if b:
                res["unit_tests"].append({"test": name, "status": "skipped",
                                          "reason": f"calls '{b}', which has errors (see errors)"}); continue
            res["unit_tests"].append(run_unit_test(mod, name, e, code))
        called = {m for f, g in mod.fns.items() for k, m in fn_refs(g) if k == "fn" and m != f}
        for n in mod.fns:
            if names and n not in names:
                continue
            f = mod.fns[n]
            if n in good and n in called and not f.contracts():
                res["properties"].append({"fn": n, "status": "skipped",
                                          "reason": "helper without contracts: tested through its callers"})
                continue
            if n in good:
                b = reaches_broken(mod, broken, [n])
                if b:  # running it would only show the same error again, as a crash (v0.99)
                    res["properties"].append({"fn": n, "status": "skipped", "reason": f"calls '{b}', which has errors (see errors)"}); continue
                p = prop_test(mod, mod.fns[n])
                if "warning" in p: res["warnings"].append(p.pop("warning"))
                res["properties"].append(p)
        nh = sum(w["code"] == "W_HOLE" for w in ck.warnings)
        res["ok"] = (not ck.errors and not nh and all(t["status"] == "passed" for t in res["unit_tests"])
                     and all(p["status"] != "counterexample" for p in res["properties"]))
        ut, pr = res["unit_tests"], res["properties"]
        cex = [p["fn"] for p in pr if p["status"] == "counterexample"]
        summary = (f"{verdict(res['ok'], ck.errors, ut, pr)}: {len(ck.errors)} errors, "
                   f"{sum(t['status'] == 'passed' for t in ut if 'model' not in t)}/{sum('model' not in t for t in ut)} unit tests passed, "
                   + (f"{sum(t['status'] == 'passed' for t in ut if 'model' in t)}/{sum('model' in t for t in ut)} models hold, " if any("model" in t for t in ut) else "") +
                   f"{sum(p['status'] == 'passed' for p in pr)}/{len(pr)} functions property-tested"
                   + (f", counterexamples in {', '.join(cex)}" if cex else "")
                   + (f", {len(res['warnings'])} warnings" if res["warnings"] else "")
                   + (f", {nh} hole(s) to fill" if nh else ""))
        if "--full" not in argv:  # compact: only what needs attention
            res = {"ok": res["ok"], "errors": res["errors"], "warnings": res["warnings"],
                   "failed_tests": [{**t, "path": f"test:{t['test']}"} for t in ut if t["status"] not in ("passed", "skipped")] +
                                   [t for t in ut if t["status"] == "skipped"],
                   "counterexamples": [p for p in pr if p["status"] == "counterexample"],
                   "models": [report(t) for t in ut if t.get("model") and t["status"] == "passed"],  # always shown: whether it was every state
                   "incomplete": [p for p in pr if p["status"] == "incomplete"]}
            res = {k: v for k, v in res.items() if v or k == "ok"}
        emit(with_assumptions({"summary": summary, **res}, mod)); return 0 if res["ok"] else 1
    if cmd == "run":
        if ck.errors: emit({"ok": False, "errors": ck.errors}); return 1
        if len(argv) < 3 or argv[2] not in mod.fns:
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message": "name a function to run",
                                           "fix": suggest(argv[2] if len(argv) > 2 else "", mod.fns)}]}); return 1
        import axon_world
        fn = mod.fns[argv[2]]
        rest, opts = [], {"--allow": None, "--record": None, "--replay": None}
        todo = argv[3:]
        while todo:
            x = todo.pop(0)
            if x in opts and todo: opts[x] = todo.pop(0)
            else: rest.append(x)
        allow = {x for x in (opts["--allow"] or "").split(",") if x}
        if allow - {"fs", "net"} or any(x in opts for x in rest) or (opts["--record"] and opts["--replay"]):
            emit({"ok": False, "errors": [{"code": "E_USAGE", "message":
                                           "usage: run FILE FN [ARG...] [--allow fs,net] [--record FILE | --replay FILE]"}]}); return 1
        world, about = None, {}
        try:
            world = axon_world.Replay(opts["--replay"]) if opts["--replay"] else axon_world.Real(allow)
            if opts["--record"]: world = axon_world.Recorder(world); about = {"trace": opts["--record"]}
            def tuples(x):  # `(tuple 1 2)`, as a result shows it (v0.107), and `(Ok 1)` (v0.111)
                if not isinstance(x, list): return x
                if x[:1] in (["Ok"], ["Err"]) and x[0] not in CTORS: return [Sym(x[0] + "__0"), *map(tuples, x[1:])]
                return [Sym(f"Tuple__{len(x) - 1}") if x[:1] == ["tuple"] and "tuple" not in mod.fns else x[0], *map(tuples, x[1:])] if x else x
            exprs = [tuples(parse(a)[0]) for a in rest]
            if len(exprs) != len(fn.params):
                raise AxError("E_ARITY", f"'{fn.name}' takes {len(fn.params)} argument(s)", "<cli>")
            for i, (x, (pn, pt)) in enumerate(zip(exprs, fn.params)):
                t, _ = ck.tc(x, {}, f"<cli>/{i}"); ck.want(t, pt, f"<cli>/{i}", f"argument '{pn}'")
            it = Interp(mod, world=world)
            r = it.call(fn.name, [it.ev(x, {}, "<cli>") for x in exprs])
            world.end()
            emit({"ok": True, "result": vshow(r), "type": tstr(fn.ret), **about}); return 0
        except AxFail as f:
            emit({"ok": False, "failed": vshow(f.value), **about}); return 1
        except AxError as err:
            emit({"ok": False, "errors": [err.d], **about}); return 1
        finally:  # also after an error: that is the run worth replaying
            if about: world.save(opts["--record"], fn=argv[2], input=rest)
    print(usage, file=sys.stderr); return 2


def explain_failure(mod, e, name):
    """For a failed test, show which conjunct failed and, for `a == b`, both values."""
    import axon_world
    trace, outside = getattr(mod, "traces", {}).get(name), name in getattr(mod, "world_tests", ())
    fresh = lambda: Interp(mod, world=axon_world.Replay(trace) if trace else axon_world.Calm())

    def walk(x):
        if isinstance(x, list) and x and x[0] == "and":
            if outside: return None  # an earlier part changed the world the later ones see
            for c in x[1:]:
                r = walk(c)
                if r: return r
            return None
        try: ok = fresh().ev(x, {}, f"test:{name}")
        except (AxError, AxFail): return None
        if ok: return None
        out = {"failing": src_of(x)}
        if isinstance(x, list) and len(x) == 3 and x[0] == "=":
            try:
                it = fresh()
                out["got"] = vshow(it.ev(x[1], {}, f"test:{name}"))
                out["expected"] = vshow(it.ev(x[2], {}, f"test:{name}"))
            except (AxError, AxFail): pass
        return out
    return walk(e) or {}


def safe_main(argv):
    """Never end in a Python traceback: unexpected failures become a JSON E_INTERNAL diagnostic."""
    try:
        return main(argv)
    except AxError as err:
        emit({"summary": f"FAIL: {err.d['message']}", "ok": False, "errors": [err.d]}); return 1
    except RecursionError:
        emit({"summary": "FAIL: recursion too deep", "ok": False,
              "errors": [{"code": "E_DEPTH", "message": "recursion too deep in the tool or the program"}]}); return 1
    except Exception as ex:
        emit({"summary": f"FAIL: internal error: {type(ex).__name__}: {ex}", "ok": False,
              "errors": [{"code": "E_INTERNAL", "message": f"{type(ex).__name__}: {ex}",
                          "fix": "this is a bug in the Axon tools, not in your program"}]}); return 1


if __name__ == "__main__":
    # When run as a script this module is `__main__`; make `import axon` (used by the Rust
    # backend) return this same module instead of a second copy with separate state.
    sys.modules.setdefault("axon", sys.modules[__name__])
    sys.exit(safe_main(sys.argv[1:]))
