"""Axon surface syntax (.axs): a familiar, Rust/Python-like notation that translates to core Axon.

The core language (S-expressions) stays the canonical, hashed, verified form; this module only parses
surface text and translates it. Mutable-looking code is translated to immutable core constructs:
`var` + assignment become fresh bindings (SSA), `while`/`for` become the verified `loop` form (with
the termination measure inferred), and `return` inside a loop becomes an exit flag.
"""
import re
from axon import Sym, Str, AxError, U64, RESERVED as CORE_RESERVED, u64_literal, FAILS, LIB, WORLD, RESULT, OK, ERR

LIB_NAMES = LIB | set(WORLD)
KEYWORDS = {"fn", "let", "var", "if", "else", "while", "for", "in", "return", "break", "continue", "match", "type",
            "test", "requires",
            "ensures", "invariant", "decreases", "domain", "effects", "doc", "true", "false", "forall", "exists",
            "module"}
OPS = ["??", "..=", "..", "==", "!=", "<=", ">=", "&&", "||", "->", "=>", "+=", "-=", "*=", "/=", "%=", ",", "::", ":", ";", "(", ")", "[", "]",
       "{", "}", "|", "&", "^", "~", ".", "+", "-", "*", "/", "%", "<", ">", "=", "!", "?"]
CONTINUE_AFTER = {"+", "-", "*", "/", "%", "==", "!=", "<", "<=", ">", ">=", "&&", "||", "=", "+=", "-=", "*=", "/=", "%=", ",",
                  "(", "[", "{", "->", "=>", ":", ".", "|", "..", "..=", "&", "^"}
ESC = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}

# v0.106: what models write from habit (the mistakes that were found in their programs, and their relatives). What has one clear meaning is accepted with a
# warning; for the rest the error says what to write.
SAME_TYPE = {"i64": "Int", "f64": "Float", "bool": "Bool", "boolean": "Bool", "String": "Str", "str": "Str", "string": "Str", "Vec": "List"}
WRONG_TYPE = {**dict.fromkeys(("i32", "u32", "i16", "u16", "i8", "u8", "i128", "usize", "isize", "int", "integer", "long", "number", "Integer", "Number"), "use Int: 64 bits, and an overflow is an error"),
              "u64": "use Int, or U64 if the arithmetic has to wrap around", "u128": "use Int, or U64 if the arithmetic has to wrap around", "f32": "use Float", "float": "use Float", "double": "use Float", "Double": "use Float",
              "char": "use Str: a character is a Str of length 1, `s.code()` is its number", "Char": "use Str: a character is a Str of length 1, `s.code()` is its number",
              "void": "use Unit, or leave the result out", "Array": "use List<T>", "list": "use List<T>", "array": "use List<T>", "Box": "write T alone: a type may contain itself",
              "Tuple": "write the types in parentheses: `(Int, Str)`", "tuple": "write the types in parentheses: `(Int, Str)`",
              **dict.fromkeys(("HashMap", "BTreeMap", "Map", "Dict", "dict"), "there are no maps: use List<Entry> with `type Entry { key: Str, value: Int }`"),
              **dict.fromkeys(("HashSet", "BTreeSet", "Set"), "there are no sets: use a List and `xs.contains(x)`")}
NO_MAP = "there are no maps: use a list of records, `[Entry(key: \"a\", value: 1)]` with `type Entry { key: Str, value: Int }`"
MACROS = {"format": "build it with +: `\"n = \" + to_str(n)`", "println": "write `print(x)`, and `effects io` in the head", "print": "write `print(x)`, and `effects io` in the head", "vec": "write `[a, b]`",
          "panic": "write `fail(\"message\")`, and `effects fail` in the head", "assert": "write it as `requires`, `ensures` or a `test`", "assert_eq": "write `test name: f(1) == 2`",
          "unreachable": "write `fail(\"message\")`, and `effects fail` in the head", "todo": "write `??`", "unimplemented": "write `??`", "matches": "write `match x { A => true, _ => false }`"}
PATHS = {"Vec::new": "write `[]`", "String::new": "write `\"\"`", "String::from": "write the string alone", "Vec::with_capacity": "write `[]`"}
FOUND = {"in": "write `xs.contains(x)`", "is": "write `==`", "then": "write `if c { a } else { b }`", ":": "a block is written `{ ... }`",
         "=>": "`=>` stands after a pattern in a `match`; \"if a then b\" is `!a || b`", "implies": "\"a implies b\" is `!a || b`",
         **dict.fromkeys(("step", "by"), "`for` counts in ones: `for k in 0..n { let i = k * 2 ... }`, or use `while`")}
ITEMS = {"machine": "write `model name { init [...]  next f  always p }`", "enum": "write `type E = A | B(value: Int)`", "impl": "write functions: `fn f(p: P)`; `p.f()` calls it", "trait": "there are no traits: pass a function, `f: Fn(Int) -> Int`", "class": "write `type P { a: Int }` and functions",
         "use": "write `import name`", "mod": "write `module name`", "from": "write `import name`", **dict.fromkeys(("const", "static", "let", "var"), "write a function without parameters: `fn limit() -> Int { 5 }`"),
         **dict.fromkeys(("def", "func", "function", "async"), "write `fn name(x: Int) -> Int { ... }`")}
WORDS = {"True": "write `true`", "False": "write `false`", "null": "write `None`", "nil": "write `None`, or `[]`"}

MODEL_CLAUSES = ("init", "next", "always", "reaches", "ends", "limit")

LEADING = ("&&", "||", "==", "!=", "<=", ">=", "+", "%")  # v0.97: rustfmt puts these first on the next line
LINES = {}  # id(core node) -> surface line, for diagnostics
MARKED = []  # the nodes LINES refers to (ids stay unique while they are alive)
PARENT = {0: None}  # source block id -> enclosing block id (0 = the root, enclosing everything)
DECL = {}  # (kind, name, line) -> source block id of the declaration


def encloses(a, b):
    """True if source block a is b or encloses it."""
    while b is not None:
        if b == a: return True
        b = PARENT.get(b)
    return False
ITEM_LINES = {}  # "fn:NAME" / "test:NAME" / "type:NAME" -> line
NOTES = []  # warnings about accepted but non-standard spellings (`let mut`)
DIGITS = "0123456789"
DIFFERENT = "the alternatives of a pattern must bind the same variables"
CAPITALS = set()  # names that patterns of this module use as constructors without fields
INTERNAL = set()  # names of generated loop flags and counters: never shown as "in scope"
ERRS = []  # every parse error raised in the current translate(), for one-pass multi-error reporting


def err(msg, line, fix=None, code="E_SYNTAX"):
    e = AxError(code, msg, f"line:{line}", fix=fix)
    e.d["line"] = line
    ERRS.append(e)
    return e


def _i64_lit(v, line):
    """Integer literals are 64-bit signed in every backend (ToDo P0-2): reject at the point the
    sign is known, so `-9223372036854775808` (i64::MIN) stays representable. Float and u64
    literals pass through untouched."""
    if not isinstance(v, int) or isinstance(v, U64):
        return v
    if not -(2**63) <= v <= 2**63 - 1:
        raise err(f"integer literal {v} does not fit in i64 (Int is 64-bit signed)", line,
                  fix="for unsigned 64-bit (wrapping) arithmetic use the U64 type and a u64 literal, "
                      "e.g. 0xcbf29ce484222325u64")
    return v


# ------------------------------------------------------------------ lexer

_U64_DEC = re.compile(r"\d[\d_]*u64(?![A-Za-z0-9_])")


ITEM_START = re.compile(r"(pub\s+)?(fn|type|test|import|module)\s+\w")


def lex(src):
    toks, i, line, depth = [], 0, 1, 0
    while i < len(src):
        c = src[i]
        if c == "\n":
            if ITEM_START.match(src, i + 1) and toks and toks[-1][0] != "NL" and (depth or toks[-1][1] in CONTINUE_AFTER):  # v0.106: a bracket is not closed
                depth = 0; toks.append(("NL", "\n", line))
            if depth == 0 and toks and toks[-1][0] != "NL" and not (toks[-1][0] == "OP" and toks[-1][1] in CONTINUE_AFTER):
                j = i + 1
                while j < len(src) and src[j] in " \t\r": j += 1
                # a line that starts with `.` or an operator that cannot start a statement continues the previous one
                if (not src.startswith(".", j) or src.startswith("..", j)) and not src.startswith(LEADING, j):
                    toks.append(("NL", "\n", line))
            line += 1; i += 1
        elif c in " \t\r": i += 1
        elif src.startswith("//", i):
            while i < len(src) and src[i] != "\n": i += 1
        elif c == "#":  # v0.106: `#[derive(Debug)]` and Python comments
            j = src.find("\n", i); j = len(src) if j < 0 else j
            if src.startswith("#[", i): note("W_RUST_SYNTAX", line, "an attribute `#[...]` was left out: it has no meaning here", "remove it")
            else: note("W_RUST_SYNTAX", line, "`# ...` was read as a comment", "write `// ...`")
            i = j
        elif c in "\"'":
            j, buf = i + 1, []
            while j < len(src) and src[j] != c:
                if src[j] == "\n": raise err("unterminated string", line)
                if src[j] == "\\":
                    j += 1
                    if j >= len(src) or src[j] not in ESC:
                        raise err(f"unknown escape '\\{src[j] if j < len(src) else ''}'", line,
                                  fix="escapes: \\n \\t \\r \\\\ \\\" \\' \\0")
                    buf.append(ESC[src[j]])
                else: buf.append(src[j])
                j += 1
            if j >= len(src): raise err("unterminated string", line)
            s = "".join(buf)
            if c == "'" and len(s) != 1:
                raise err(f"a character literal holds exactly one character, got {s!r}", line,
                          fix='use "..." for strings')
            toks.append(("STR", s, line)); i = j + 1
        elif c in DIGITS and toks and toks[-1][:2] == ("OP", "."):  # v0.107: `p.0`, and `p.0.1` is no Float
            j = i
            while j < len(src) and src[j] in DIGITS: j += 1
            toks.append(("NUM", int(src[i:j]), line)); i = j
        elif c in DIGITS:
            u64_at = lambda j: src.startswith("u64", j) and not (j + 3 < len(src) and (src[j + 3].isalnum() or src[j + 3] == "_"))
            if src.startswith("0x", i) or src.startswith("0X", i):
                j = i + 2
                while j < len(src) and (src[j] in "0123456789abcdefABCDEF" or src[j] == "_"): j += 1
                if not src[i + 2:j].strip("_"): raise err("a hexadecimal number needs digits", line, fix="write 0x1f")
                if u64_at(j):
                    toks.append(("NUM", u64_literal(src[i:j], line, "E_SYNTAX"), line)); i = j + 3
                else:
                    toks.append(("NUM", int(src[i:j].replace("_", ""), 16), line)); i = j
            elif (m := _U64_DEC.match(src, i)):
                toks.append(("NUM", u64_literal(m.group(0)[:-3], line, "E_SYNTAX"), line)); i += len(m.group(0))
            else:
                j = i
                while j < len(src) and (src[j] in DIGITS or src[j] == "_"): j += 1
                is_float = False
                if j < len(src) and src[j] == "." and j + 1 < len(src) and src[j + 1] in DIGITS:
                    is_float = True
                    j += 1
                    while j < len(src) and (src[j] in DIGITS or src[j] == "_"): j += 1
                if j < len(src) and src[j] in "eE":
                    k = j + 1
                    if k < len(src) and src[k] in "+-": k += 1
                    if k < len(src) and src[k] in DIGITS:
                        is_float = True
                        j = k
                        while j < len(src) and src[j] in DIGITS: j += 1
                val = src[i:j].replace("_", "")
                if is_float and float(val) in (float("inf"), float("-inf")):
                    raise err(f"float literal {src[i:j]} is out of range (beyond ±1.8e308)", line,
                              fix="use a finite literal")
                toks.append(("NUM", float(val) if is_float else int(val), line)); i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < len(src) and (src[j].isalnum() or src[j] == "_"): j += 1
            w = src[i:j]
            if not w.isidentifier(): raise err(f"'{w}' cannot be a name", line, fix="use letters, digits and `_`")
            if "__" in w: raise err(f"identifier '{w}': '__' is reserved for generated names", line)
            toks.append(("KW" if w in KEYWORDS else "ID", w, line)); i = j
        else:
            for op in OPS:
                if src.startswith(op, i):
                    if op in "([": depth += 1
                    elif op in ")]": depth = max(0, depth - 1)
                    toks.append(("OP", op, line)); i += len(op); break
            else:
                raise err(f"unexpected character {c!r}", line)
    toks.append(("NL", "\n", line)); toks.append(("EOF", "", line))
    return toks


# ------------------------------------------------------------------ parser (produces a small surface AST)

class Whole(Exception): pass


class Lost(AxError):
    """A block runs into the next item: a `}` is missing (v0.106)."""


class Parser:
    def __init__(self, src):
        self.t, self.p, self.stack, self.nblk = lex(src), 0, [0], 0
        self.margin = {i for i, x in enumerate(src.split("\n"), 1) if ITEM_START.match(x)}  # v0.106: lines where an item starts at the left margin
        self.before = 0  # number of errors before the current item
        self.bar = None  # v0.109: the token `|` that ends the invariant of a constructor, so it is no operator
        self.muts = None  # v0.107: the variables with `mut` in the pattern of a `let`
        self.imported = set()  # ToDo R6: module names imported so far (nullary qualified ctors)
        self.hoisted, self.noted, self.impls = [], set(), 0  # v0.106: functions declared in functions; notes given; open `impl` blocks
        self.types = {self.t[i + 1][1] for i, t in enumerate(self.t[:-1]) if t[1] in ("type", "struct", "enum")}
        for i, t in enumerate(self.t[:-3]):  # and type parameters
            if t[1] in ("type", "fn") and self.t[i + 2][1] == "<":
                j = i + 3
                while self.t[j][1] not in (">", "(", "{") and self.t[j][0] != "EOF": self.types.add(self.t[j][1]); j += 1
        self.ctors = {"Some", "None"}  # v0.106: the constructors that this module declares; those of another module are written `module.Name`
        for i, t in enumerate(self.t):
            if t[:2] not in (("KW", "type"), ("ID", "type")): continue
            j = i + 1
            while self.t[j][0] not in ("NL", "EOF") and self.t[j][1] not in ("=", "{"): j += 1
            if self.t[j][1] == "{": self.ctors.add(self.t[i + 1][1])
            while self.t[j][1] in ("=", "|"):
                j += 1
                while self.t[j][0] == "NL" or self.t[j][1] == "|": j += 1
                if self.t[j][0] != "ID": break
                self.ctors.add(self.t[j][1]); j += 1; depth = 0
                while self.t[j][0] != "EOF" and (depth or self.t[j][1] == "("): depth += {"(": 1, ")": -1}.get(self.t[j][1], 0) if self.t[j][0] == "OP" else 0; j += 1
                while self.t[j][1] == "invariant" or self.t[j][0] == "NL" and self.t[j + 1][1] == "invariant": j = self.rule_end(j + 1)  # v0.109
                while self.t[j][0] == "NL" and self.t[j + 1][1] == "|": j += 1
        # v0.111: Result<T, E> with Ok(v) and Err(e) is builtin, unless the module declares one of these names itself
        self.result = {} if self.types & {"Result"} or self.ctors & {"Ok", "Err"} else {"Result": RESULT, "Ok": OK, "Err": ERR}
        if self.result: self.ctors |= {"Ok", "Err"}
        CAPITALS.clear()
        self.nmatch = 0  # v0.106: values that a `match` looks at, so far
        self.assumes, self.nholes = [], 0  # v0.94: `assume "..."` of the current item; holes so far

    def rule_end(self, j):
        """The index of the token that ends the invariant of a type which contains the token j: `|` before the next constructor, or the end of the line (v0.109)."""
        depth = 0
        while self.t[j][0] != "EOF" and (depth > 0 or self.t[j][0] != "NL" and self.t[j][1] != "|"):
            if self.t[j][0] == "OP": depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(self.t[j][1], 0)
            j += 1
        return j

    def rules(self, ctor):
        """`invariant EXPR`, any number of times, after a record or a constructor (v0.109): [(constructor, expression, line)]."""
        out = []
        while self.at("invariant") or self.peek()[0] == "NL" and self.at("invariant", 1):
            self.nl(); ln = self.line(); self.eat("invariant"); self.bar = self.rule_end(self.p)
            out.append((ctor, self.expr(), ln)); self.bar = None
        if self.peek()[:2] == ("ID", "where"): raise err("a rule about the values of a type is called `invariant`", self.line(), fix="write `invariant` instead of `where`")
        return out

    def open_scope(self):
        self.nblk += 1
        PARENT[self.nblk] = self.stack[-1]
        self.stack.append(self.nblk)
        return self.nblk

    def close_scope(self): self.stack.pop()

    def decl(self, kind, name, ln, blk=None): DECL.setdefault((kind, name, ln), self.stack[-1] if blk is None else blk)

    def peek(self, k=0): return self.t[self.p + k]
    def line(self): return self.peek()[2]
    def at(self, v, k=0): return self.peek(k)[1] == v and self.peek(k)[0] in ("OP", "KW")

    def eat(self, v=None, kind=None):
        tk = self.peek()
        if (v is not None and (tk[1] != v or tk[0] not in ("OP", "KW"))) or (kind and tk[0] != kind):
            want = repr(v) if v else kind.lower()
            got = "end of line" if tk[0] == "NL" else repr(tk[1]) if tk[0] != "EOF" else "end of file"
            raise err(f"expected {want}, found {got}", tk[2], fix="a variable needs a value: `var n = 0`" if v == "=" and tk[0] == "NL" else self.hint(v))
        self.p += 1
        return tk

    def lost(self, e=None):
        """The error for a block that has not ended where the next item starts, or None. It is said once, and only if nothing else is wrong in the item:
        the rest of the file used to be read as statements, with an error on every line."""
        if isinstance(e, Lost): return e
        end = self.peek()[0] == "EOF"
        if not (end and len(ERRS) > self.before or self.peek()[2] in self.margin and self.t[self.p - 1][0] == "NL"): return None
        if e is not None and ERRS and ERRS[-1] is e: ERRS.pop()  # it is about the next item, not about the mistake
        line = self.t[self.p - 2][2] if self.p > 1 else self.line()
        new = Lost("E_SYNTAX", f"a '}}' is missing: what starts on line {self.first} does not end before line {self.line()}", f"line:{line}", fix="every `{` needs a `}`")
        new.d["line"] = line
        if len(ERRS) == self.before: ERRS.append(new)
        return new

    def hint(self, want=None):
        """What to write instead of the token that does not fit here (v0.106); None if there is nothing to say."""
        kind, text, _ = self.peek()
        if kind not in ("ID", "KW", "OP"): return None
        if text == ":" and want != "{": return None
        return FOUND.get(text)

    def habit(self, ln, message, fix):
        """Something from another language whose meaning is clear: it is accepted, with one warning for each kind."""
        if message not in self.noted: self.noted.add(message); note("W_RUST_SYNTAX", ln, message, fix)

    def path(self, name, ln):
        """`Color::Red` is `Red`: constructors need no type in front (v0.106)."""
        self.eat("::"); member = self.eat(kind="ID")[1]
        if (name in self.types or name == "Option" or name in self.result) and member[:1].isupper():
            self.habit(ln, f"`{name}::{member}` was read as `{member}`", "write constructors without their type")
            return member
        raise err(f"'{name}::{member}' has no meaning here", ln, fix=PATHS.get(f"{name}::{member}") or f"a function of a module is called with a dot: `{name}.{member}(...)`")

    def nl(self):
        while self.peek()[0] == "NL" or self.at(";"): self.p += 1

    def end_stmt(self):
        if self.at("}") or self.peek()[0] == "EOF": return
        if self.t[self.p - 1][1] == "}" and self.t[self.p - 1][0] == "OP": self.nl(); return  # `if c { ... } next`
        if self.peek()[0] != "NL" and not self.at(";"):
            raise err(f"unexpected {self.peek()[1]!r} (one statement per line, or separate with ';')", self.line(), fix=self.hint("{" if self.t[self.p - 1][1] == "else" else None))
        self.nl()

    def at_assume(self):
        """`assume "text"` (v0.94); `assume` is an ordinary name everywhere else."""
        return self.peek()[:2] == ("ID", "assume") and self.peek(1)[0] == "STR"

    def assume(self):
        self.eat()
        text = self.eat(kind="STR")[1]
        if text not in self.assumes: self.assumes.append(text)

    # ---- tuples (v0.107)
    def tuple(self, first, more, ln):
        """The name of the builtin type and the parts, after the first of them and before a comma: (a, b)."""
        parts = [first]
        while self.at(","):
            self.eat()
            if self.at(")"): break
            parts.append(more())
        self.eat(")")
        if len(parts) == 1: raise err("a tuple has at least two values", ln, fix="leave out the comma")
        if len(parts) > 12: raise err("a tuple has at most 12 values", ln, fix="declare a record, whose fields have names")
        return f"Tuple__{len(parts)}", parts

    def unpacked(self, pat, val, ln, kind="let"):
        """The variables of a pattern that always matches, as statements that read them out of `val`."""
        if pat[0] == "wild": return []
        if pat[0] == "var":
            self.decl(kind, pat[1], ln); return [(kind, pat[1], None, val, ln)]
        return [st for i, p in enumerate(pat[2]) for st in self.unpacked(p, ("field", val, f"_{i}", ln), ln, kind)]

    def destructure(self, pat, ty, val, ln, kind):
        """let (a, b) = e"""
        if is_tuple(val) and pat[0] == "ctor" and len(val[2]) == len(pat[2]) and (ty is None or len(ty) == len(val[2]) + 1):  # no tuple is needed; all values come before the names
            out, reads = [], []
            for i, (p, (_, v)) in enumerate(zip(pat[2], val[2])):
                t_ = ty[i + 1] if ty else None
                if v[0] in ("num", "str", "bool", "unit") or v == ("list", [], v[-1]):
                    if p[0] == "var": self.decl(kind, p[1], ln); reads.append((kind, p[1], t_, v, ln)); continue
                t = self.tmp(); out.append(("let", t, t_, v, ln)); reads += self.unpacked(p, ("name", t, ln), ln, kind)
            return ("seq", out + reads, ln)
        t = self.tmp()
        return ("seq", [("let", t, ty or shape(pat), val, ln), *self.unpacked(pat, ("name", t, ln), ln, kind)], ln)

    def parts_of(self, pat, name, ln):
        """The variables of a pattern for the variable `name` of a loop or lambda."""
        t = self.tmp()  # with the type (?, ?), so the checker compares how many values there are
        return [("let", t, shape(pat), ("name", name, ln), ln), *self.unpacked(pat, ("name", t, ln), ln)]

    def assign_all(self, targets, val, ln):
        """(a, b) = (b, a + b): all values are computed before the first variable changes."""
        def shape_of(e): return [Sym(e[1]), *[shape_of(x) for _, x in e[2]]] if is_tuple(e) else None
        def to(e, v):
            if is_tuple(e): return [st for i, (_, x) in enumerate(e[2]) for st in to(x, ("field", v, f"_{i}", ln))]
            if e[0] == "name": return [] if e[1] == "_" else [("assign", e[1], v, ln)]
            if e[0] == "index" and e[1][0] == "name": return [("iassign", e[1][1], e[2], v, ln)]
            raise err("can only assign to a variable or an element xs[i] of a variable", ln)
        out, after_ = [], []
        parts = list(zip([x for _, x in targets[2]], [v for _, v in val[2]])) if is_tuple(val) and len(val[2]) == len(targets[2]) else [(targets, val)]
        for e, v in parts:
            t = self.tmp(); out.append(("let", t, full(shape_of(e)), v, ln)); after_ += to(e, ("name", t, ln))
        return ("seq", out + after_, ln)

    def one_or_several(self, val, pat, rows, ln):
        """`if let (Some(a), Some(b)) = (x, y)` looks at two values and makes no tuple."""
        if is_tuple(val) and pat[0] == "ctor" and pat[1] == val[1]:
            n = len(val[2])
            return self.compile([v for _, v in val[2]], [(pat[2] if p == [pat] else p * n, *rest) for p, *rest in rows], ln, quiet=True)
        return self.compile([val], rows, ln, quiet=True)

    # ---- items
    def program(self):
        items = []
        self.nl()
        while self.peek()[0] != "EOF":
            if self.at("}") and (self.impls or ERRS): self.impls = max(0, self.impls - 1); self.eat(); self.nl(); continue  # what is left of an item with a mistake
            self.before, self.first = len(ERRS), self.line()
            try:
                items.append(self.item()); self.nl()
            except AxError as e:
                if self.lost(e) and self.peek()[0] != "EOF": continue
                # skip to the next top-level item, so every item gets a chance to report its error
                while True:
                    if self.peek()[0] == "EOF": return items + self.hoisted
                    if self.peek()[0] == "NL" or self.at(";"):
                        nxt = self.peek(1)
                        if nxt[0] == "EOF" or (nxt[0] in ("OP", "KW") and nxt[1] in
                                               ("module", "type", "fn", "test")) \
                                or (nxt[0] == "ID" and nxt[1] in ("import", "pub", *ITEMS)) \
                                or (nxt[:2] == ("ID", "assume") and self.peek(2)[0] == "STR"):
                            self.p += 1
                            break
                    self.p += 1
        return items + self.hoisted

    def item(self):
        ln = self.line()
        if self.at("module"): self.eat(); return ("module", self.eat(kind="ID")[1], ln)
        if self.peek()[0] == "ID" and self.peek()[1] == "import":
            self.eat()
            name = self.eat(kind="ID")[1]
            while self.at("."): self.eat(); name += "." + self.eat(kind="ID")[1]
            self.nl()
            self.imported.add(name)  # ToDo R6: the postfix uses it for nullary qualified ctors
            return ("import", name, ln)
        if self.at_assume():
            self.eat(); return ("assume", self.eat(kind="STR")[1], ln)
        if self.peek()[:2] == ("ID", "pub") and self.t[self.p + 1][1] in ("type", "struct", "enum", "const"):
            self.p += 1  # v0.97: types can always be imported; `pub type` is what Rust writers add
        if self.at("type") or self.peek()[:2] == ("ID", "struct") and self.peek(1)[0] == "ID": return self.type_decl()
        if self.at("fn") or (self.peek()[0] == "ID" and self.peek()[1] == "pub"):
            return self.fn_decl()
        if self.at("test"):
            self.eat(); name = self.eat(kind="ID")[1]
            code = trace = None
            if self.peek()[:2] == ("ID", "replay") and self.peek(1)[0] == "STR":  # v0.96, contextual like `fails`
                self.eat(); trace = self.eat(kind="STR")[1]
            # ToDo R8: `test name fails E_OVERFLOW: expr`; `fails` is contextual (R15): only here,
            # between the test name and an error code, is it a keyword
            if self.peek()[0] == "ID" and self.peek()[1] == "fails" and self.peek(1)[0] == "ID":
                self.eat(); code = self.eat(kind="ID")[1]
                if code not in FAILS:
                    raise err(f"unknown expected-failure code '{code}'", ln,
                              fix="allowed codes: " + ", ".join(FAILS), code="E_FORM")
            if self.at("{"):
                self.assumes = []
                return ("test", name, self.block(), ln, code, trace)
            self.eat(":"); return ("test", name, put([], ("expr", self.expr(), ln)), ln, code, trace)
        if self.peek()[:2] == ("ID", "model") and self.peek(1)[0] == "ID": return self.model_decl()
        if self.peek()[:2] == ("ID", "impl"): self.impls += 1
        raise err(f"expected fn, type, test or module, found {self.peek()[1]!r}", ln, fix=ITEMS.get(self.peek()[1]) or self.hint())

    def model_decl(self):
        """`model name { init [...]  next f  always p  reaches p  ends p  limit n }` (v0.112): a test that looks at every state. `model` is a word like any other elsewhere."""
        ln = self.line(); self.eat(); name = self.eat(kind="ID")[1]
        self.nl(); self.eat("{"); self.assumes = []
        kinds, exprs = [], []
        while True:
            while self.at(";") or self.peek()[0] == "NL": self.p += 1
            if self.at("}"): self.eat(); break
            t, at = self.peek(), self.line()
            if t[0] == "EOF": raise err(f"the model '{name}' has no closing `}}`", ln)
            k = {"invariant": "always", "ensures": "always", "step": "next", "action": "next", "eventually": "reaches"}.get(t[1], t[1])
            if t[1] not in MODEL_CLAUSES:
                raise err(f"a model has the clauses {', '.join(MODEL_CLAUSES)}, one per line; found {t[1]!r}", at, fix=f"{k} ..." if k in MODEL_CLAUSES else None)
            self.p += 1
            if self.at(":"): self.eat()
            kinds.append(k); exprs.append(self.expr())
            if not (self.at(";") or self.at("}") or self.peek()[0] in ("NL", "EOF")): raise err(f"one clause per line, found {self.peek()[1]!r}", self.line())
        return ("test", name, put([], ("expr", ("model", kinds, exprs, ln), ln)), ln, None, None)

    def capital(self, what, name, ln):
        if not name[:1].isupper():
            big = re.sub(r"_+(.)", lambda m: m[1].upper(), name.strip("_")); big = big[:1].upper() + big[1:]
            raise err(f"the name of a {what} starts with a capital letter, not '{name}'", ln, code="E_FORM", fix=f"write `{big}`" if big[:1].isupper() else None)

    def type_decl(self):
        struct = self.eat()[1] == "struct"; ln = self.t[self.p - 1][2]
        name = self.eat(kind="ID")[1]; self.capital("type", name, ln)
        if struct: self.habit(ln, "`struct` was read as `type`", f"write `type {name} {{ ... }}`")
        tparams = []
        if self.at("<"):  # v0.66: type Tree<T> = ...
            self.eat("<")
            while not self.at(">"):
                tparams.append(self.eat(kind="ID")[1])
                if self.at(","): self.eat(",")
            self.eat(">")
        if self.at("{"):  # record
            self.eat("{"); self.nl()
            fields = self.fields("}")
            self.eat("}")
            return ("type", name, [(name, fields)], ln, tparams, self.rules(name))
        self.eat("=")
        if self.at("{"):  # v0.106: type P = { a: Int }
            self.habit(ln, "`type P = { ... }` was read as `type P { ... }`", f"write `type {name} {{ ... }}`")
            self.eat("{"); self.nl(); fields = self.fields("}"); self.eat("}")
            return ("type", name, [(name, fields)], ln, tparams, self.rules(name))
        ctors, rules = [], []
        if self.at("|"): self.eat()
        while True:
            self.nl()
            cln = self.line()
            if self.at("("): raise err("a type has no second name", cln, fix="write the tuple type where it is needed, `fn f(p: (Int, Str))`, or declare a record: `type P { a: Int, b: Str }`")
            c = self.eat(kind="ID")[1]; self.capital("constructor", c, cln)
            fields = []
            if self.at("("): self.eat("("); fields = self.fields(")"); self.eat(")")
            ctors.append((c, fields)); rules += self.rules(c)
            if self.peek()[0] == "NL" and self.at("|", 1): self.p += 1  # v0.106: `| B` on the next line
            if not self.at("|"): break
            self.eat("|")
        return ("type", name, ctors, ln, tparams, rules)

    def fields(self, close):
        out = []
        while not self.at(close):
            if self.peek()[:2] == ("ID", "pub") and self.peek(1)[0] == "ID": self.eat()
            if self.at("invariant"): raise err("an invariant stands after the fields", self.line(), fix="close the fields first: `type P { a: Int, b: Int } invariant a <= b`")
            n = self.eat(kind="ID")
            if not self.at(":") and close == ")": raise err("a field needs a name", n[2], fix=f"write `value: {n[1]}`")
            self.eat(":"); out.append((n[1], self.typ()))
            self.nl()
            if self.at(","): self.eat(","); self.nl()
        return out

    def typ(self):
        ln = self.line()
        if self.at("(") and self.at(")", 1):
            self.eat(); self.eat(); self.habit(ln, "the type `()` was read as `Unit`", "write `Unit`, or leave out `-> ()`"); return Sym("Unit")
        if self.at("("):
            self.eat(); t = self.typ()
            if not self.at(","): self.eat(")"); return t
            name, parts = self.tuple(t, self.typ, ln); return [Sym(name), *parts]
        if self.at("&"):
            self.eat()
            if self.peek()[:2] == ("ID", "mut"): raise err("there are no mutable references", ln, fix="take the value and return the new one; the caller writes `xs = f(xs)`")
            self.habit(ln, "`&` was left out of a type: there are no references", "write the type alone"); return self.typ()
        if self.at("["):
            self.eat(); t = self.typ(); self.eat("]"); self.habit(ln, "the type `[T]` was read as `List<T>`", "write `List<T>`"); return [Sym("List"), t]
        name = self.eat(kind="ID")[1]
        if name in self.result: name = self.result[name]
        if name in SAME_TYPE and name not in self.types:
            self.habit(ln, f"the type `{name}` was read as `{SAME_TYPE[name]}`", f"write `{SAME_TYPE[name]}`"); name = SAME_TYPE[name]
        if name == "Fn" and self.at("("):  # ToDo P1-4 part 2: Fn(Int, Int) -> Int
            self.eat("(")
            ps = []
            while not self.at(")"):
                ps.append(self.typ())
                if self.at(","): self.eat(",")
            self.eat(")"); self.eat("->")
            return [Sym("Fn"), ps, self.typ()]
        while self.at("."): self.eat(); name += "." + self.eat(kind="ID")[1]
        if self.at("<"):  # generic application: List<Int>, Option<T>, lists.Tree<Int> (v0.66)
            self.eat("<")
            args = []
            while not self.at(">"):
                args.append(self.typ())
                if self.at(","): self.eat(",")
            self.eat(">")
            return [Sym(name)] + args
        return Sym(name)

    def fn_decl(self):
        pub = self.peek()[0] == "ID" and self.peek()[1] == "pub"
        if pub: self.eat()
        ln = self.eat("fn")[2]
        self.assumes = []
        name = self.eat(kind="ID")[1]
        tparams = []
        if self.at("<"):
            self.eat("<")
            while not self.at(">"):
                tp = self.eat(kind="ID")[1]
                if self.at(":"):  # ToDo P1-4 part 3: fn f<T: Ord + Show>
                    self.eat(":"); cons = [self.eat(kind="ID")[1]]
                    while self.at("+"): self.eat("+"); cons.append(self.eat(kind="ID")[1])
                    tp = (tp, cons)
                tparams.append(tp)
                if self.at(","): self.eat(",")
            self.eat(">")
        self.eat("(")
        params = []
        while not self.at(")"):
            if self.at("("): raise err("a parameter has one name", ln, fix="take the tuple apart in the body: `fn f(p: (Int, Str)) { let (a, b) = p ... }`")
            pn = self.eat(kind="ID")[1]
            if not self.at(":") and pn in ("mut", "self"):
                raise err("a parameter cannot change" if pn == "mut" else "there are no methods", ln, fix="copy it first: `var ys = xs`" if pn == "mut" else
                          "give the parameter a name and a type: `fn f(p: P)`; `p.f()` calls it")
            self.eat(":"); params.append((pn, self.typ()))
            if self.at(","): self.eat(",")
        self.eat(")")
        ret = Sym("Unit")
        if self.at(":"): self.habit(ln, "`fn f(...): T` was read as `fn f(...) -> T`", "write `->` before the type of the result"); self.eat(); ret = self.typ()
        elif self.at("->"): self.eat("->"); ret = self.typ()
        clauses = {"requires": [], "ensures": [], "fails": [], "effects": [], "domain": [], "doc": None}
        self.nl()
        while not self.at("{"):
            kw = self.peek()
            if self.at("requires") or self.at("ensures"):
                self.eat(); clauses[kw[1]].append(self.expr())
            elif self.peek()[:2] == ("ID", "fails"):  # v0.111, contextual like the `fails` of a test
                self.eat()
                if not self.at("if"): raise err("`fails` needs a condition", kw[2], fix="write `fails if n < 0`; what the function fails with stands in `effects fail`")
                self.eat(); clauses["fails"].append(self.expr())
            elif self.at("effects"):
                self.eat()
                while self.peek()[0] == "ID":
                    eff_name = self.eat()[1]
                    if eff_name == "fail" and self.peek()[0] == "ID" and not (self.peek()[1] == "fails" and self.at("if", 1)):
                        clauses["effects"].append([S("fail"), self.typ()])
                    else:
                        clauses["effects"].append(eff_name)
                    if self.at(","): self.eat(",")
                    if self.peek()[:2] == ("ID", "fails") and self.at("if", 1): break
            elif self.at("domain"):
                self.eat(); pn = self.eat(kind="ID")[1]; self.eat("in")
                lo = self.signed_int(); self.eat(".."); hi = self.signed_int()
                clauses["domain"].append((pn, lo, hi))
            elif self.at_assume(): self.assume()
            elif self.at("doc"):
                self.eat(); clauses["doc"] = self.eat(kind="STR")[1]
            else:
                raise err(f"expected requires/ensures/fails if/effects/domain/assume/doc or '{{', found {kw[1]!r}", kw[2], fix=self.hint())
            self.nl()
        clauses["pub"] = pub
        body = self.block()
        clauses["assumes"] = self.assumes
        return ("fn", name, params, ret, clauses, body, ln, tparams)

    def signed_int(self):
        neg = self.at("-")
        if neg: self.eat("-")
        v = self.eat(kind="NUM")[1]
        return _i64_lit(-v if neg else v, self.line())

    # ---- statements
    def block(self, decls=()):
        """Parse { ... } as a new scope; `decls` are (kind, name, line) declared at the top of that scope."""
        if self.peek()[0] == "NL" and self.at("{", 1): self.p += 1  # v0.106: the brace on a line of its own
        self.eat("{"); self.nl()
        b = self.open_scope()
        for d in decls: self.decl(*d)
        stmts = []
        while not self.at("}"):
            if self.lost(): raise self.lost()
            if self.peek()[0] == "EOF":
                raise err("expected '}', found end of file", self.line())
            start = self.p
            try:
                if self.at_assume(): self.assume()  # hoisted to the function: it has no runtime effect
                else: put(stmts, self.stmt())
                self.end_stmt()
            except AxError as e:
                if self.lost(e): raise self.lost(e)
                # skip to the next statement, so every statement gets a chance to report its error
                # (v0.106: also past the braces that this statement has opened; their rest used to be read as statements, with errors that nobody made)
                depth = sum((t[1] == "{") - (t[1] == "}") for t in self.t[start:self.p] if t[0] == "OP")
                while self.peek()[0] != "EOF" and (depth > 0 or self.peek()[0] != "NL" and not self.at("}") and not self.at(";")):
                    depth += self.at("{") - self.at("}"); self.p += 1
                    if self.lost(): raise self.lost()
                    if self.peek()[0] == "NL" and (self.at("else", 1) or self.peek(1)[:2] == ("ID", "elif")): self.p += 1  # a branch of the same statement
                if self.peek()[0] == "EOF" or self.at("}"):
                    break
                self.nl()
        for st in stmts[:-1]:
            if st[0] == "expr" and st[1][0] == "try": note("W_FAILURE_IGNORED", st[-1], "nothing reads whether this call failed", "look at it: `match try f(x) { Ok(_) => ..., Err(e) => ... }`; or leave out `try`, then the failure goes to the caller")
        self.eat("}")
        self.close_scope()
        return stmts

    def stmt(self):
        ln = self.line()
        if self.at("let") or self.at("var"):
            kind = self.eat()[1]
            if self.at("(") or kind == "let" and self.peek()[0] == "ID" and self.peek()[1][:1].isupper() and (self.peek(1)[1] not in ("=", ":") or self.peek()[1] in self.ctors):
                # v0.106: let Some(x) = e else { return ... }; but `let MAX = 5` is a variable. v0.107: let (a, b) = e
                self.muts = set(); pat = self.pattern(); muts, self.muts = self.muts, None; ty = None
                if self.at(":"): self.eat(); ty = self.typ()
                self.eat("="); val = self.expr()
                if irrefutable(pat) and pat[0] == "ctor":
                    if self.at("else"): raise err("this pattern always matches", ln, fix="leave out the `else`")
                    st = self.destructure(pat, ty, val, ln, kind)
                    if muts:
                        for x in muts: self.decl("var", x, ln)
                        st = ("seq", [("var", *x[1:]) if x[0] == "let" and x[1] in muts else x for x in st[1]], ln)
                    return st
                if pat[0] in ("wild", "var"):  # let (a) = 1
                    self.decl(kind, name := pat[1] if len(pat) > 1 else "_", ln); return (kind, name, ty, val, ln)
                if muts or kind == "var": raise err("the variables of a pattern that may not match cannot change", ln, fix="copy the value: `var y = x`")
                if ty is not None: val = ("typed", ty, val, ln)
                for x in bound(pat, []): self.decl("arm", x, ln); self.decl("let", x, ln)
                if not self.at("else"):
                    raise err("this pattern may not match", ln, code="E_NONEXHAUSTIVE", fix="add what to do then: `let Some(x) = e else { return ... }`, or use `match`")
                self.eat(); other = self.block()
                if not terminates(other) and not (other and other[-1][0] == "expr" and other[-1][1][:2] == ("call", "fail")):
                    raise err("the `else` of this `let` must leave the block", ln, code="E_FORM", fix="end it with return, break, continue or fail(...)")
                return ("letelse", self.one_or_several(val, pat, [([pat], None, [], ln), ([WILD], None, other, ln)], ln), ln)
            name = self.eat(kind="ID")[1]
            if kind == "let" and name == "mut" and self.peek()[0] == "ID":  # v0.94: the Rust habit
                kind, name = "var", self.eat()[1]
                note("W_RUST_SYNTAX", ln, f"`let mut {name}` was read as `var {name}`", f"write `var {name} = ...`")
            ty = None
            if self.at(":"): self.eat(":"); ty = self.typ()
            self.eat("=")
            self.decl(kind, name, ln)
            return (kind, name, ty, self.expr(), ln)
        if self.at("fn") and self.peek(1)[0] == "ID":  # v0.106: a function that is declared where it is used
            keep = self.assumes; f = self.fn_decl(); self.assumes = keep
            f[4]["inner"] = True; self.hoisted.append(f)
            self.habit(ln, "a function inside a function was moved out of it", "declare it at the top level")
            return None
        if self.at("break") or self.at("continue"):
            return (self.eat()[1], ln)
        if self.at("return"):
            self.eat()
            if self.at("}") or self.peek()[0] == "NL": return ("return", ("unit", ln), ln)
            return ("return", self.expr(), ln)
        if self.at("while"):
            if self.at("let", 1): raise err("there is no `while let`", ln, fix="write `while xs.len() > 0 { let x = xs.last(); xs = xs.pop(); ... }`")
            self.eat(); cond = self.expr()
            inv, dec = [], None
            self.nl()
            while self.at("invariant") or self.at("decreases"):
                if self.eat()[1] == "invariant": inv.append(self.expr())
                else: dec = self.expr()
                self.nl()
            return ("while", cond, inv, dec, self.block(), ln)
        if self.at("for"):
            self.eat()
            pat = None
            if self.at("("):  # v0.107: for (a, b) in pairs
                pat = self.pattern(); var = self.tmp()
                if not irrefutable(pat): raise err("this pattern may not match", ln, code="E_NONEXHAUSTIVE", fix="give the element a name, `for x in xs`, and use `if let` or `match` in the loop")
                if pat[0] != "ctor": pat, var = None, pat[1] if pat[0] == "var" else "_"
            else: var = self.eat(kind="ID")[1]
            self.eat("in")
            a = self.expr(); count = None
            if pat is not None and a[0] == "mcall" and a[2] == "enumerate" and not a[3] and not any(t[1] == "fn" and self.t[i + 1][1] == "enumerate" for i, t in enumerate(self.t[:-1])):
                xs = a[1][1] if a[1][0] == "mcall" and a[1][2] in ("iter", "into_iter") and not a[1][3] else a[1]
                if len(pat[2]) != 2 or pat[2][0][0] == "ctor": raise err("`enumerate()` gives two values: the index and the element", ln, fix="write `for (i, x) in xs.enumerate() { ... }`")
                count = self.tmp(); t = ("name", count, ln); before = ("let", count, None, xs, ln)
                if pat[2][0][0] == "var": var = pat[2][0][1]
                a, b, get = ("num", 0, ln), ("call", Builtin("len"), [(None, t)], ln), ("index", t, ("name", var, ln), ln)
            b = None
            if count: b = ("call", Builtin("len"), [(None, t)], ln)
            elif self.at(".."): self.eat(".."); b = self.expr()
            elif self.at("..="): self.eat("..="); b = after(self.expr(), ln)  # v0.106
            inv = []
            self.nl()
            while self.at("invariant"): self.eat(); inv.append(self.expr()); self.nl()
            if pat is None: return ("for", var, a, b, inv, self.block(decls=[("for", var, ln)]), ln)
            body = self.block(decls=[("for", var, ln)] + [("let", x, ln) for x in bound(pat, [])])
            if count is None: return ("for", var, a, b, inv, self.parts_of(pat, var, ln) + body, ln)
            x = self.tmp() if pat[2][1][0] == "ctor" else None
            first = [("let", x, None, get, ln), *self.parts_of(pat[2][1], x, ln)] if x else self.unpacked(pat[2][1], get, ln)
            return ("seq", [before, ("for", var, a, b, inv, first + body, ln)], ln)
        e = self.expr()
        if any(self.at(op) for op in ("=", "+=", "-=", "*=", "/=", "%=")):
            op = self.eat()[1]
            rhs = self.expr(); before = []
            if is_tuple(e):
                if op != "=": raise err(f"`{op}` changes one variable", ln, fix="write a statement for each of them")
                return self.assign_all(e, rhs, ln)
            if op != "=" and rhs[0] in ("if", "match", "block"):  # v0.106: `n += match m { 2 => 28, _ => return 0 }`
                t = self.tmp(); before = [("let", t, None, rhs, ln)]; rhs = ("name", t, ln)
            if op != "=": rhs = ("bin", op[0], e, rhs, ln)
            if before and (e[0] == "name" or e[0] == "index" and e[1][0] == "name"):
                return ("seq", [*before, ("assign", e[1], rhs, ln) if e[0] == "name" else ("iassign", e[1][1], e[2], rhs, ln)], ln)
            if e[0] == "name": return ("assign", e[1], rhs, ln)
            if e[0] == "index" and e[1][0] == "name":
                return ("iassign", e[1][1], e[2], rhs, ln)
            raise err("can only assign to a variable or an element xs[i] of a variable", ln, fix="build the new value: `p = P(a: p.a + 1, b: p.b)`, or `xs[i] = P(...)` for an element of a list" if e[0] == "field" else None)
        if e[0] == "mcall" and e[2] in ("push", "pop") and e[1][0] == "name":  # xs.push(v) as a statement
            return ("assign", e[1][1], ("call", Method(e[2]), [(None, e[1])] + e[3], ln), ln)
        return ("expr", e, ln)

    # ---- expressions
    def expr(self):
        if self.at("forall") or self.at("exists"):
            ln = self.line(); q = self.eat()[1]; v = self.eat(kind="ID")[1]; self.eat("in")
            a = self.binary(0)
            if self.at("..="): self.eat(); b = after(self.binary(0), ln)
            else: self.eat(".."); b = self.binary(0)
            self.eat(":")
            self.open_scope(); self.decl("quant", v, ln)
            body = self.expr()
            self.close_scope()
            return ("quant", q, v, a, b, body, ln)
        return self.binary(0)

    # Rust/Python levels: bitwise ops bind looser than arithmetic and tighter than comparisons, so
    # `a + b & 255` is `(a + b) & 255` and `x & 1 == 0` is `(x & 1) == 0`.
    PREC = [("||",), ("&&",), ("==", "!=", "<", "<=", ">", ">="), ("|",), ("^",), ("&",), ("+", "-"), ("*", "/", "%")]

    def binary(self, lvl):
        if lvl == len(self.PREC): return self.unary()
        lhs = self.binary(lvl + 1)
        while self.peek()[0] == "OP" and self.peek()[1] in self.PREC[lvl] and self.p != self.bar or lvl < 2 and self.peek()[:2] == ("ID", ("or", "and")[lvl]):
            word = self.peek()[0] == "ID"
            op, ln = self.eat()[1], self.line()
            if word: self.habit(ln, f"`{op}` was read as `{self.PREC[lvl][0]}`", f"write `{self.PREC[lvl][0]}`"); op = self.PREC[lvl][0]
            rhs = self.binary(lvl + 1)
            if lvl == 2 and lhs[0] == "bin" and lhs[1] in self.PREC[2] and not isinstance(lhs[1], Paren):
                raise err(f"comparisons don't chain: write (a {lhs[1]} b) && (b {op} c)", ln)
            lhs = ("bin", op, lhs, rhs, ln)
        return lhs

    def unary(self):
        ln = self.line()
        if self.at("-"):
            self.eat()
            if self.peek()[0] == "NUM": return self.postfix(("num", _i64_lit(-self.eat()[1], ln), ln))
            return ("neg", self.unary(), ln)
        if self.at("!"): self.eat(); return ("not", self.unary(), ln)
        if self.at("&"):  # v0.106: `f(&xs)`; a value is never changed through a reference, so the value itself means the same
            self.eat()
            if self.peek()[:2] == ("ID", "mut"): raise err("there are no mutable references", ln, fix="pass the value and use the result: `xs = f(xs)`")
            self.habit(ln, "`&x` was read as `x`: there are no references", "write the value alone"); return self.unary()
        if self.at("~"): self.eat(); return ("bitnot", self.unary(), ln)
        if self.peek()[:2] == ("ID", "try") and (self.peek(1)[0] == "ID" or self.at("{", 1) and (self.t[self.p - 1][0] == "NL" or self.t[self.p - 1][1] in (";", "{", "=", "return", "=>", "(", ","))): return self.try_()
        return self.postfix(self.primary())

    def try_(self):
        """`try f(x)`: Ok(v), or Err(e) if f fails (v0.111)."""
        ln = self.eat()[2]; how = "`match try f(x) { Ok(v) => ..., Err(e) => ... }`"
        if self.at("{"): raise err("`try` takes one call, not a block", ln, fix=f"write {how}")
        if not self.result: raise err("`try` gives Ok(v) or Err(e), and this module has its own `Result`, `Ok` or `Err`", ln, code="E_DUPLICATE", fix="remove that type, if it means the same, or rename it")
        e = self.postfix(self.primary())
        if e[0] not in ("call", "mcall") or e[1] == "fail":
            raise err("`try` takes the call of a function that may fail", ln, fix="a wrong index is a mistake in the program: check it before, `if i < xs.len() { ... }`" if e[0] == "index" else f"write {how}")
        return ("try", e, ln)

    def args(self):
        self.eat("(")
        out = []
        while not self.at(")"):
            name = None
            if self.peek()[0] == "ID" and self.at(":", 1) and not self.at("::", 1):
                name = self.eat()[1]; self.eat(":")
            out.append((name, self.expr()))
            if self.at(","): self.eat(",")
        self.eat(")")
        return out

    def postfix(self, e):
        while True:
            ln = self.line()
            if self.at("."):
                self.eat()
                if self.peek()[0] == "NUM": e = ("field", e, f"_{self.eat()[1]}", ln); continue  # v0.107: p.0
                m = self.eat(kind="ID")[1]
                if self.at("("):
                    e = ("mcall", e, m, self.args(), ln)
                elif e[0] == "name" and e[1] in self.imported and m[:1].isupper():
                    e = ("call", f"{e[1]}.{m}", [], ln)  # ToDo R6: a nullary qualified ctor
                else:
                    e = ("field", e, m, ln)
            elif self.at("["):
                self.eat("[")
                i = ("num", 0, ln) if self.at("..") or self.at("..=") else self.expr()
                if self.at("..") or self.at("..="): e = self.slice(e, i, ln)  # v0.106
                else: e = ("index", e, i, ln)
                self.eat("]")
            elif self.at("("):  # ToDo P1-4 part 2: calling a computed function value, f(1)(2)
                e = ("callv", e, self.args(), ln)
            elif self.at("?"):
                passes_on = self.peek(1)[0] in ("NL", "EOF") or self.peek(1)[1] in (";", ")", ",", "}", ".", "]", "+", "*", "/")
                raise err("there is no operator `?`", ln, fix="an error goes to the caller by itself: write `f(x)`, and `effects fail` in the head of this function. For an Option: `let Some(x) = o else { return None }`; for a Result: `let Ok(x) = r else { ... }`"
                          if passes_on else "write `if c { a } else { b }`")
            elif self.peek()[:2] == ("ID", "as") and self.peek(1)[0] == "ID":
                to = self.peek(1)[1]
                raise err("there is no `as`", ln, fix="write `to_float(x)`" if to in ("f64", "f32", "Float") else "write `to_u64(x)`" if to in ("u64", "U64") else
                          "leave it out: every integer is an Int. A U64 needs `to_int(x)`" if to in SAME_TYPE or to in WRONG_TYPE or to == "Int" else "convert with a function: `to_float`, `to_u64`, `to_int`, `to_str`")
            else:
                return e

    def tmp(self):
        """A name for a value that a `match` or a slice needs more than once."""
        self.nmatch += 1
        INTERNAL.add(f"match_t{self.nmatch}x")
        return f"match_t{self.nmatch}x"

    def slice(self, e, lo, ln):
        """xs[a..b], xs[a..=b], xs[a..], xs[..b]: xs.slice(a, b)."""
        upto = self.eat()[1]
        call = lambda e, hi: ("call", Builtin("slice"), [(None, e), (None, lo), (None, hi)], ln)
        if not self.at("]"): hi = self.expr(); return call(e, after(hi, ln) if upto == "..=" else hi)
        size = lambda e: ("call", Builtin("len"), [(None, e)], ln)
        if e[0] == "name": return call(e, size(e))
        t = self.tmp(); return ("block", [("let", t, None, e, ln), ("expr", call(("name", t, ln), size(("name", t, ln))), ln)], ln)

    # ---- patterns of `match` (v0.106)
    def literal(self):
        """A number, string or truth value in a pattern; None where there is none."""
        tk = self.peek(); ln = tk[2]
        if self.at("-") and self.peek(1)[0] == "NUM": self.eat(); return ("num", _i64_lit(-self.eat()[1], ln), ln)
        if tk[0] == "NUM": self.eat(); return ("num", _i64_lit(tk[1], ln), ln)
        if tk[0] == "STR": self.eat(); return ("str", tk[1], ln)
        if self.at("true") or self.at("false"): self.eat(); return ("bool", tk[1] == "true", ln)
        return None

    def pattern(self):
        """("wild",) | ("var", x) | ("test", [(lo, hi, inclusive)...]) | ("ctor", C, [pattern...]) | ("or", [pattern...]); a literal is a range of one value."""
        ln = self.line()
        if self.at("|"): self.eat()
        alts = [self.pattern1()]
        while self.at("|"): self.eat(); alts.append(self.pattern1())
        if any(sorted(bound(p, [])) != sorted(bound(alts[0], [])) for p in alts):
            raise err(DIFFERENT, ln, code="E_FORM", fix="write a case for each of them")
        if len(alts) == 1: return alts[0]
        if any(p[0] != "test" for p in alts): return ("or", alts)
        tests = [t for p in alts for t in p[1]]
        return WILD if complete(tests) else ("test", tests)

    def pattern1(self):
        tk = self.peek(); ln = tk[2]
        lo = self.literal()
        if self.at("..") or self.at("..="):
            incl = self.eat()[1] == "..="; hi = self.literal()
            if lo is None and hi is None or incl and hi is None: raise err("a range in a pattern needs a number or a string", ln, fix="write 1..=9, 10.. or ..0")
            if lo and hi and (type(lo[1]) is not type(hi[1]) or lo[0] == "bool"): raise err("the ends of a range must have the same type", ln, code="E_TYPE")
            if lo and hi and not (lo[1] < hi[1] or incl and lo[1] == hi[1]): raise err("this range is empty", ln, code="E_REDUNDANT_CASE", fix="write the smaller end first; `a..b` leaves out b, `a..=b` includes it")
            return WILD if complete([(lo, hi, incl)]) else ("test", [(lo, hi, incl)])
        if lo is not None: return ("test", [(lo, lo, True)])
        if self.at("("):
            self.eat(); p = self.pattern()
            if self.at(","): return ("ctor", *self.tuple(p, self.pattern, ln))
            self.eat(")"); return p
        if self.at("["): raise err("Axon has no list patterns", ln, fix="match on `xs.len()` and read `xs[0]`")
        if self.at("&"): self.eat(); self.habit(ln, "`&x` was read as `x`: there are no references", "write the value alone"); return self.pattern1()
        if self.at("*"): raise err("there are no references", ln, fix="write `x` for `*x`")
        name = self.eat(kind="ID")[1]
        if name == "mut" and self.peek()[0] == "ID":  # v0.107: let (mut a, b) = ...
            if self.muts is None: raise err("the variables of a case cannot change", ln, fix="copy the value: `var y = x`")
            name = self.eat()[1]; self.muts.add(name)
            self.habit(ln, "`mut` in a pattern was read as `var`", "write `var (a, b) = ...`, or `var x = a` for one of them"); return ("var", name)
        if self.at("::"): name = self.path(name, ln)
        if name == "_": return WILD
        if name in ("Ok", "Err"): name = self.result.get(name, name)
        if self.at("."): self.eat(); name = f"{name}.{self.eat(kind='ID')[1]}"  # ToDo R6: a qualified pattern ctor: `mod.Ctor(x) => ...`
        elif not name[:1].isupper():
            if self.at("("): raise err(f"'{name}' is no constructor: they start with a capital letter", ln)
            return ("var", name)
        subs = []
        if self.at("{"): raise err("a pattern lists the fields in their order, without names", ln, fix=f"write {name}(a, b)")
        if self.at("("):
            self.eat("(")
            while not self.at(")"):
                if self.peek()[0] == "ID" and self.at(":", 1): raise err("a pattern lists the fields in their order, without names", ln, fix=f"write {name}(a, b)")
                subs.append(self.pattern()); c = subs[-1]
                if c[0] == "ctor" and not c[2] and c[1] in CAPITALS:
                    raise err(f"'{c[1]}' is not a constructor of this module", ln, code="E_TYPE", fix=_suggest(c[1], list(self.ctors)) or "start the name of a variable with a small letter")
                if self.at(","): self.eat(",")
            self.eat(")")
        if not subs and name not in self.ctors and "." not in name and "__" not in name: CAPITALS.add(name)
        return ("ctor", name, subs)

    def match(self):
        p, stack = self.p, list(self.stack)
        try: return self.match_(False)
        except Whole: self.p, self.stack = p, stack; return self.match_(True)

    def match_(self, whole):
        """`whole`: a case of `match (a, b) { p => ... }` names both values, so they have to be a tuple (v0.107)."""
        ln = self.eat("match")[2]
        values, several = [self.expr()] if whole else self.values(), False
        if len(values) > 1: several = True
        self.eat("{"); self.nl()
        rows, blocks = [], []
        while not self.at("}"):
            aln = self.line()
            others = []  # (A, _) | (_, A) => ...
            if several and self.at("("):
                while True:
                    self.eat("("); pats = [self.pattern()]
                    while self.at(","): self.eat(); pats.append(self.pattern())
                    self.eat(")")
                    if len(pats) != len(values): raise err(f"this `match` looks at {len(values)} values, the pattern has {len(pats)}", aln, code="E_ARITY")
                    others.append(pats)
                    if not self.at("|"): break
                    self.eat("|"); self.nl()
                pats = others.pop(0); same = lambda ps: {x for p in ps for x in bound(p, [])}
                if any(same(o) != same(pats) for o in others): raise err(DIFFERENT, aln, code="E_FORM", fix="write a case for each of them")
            else:
                pats = [self.pattern()]
                if several:
                    if pats[0][0] == "var": raise Whole()
                    if pats[0] != WILD: raise err(f"this `match` looks at {len(values)} values", aln, fix=f"write ({', '.join('_' * len(values))}) => ... or _ => ...")
                    pats = [WILD] * len(values)
            names = [x for p in pats for x in bound(p, [])]
            for x in names:
                if names.count(x) > 1: raise err(f"the pattern binds '{x}' twice", aln, code="E_SHADOW", fix="use two names and compare them in a guard: `(a, b) if a == b`")
            blocks.append(self.open_scope())
            for x in names: self.decl("arm", x, aln)
            guard = None
            if self.at("if"): self.eat(); guard = self.expr()
            self.eat("=>")
            body = self.block() if self.at("{") else put([], self.stmt())
            self.close_scope()
            rows.append((pats, guard, body, aln, *others))
            self.nl()
            if self.at(","): self.eat(","); self.nl()
        self.eat("}")
        one = [r[0][0] for r in rows]
        if not several and (not rows or any(p[0] == "ctor" for p in one)) and all(r[1] is None for r in rows) and all(
                p == WILD or p[0] == "ctor" and all(q[0] in ("var", "wild") for q in p[2]) for p in one):  # the core has this form
            return ("match", values[0], [("_", [], b, n) if p[0] == "wild" else (p[1], [q[1] if q[0] == "var" else "_" for q in p[2]], b, n)
                                         for ([p], _, b, n, *_) in rows], ln)
        for (pats, _, _, aln, *_), blk in zip(rows, blocks):
            for p in pats:
                for x in bound(p, []): self.decl("let", x, aln, blk)
        return self.compile(values, rows, ln)

    def values(self):
        """What a `match` looks at: `match e {`, or `match (a, b) {`, which makes no tuple of them."""
        depth, k, comma = 0, 0, False
        while self.at("("):
            t = self.peek(k)
            if t[0] == "EOF": break
            if t[0] == "OP" and t[1] in "([{": depth += 1
            if t[0] == "OP" and t[1] in ")]}": depth -= 1
            comma = comma or depth == 1 and t[:2] == ("OP", ",")
            k += 1
            if depth == 0: break
        if not comma or not self.at("{", k): return [self.expr()]
        self.eat("("); out = [self.expr()]
        while self.at(","):
            self.eat()
            if not self.at(")"): out.append(self.expr())
        self.eat(")")
        return out

    def compile(self, values, rows, ln, quiet=False):
        n, known_errors = self.nmatch, len(ERRS)
        try: return self.compile_(values, rows, ln, quiet)
        except AxError as e:
            if e.d["code"] != "E_NONEXHAUSTIVE": raise
        self.nmatch = n; del ERRS[known_errors:]
        return self.compile_(values, rows, ln, quiet, sharp=True)

    def compile_(self, values, rows, ln, quiet=False, sharp=False):
        """A `match` with any patterns, as the `if`s and simple `match`es that the core has. Rows are tried from top to bottom, the patterns of a row from left
        to right; a value is computed once and a row that nothing reaches is an error. `quiet`: no warning about the constructors that `_` stands for."""
        first, used, size, before, occs = rows[0][0], set(), [0, 0], [], []
        if all(p[0] in ("wild", "var") for p in first) and rows[0][1] is None:
            raise err("the first case always matches", rows[0][3], code="E_REDUNDANT_CASE", fix="remove the `match`, or put the special cases first")
        for i, v in enumerate(values):
            constant = named(v) and v[1].rpartition(".")[2][:1].isupper()  # `None` alone does not tell its type: a variable does
            if not constant and (v[0] in ("name", "num", "str", "bool") or len(values) == 1 and first[0][0] == "ctor" and not any(r[0][0][0] == "var" for r in rows)): occs.append(v)
            else:
                t = self.tmp(); before.append(("let", t, None, v, ln)); occs.append(("name", t, ln))

        def swap(row, col, new, binds=()): return (row[0][:col] + new + row[0][col + 1:], row[1] + list(binds), row[2])
        def flat(rows, col):  # an alternative with constructors becomes a row of its own
            for row in rows:
                p = row[0][col]
                if p[0] == "or":
                    for q in p[1]: yield from flat([swap(row, col, [q])], col)
                else: yield row

        class Many(Exception): pass
        def nodes(x): return 1 + sum(map(nodes, x)) if isinstance(x, (tuple, list)) else 0

        def go(occs, rows, inside=None, other=False):
            """The statements for `rows`. With `joined`, a row that only compares values is one condition; otherwise its first comparison splits the rows. The
            first way needs no copies of later rows, the second one knows more: that (true, _), (false, true), (false, false) are all there is. `other`: this is
            for the constructors without a case. There may be none, which only the loader knows: see `no_case`."""
            size[0] += 1
            if size[0] > 2000: raise Many()
            if not rows and other: return [("expr", ("call", "fail", [(None, ("nocase", inside or "", ln))], ln), ln)]
            if not rows:
                if joined: raise Many()
                raise err(*no_case(inside, ln), code="E_NONEXHAUSTIVE")
            pats, binds, n = rows[0]; _, guard, body, aln, *_ = arms[n]
            at = lambda e: (*e[:-1], aln)
            col = next((i for i, p in enumerate(pats) if p[0] not in ("wild", "var")), None)
            if col is None:
                used.add(n); size[1] += weight[n]
                lets = [("let", x, None, at(o), aln) for x, o in binds + [(p[1], o) for p, o in zip(pats, occs) if p[0] == "var"]]
                if guard is None: return lets + body
                return [("expr", ("if", ("block", lets + [("expr", guard, aln)], aln) if lets else guard, lets + body, go(occs, rows[1:], inside, other), aln), aln)]
            if joined and all(p[0] in ("wild", "var", "test") for p in pats):
                size[1] += weight[n]; test = None
                for p, o in zip(pats, occs):
                    if p[0] == "test": c = condition(p[1], at(o), aln); test = ("bin", "&&", test, c, aln) if test else c
                lets = [("let", x, None, at(o), aln) for x, o in binds + [(p[1], o) for p, o in zip(pats, occs) if p[0] == "var"]]
                if guard is not None: test = ("bin", "&&", test, ("block", lets + [("expr", guard, aln)], aln) if lets else guard, aln)
                rest = rows[1:]
                if guard is None and sum(p[0] == "test" for p in pats) == 1: rest = [x for x in (excluded(row, col, pats[col][1]) for row in rest) if x]
                return [("expr", ("if", test, lets + body, go(occs, rest, inside, other), aln), aln)]
            rows = list(flat(rows, col)); p, occ = rows[0][0][col], occs[col]
            if p[0] == "test":
                tests = p[1]
                yes = [swap(rows[0], col, [WILD])] + [x for x in (known(row, col, tests, sharp) for row in rows[1:]) if x]
                no = [x for x in (excluded(row, col, tests) for row in rows[1:]) if x]
                return [("expr", ("if", condition(tests, at(occ), aln), go(occs, yes, inside, other), go(occs, no, inside, other), aln), aln)]
            cases, seen = [], []
            for row in rows:
                q = row[0][col]
                if q[0] == "test": raise err("the cases of this `match` have different types: a constructor and a literal", arms[row[2]][3], code="E_TYPE")
                if q[0] != "ctor" or q[1] in seen: continue
                seen.append(q[1]); here = []
                for row2 in rows:
                    p2 = row2[0][col]
                    if p2[0] == "ctor" and p2[1] == q[1]:
                        if len(p2[2]) != len(q[2]): raise err(f"'{q[1]}' has {len(q[2])} field(s) in one case and {len(p2[2])} in another", arms[row2[2]][3], code="E_ARITY")
                        here.append(swap(row2, col, p2[2]))
                    elif p2[0] in ("wild", "var"): here.append(swap(row2, col, [WILD] * len(q[2]), [(p2[1], occ)] if p2[0] == "var" else ()))
                end = next((i for i, h in enumerate(here) if arms[h[2]][1] is None and all(x[0] in ("wild", "var") for x in h[0])), len(here))
                here = here[:end + 1]; binders = []  # what follows a row that always matches is not reached here
                for i in range(col, col + len(q[2])):
                    ps = [h[0][i] for h in here]
                    if all(x == WILD for x in ps): binders.append("_")
                    elif len(here) == 1 and ps[0][0] == "var": binders.append(ps[0][1]); here = [swap(here[0], i, [WILD])]
                    else: binders.append(self.tmp())
                l2 = arms[row[2]][3]
                cases.append((q[1], binders, go(occs[:col] + [("name", b, l2) for b in binders] + occs[col + 1:], here, case_text(q[1], len(q[2])) if q[2] else inside, other), l2))
            rest = [swap(row, col, [], [(row[0][col][1], occ)] if row[0][col][0] == "var" else ()) for row in rows if row[0][col][0] in ("wild", "var")]
            whole_case = not inside and rest and all(p[0] in ("wild", "var") for p in rest[0][0])  # `_ => ...`; `A(x)` after `A(0)` hides nothing
            if rest: cases.append(("_?" if whole_case and not quiet else "_!", [], go(occs[:col] + occs[col + 1:], rest, inside, True), arms[rest[0][2]][3]))
            elif len(values) > 1 or inside or occs != whole:  # not the `match` as it is written: the error of the checker would list constructors without their place
                cases.append(("_!", [], go(occs, [], inside, True), aln))
            return [("expr", ("match", at(occ), cases, aln), aln)]

        arms = rows; whole = occs; weight = [nodes(r[2]) for r in rows]; start = [(list(p), [], n) for n, r in enumerate(rows) for p in (r[0], *r[4:])]; found = []
        for joined in (False, True):
            size[:] = [0, 0]
            try: found.append((size, go(occs, start))[::-1]); found[-1] = (size[1], joined, found[-1][0])
            except Many:
                if not joined: used.update(range(len(rows)))  # not all rows were looked at
        if not found: raise err("this `match` has too many combinations of cases", ln, code="E_FORM", fix="split it into two")
        out = min(found, key=lambda x: x[:2])[2]
        for n, r in enumerate(rows):
            if n not in used: raise err("this case can never match: the cases above it cover it", r[3], code="E_REDUNDANT_CASE", fix="remove it, or move it up")
        return ("block", before + out, ln) if before else out[0][1]

    def primary(self):
        tk = self.peek(); ln = tk[2]
        if tk[0] == "NUM": self.eat(); return ("num", _i64_lit(tk[1], ln), ln)
        if tk[0] == "STR": self.eat(); return ("str", tk[1], ln)
        if self.at("true") or self.at("false"): self.eat(); return ("bool", tk[1] == "true", ln)
        if tk[0] == "ID":
            self.eat(); name = tk[1]
            if self.at("::"): name = self.path(name, ln)
            if name in ("Ok", "Err"): name = self.result.get(name, name)
            if self.at("("): return ("call", name, self.args(), ln)
            if name[:1].isupper() and self.at("{") and self.peek(1)[0] == "ID" and (self.at(":", 2) or self.at(",", 2)):  # v0.106: P { a: 1 } and P { a, b }
                self.habit(ln, "`P { a: x }` was read as `P(a: x)`", f"write `{name}({self.peek(1)[1]}: ...)`")
                self.eat("{"); args = []
                while not self.at("}"):
                    if self.at(".."): raise err("there is no `..other` in a record", ln, fix="list every field")
                    n = self.eat(kind="ID")[1]
                    if self.at(":"): self.eat(":"); args.append((n, self.expr()))
                    else: args.append((n, ("name", n, ln)))
                    self.nl()
                    if self.at(","): self.eat(","); self.nl()
                self.eat("}"); return ("call", name, args, ln)
            if name in ("List", "Vec") and self.at("<"): raise err(f"'{name}' is a type", ln, fix="an empty list is `[]`: `var xs: List<Int> = []`")
            if self.at("!") and self.peek(1)[1] in ("(", "[", "{"): raise err(f"there is no macro `{name}!`", ln, fix=MACROS.get(name, "call a function: `f(x)`"))
            if name == "f" and self.peek()[0] == "STR" or name == "not" and self.peek()[0] in ("ID", "NUM", "STR", "KW") or name == "loop" and self.at("{"):
                raise err(f"there is no `{name}` here", ln, fix={"f": MACROS["format"], "not": "write `!(...)`", "loop": "write `while true { ... }`"}[name])
            return ("name", name, ln)
        if self.at("("):
            self.eat("(")
            if self.at(")"): self.eat(")"); return ("unit", ln)
            e = self.expr()
            if self.at(","):
                name, parts = self.tuple(e, self.expr, ln); return ("call", name, [(None, x) for x in parts], ln)
            if self.at("..") or self.at("..="):
                raise err("a range is no value: it belongs to `for`, to a slice or to a pattern", ln, fix="count up and compute the other number, `let i = n - 1 - k`, or use `while`")
            self.eat(")")
            if e[0] == "bin" and e[1] in self.PREC[2]: e = ("bin", Paren(e[1]), *e[2:])
            return e
        if self.at("??"):  # v0.94: a typed hole, `??` or `?? : T`
            self.eat(); ty = None
            if self.at(":"):
                self.eat(":"); ty = self.typ()
                end = self.t[self.p - 1]  # the lexer continues a line after `>`; after a type it ends there
                if end[1] == ">" and self.line() > end[2]: self.t.insert(self.p, ("NL", "\n", end[2]))
            self.nholes += 1
            return ("hole", ty, self.nholes, ln)
        if self.at("["):
            self.eat("["); items = []
            while not self.at("]"):
                items.append(self.expr())
                if self.at(","): self.eat(",")
            self.eat("]")
            return ("list", items, ln)
        if self.at("|"):
            self.eat("|"); ps = []
            opened = []
            while not self.at("|"):
                if self.at("("):  # v0.107: |(a, b)| a + b
                    pat = self.pattern1()  # not `pattern`: the `|` after it ends the parameters
                    if not irrefutable(pat): raise err("this pattern may not match", ln, code="E_NONEXHAUSTIVE", fix="give the parameter a name and use `match`")
                    pn_ = self.tmp(); opened.append((pat, pn_))
                else: pn_ = self.eat(kind="ID")[1]
                if self.at(":"):  # ToDo P1-4 part 2: a typed parameter |x: Int|
                    self.eat(":"); ps.append((pn_, self.typ()))
                else:
                    ps.append(pn_)
                if self.at(","): self.eat(",")
            self.eat("|")
            if self.at("->"): raise err("a lambda has no result type", ln, fix="leave out `-> T`; the type of the body is the type of the result")
            self.open_scope()
            for p_ in ps: self.decl("lambda", p_ if isinstance(p_, str) else p_[0], ln)
            opened = [st for pat, t in opened for st in self.parts_of(pat, t, ln)]
            body = self.block() if self.at("{") else put([], ("expr", self.expr(), ln))
            self.close_scope()
            return ("lambda", ps, opened + body, ln)
        if self.at("if"):
            self.eat(); pat = None
            if self.at("let"):  # v0.106: if let Some(x) = e { ... } else { ... }
                self.eat(); pat = self.pattern(); self.eat("="); c = self.expr()
                if irrefutable(pat): raise err("this pattern always matches", ln, fix="write `let` before the `if`")
                b_ = self.open_scope()
                for x in bound(pat, []): self.decl("arm", x, ln); self.decl("let", x, ln)
                a = self.block(); self.close_scope()
            else: c = self.expr(); a = self.block()
            b = None
            save = self.p
            self.nl()
            if self.peek()[:2] == ("ID", "elif") and self.peek(1)[1] not in ("=", "+=", "-=", "*=", "/=", "%=", ".", "["):  # v0.106
                self.habit(self.line(), "`elif` was read as `else if`", "write `else if`")
                self.t[self.p] = ("KW", "if", self.line()); b = put([], ("expr", self.primary(), self.line()))
            elif self.at("else"):
                self.eat()
                b = put([], ("expr", self.primary(), self.line())) if self.at("if") else self.block()
            else:
                self.p = save
            if pat is not None: return self.one_or_several(c, pat, [([pat], None, a, ln), ([WILD], None, b or [], ln)], ln)
            return ("if", c, a, b, ln)
        if self.at("match"): return self.match()
        what = "end of line" if tk[0] == "NL" else repr(tk[1])
        before = self.t[self.p - 1][1]
        raise err(f"expected an expression, found {what}", ln, fix=self.hint() or {
            "*": "there is no `**`: write `x * x`, or a function with a loop" if before == "*" else "there are no references: write `x` for `*x`",
            ">": "there is no `==>`: `a ==> b` is `!a || b`" if before == "==" else None,
            "+": "write `x += 1`" if before == "+" else None, "{": "name the type of the record: `P(a: x)`" if self.peek(1)[0] == "ID" and self.at(":", 2) else NO_MAP}.get(tk[1]) if tk[0] == "OP" else None)


# ------------------------------------------------------------------ translation to core

BINOP = {"+": "+", "-": "-", "*": "*", "/": "fdiv", "%": "rem", "==": "=", "<": "<", "<=": "<=", ">": ">",
         ">=": ">=", "&&": "and", "||": "or", "&": "&", "|": "|", "^": "^"}


WILD = ("wild",)


def is_tuple(e): return e[0] == "call" and type(e[1]) is str and e[1].startswith("Tuple__")


def irrefutable(p):
    """Does the pattern match every value? (v0.107: tuples of variables and `_`)"""
    return p[0] in ("wild", "var") or p[0] == "ctor" and p[1].startswith("Tuple__") and all(map(irrefutable, p[2]))


def full(ty): return ty and [Sym("?") if x is None else full(x) if isinstance(x, list) else x for x in ty]


def shape(p):
    """What a pattern says about the type: `(?, ?)` for (a, b)."""
    return [Sym(p[1]), *map(shape, p[2])] if p[0] == "ctor" else Sym("?")


def case_text(ctor, n):
    """`Some(_)`, `None`, `(_, _)`"""
    return ("" if ctor.startswith("Tuple__") else re.sub("__0$", "", ctor)) + (f"({', '.join('_' * n)})" if n else "")


def bound(p, out):
    """The variables of a pattern."""
    if p[0] == "var": out.append(p[1])
    elif p[0] == "or": bound(p[1][0], out)
    elif p[0] == "ctor":
        for q in p[2]: bound(q, out)
    return out


def no_case(inside, ln): return "this `match` has no case for " + ("the other values of " + inside if inside else "all other values"), ln, f"add the case `{inside} => ...`" if inside else "add a last case: `_ => ...`"


def complete(tests):
    """Do the ranges cover every value of their type?"""
    ends = [x for t in tests for x in t[:2] if x]; kind = type(ends[0][1])
    if any(type(x[1]) is not kind for x in ends): return False
    if kind is bool: return {x[1] for x in ends} == {True, False}
    if kind is str:
        upto = ""
        for lo, hi, _ in sorted(tests, key=lambda t: t[0][1] if t[0] else ""):
            if lo and lo[1] > upto: return False
            if hi is None: return True
            upto = max(upto, hi[1])
        return False
    if kind is float: return False
    next_, last = (0, 2**64 - 1) if kind is U64 else (-2**63, 2**63 - 1)
    for lo, hi in sorted((int(lo[1]) if lo else next_, int(hi[1]) - (not incl) if hi else last) for lo, hi, incl in tests):
        if lo > next_: return False
        next_ = max(next_, hi + 1)
    return next_ > last


def after(e, ln):
    """The end of a range that includes e."""
    return ("num", e[1] + 1, e[-1]) if e[0] == "num" and type(e[1]) is int and e[1] < 2**63 - 1 else ("bin", "+", e, ("num", 1, ln), ln)


def condition(tests, o, ln):
    """Is the value `o` in one of the ranges?"""
    out = None
    for lo, hi, incl in tests:
        if lo and lo is hi: c = (o if lo[1] else ("not", o, ln)) if lo[0] == "bool" else ("bin", "==", o, lo, ln)
        else:
            c = lo and ("bin", "<=", lo, o, ln)
            if hi: h = ("bin", "<=" if incl else "<", o, hi, ln); c = ("bin", "&&", c, h, ln) if c else h
        out = ("bin", "||", out, c, ln) if out else c
    return out


def covers(t, u):
    """Is every value of the range u also in t? None of it, None; some of it or unknown, False."""
    (lo, hi, incl), (lo2, hi2, incl2) = t, u
    if len({type(x[1]) for x in (lo, hi, lo2, hi2) if x}) > 1: return False
    if (lo is None or lo2 and lo[1] <= lo2[1]) and (hi is None or hi2 and (hi2[1] < hi[1] or hi2[1] == hi[1] and (incl or not incl2))): return True
    below = lambda a, a_in, b: a and b and (a[1] < b[1] or a[1] == b[1] and not a_in)
    return None if below(hi2, incl2, lo) or below(hi, incl, lo2) else False


def outside(t):
    """The values that are not in a range of numbers, as ranges."""
    lo, hi, incl = t
    if any(x and type(x[1]) not in (int, U64) for x in (lo, hi)): return None
    end = hi and (int(hi[1]) + 1 if incl else int(hi[1]))
    return ([(None, lo, False)] if lo else []) + ([((hi[0], type(hi[1])(end), hi[-1]), None, False)] if hi and end < (2**64 if type(hi[1]) is U64 else 2**63) else [])


def known(row, col, tests, sharp=False):
    """The row where the value of the column is in one of `tests`; None if it cannot match there. `sharp`: `3..` is every value of `2..` if an earlier case
    has taken `2..9` (v0.107; only where a case would be missing without it, so that no hash changes)."""
    p = row[0][col]
    if sharp and p[0] == "test" and len(tests) == 1 and (out := outside(tests[0])) is not None and complete([*p[1], *(p[2] if len(p) > 2 else ()), *out]):
        return (row[0][:col] + [WILD] + row[0][col + 1:], *row[1:])
    if p[0] != "test" or len(tests) > 1: return row
    c = [covers(u, tests[0]) for u in p[1]]
    if True in c: return (row[0][:col] + [WILD] + row[0][col + 1:], *row[1:])
    return None if all(x is None for x in c) else row


def excluded(row, col, tests):
    """The row where the value of the column is in none of `tests`; None if it cannot match there."""
    p = row[0][col]
    if p[0] != "test": return row
    rest = [u for u in p[1] if not any(covers(t, u) for t in tests)]
    if not rest: return None
    done = [*tests, *(p[2] if len(p) > 2 else ())]  # what earlier rows took: `..=0` and then `1..` is everything
    new = WILD if complete(done + rest) else ("test", rest, done)
    return (row[0][:col] + [new] + row[0][col + 1:], *row[1:])


def named(e): return e[0] == "name" or e[0] == "call" and "." in e[1] and not e[2]  # a variable or a constructor without fields, also `module.Leaf`


VALUE = {"let": 3, "var": 3, "assign": 2, "iassign": 3, "return": 1, "expr": 1, "letelse": 1}  # statement -> where its value is


def put(stmts, st):
    """Append a statement (None: a function that was moved out). What the `match` that is its value looks at becomes a statement of its own."""
    if st is None: return stmts
    if st[0] == "seq":
        for x in st[1]: put(stmts, x)
        return stmts
    i = VALUE.get(st[0])
    if i and st[i][0] == "block":
        stmts += st[i][1][:-1]; st = (*st[:i], st[i][1][-1][1], *st[i + 1:])
    stmts.append(st)
    return stmts


def values_of(e):
    """In how many places does an `if` or `match` with early exits have a value?"""
    return sum(0 if terminates(b) or not b else values_of(b[-1][1]) if b[-1][0] == "expr" and b[-1][1][0] in ("if", "match") and contains_exit(b[-1:], EXITS) else 1 for b in bodies(e))


def keep_value(e, t):
    """`e` as a statement that assigns `[value]` to the variable `t` instead of having a value."""
    if e[0] == "if" and e[3] is None: raise err("an if used as a value needs an else branch", e[-1])

    def one(b):
        if terminates(b): return b
        if not b or b[-1][0] != "expr": raise err("this branch has no value", b[-1][-1] if b else e[-1], fix="end it with the value, or leave with return, break or continue")
        x, ln = b[-1][1], b[-1][-1]
        if x[0] in ("if", "match") and contains_exit(b[-1:], EXITS): return [*b[:-1], ("expr", keep_value(x, t), ln)]
        return put(b[:-1], ("assign", t, ("list", [x], ln), ln))
    return with_bodies(("expr", e, e[-1]), [one(b) for b in bodies(e)])[1]


def leave_early(stmts, tr):
    """`let x = match e { Some(v) => v, None => return 0 }` and `let Some(x) = e else { ... }` (v0.106): the statements after it move into the branches that do
    not leave the block. Returns the statements with that done everywhere. `tr.once` (v0.107, for large functions): where several branches do not leave the block,
    they keep the value in a list of one element, and the statements after it come once."""
    tr.step(); out = []
    for n, st in enumerate(stmts):
        k = st[0]; i = VALUE.get(k); e = st[i] if i else None
        if k != "expr" and e and e[0] in ("if", "match") and (k == "letelse" or contains_exit([("expr", e, st[-1])], EXITS)):
            if tr.once and k != "letelse" and values_of(e) > 1:
                t = f"kept_t{len(INTERNAL)}x"; INTERNAL.add(t); ln = st[-1]; ty = st[2] if k in ("let", "var") else None
                out += [("var", t, ty and [S("List"), ty], ("list", [], ln), ln), *leave_early([("expr", keep_value(e, t), ln)], tr),
                        *leave_early([(*st[:i], ("index", ("name", t, ln), ("num", 0, ln), ln), *st[i + 1:])], tr)]
                continue
            rest = stmts[n + 1:]
            def end(body):
                if terminates(body) or k == "letelse" and body and body[-1][0] == "expr" and body[-1][1][:2] == ("call", "fail"): return leave_early(body, tr)
                if k == "letelse" and body and body[-1][0] == "expr":  # `let P(a, Some(b)) = p else ...`: a match in a match; the statements after it see the names that the inner one binds (v0.107)
                    return leave_early(body[:-1] + [(k, *body[-1][1:])] + rest, tr)
                if k == "letelse": return leave_early(body + rest, tr)
                if not body or body[-1][0] != "expr": raise err("this branch has no value", body[-1][-1] if body else st[-1], fix="end it with the value, or leave with return, break or continue")
                return leave_early(put(body[:-1], (*st[:i], body[-1][1], *st[i + 1:])) + rest, tr)
            if e[0] == "if":
                if e[3] is None: raise err("an if used as a value needs an else branch", e[-1])
                new = ("if", e[1], end(e[2]), end(e[3]), e[4])
            else: new = ("match", e[1], [(c, bs, end(body), l) for c, bs, body, l in e[2]], e[3])
            return out + [("expr", new, st[-1])]
        if k == "while": st = (*st[:4], leave_early(st[4], tr), st[5])
        elif k == "for": st = (*st[:5], leave_early(st[5], tr), st[6])
        elif k == "expr" and e[0] == "if": st = (k, ("if", e[1], leave_early(e[2], tr), leave_early(e[3], tr) if e[3] is not None else None, e[4]), st[-1])
        elif k == "expr" and e[0] == "match": st = (k, ("match", e[1], [(c, bs, leave_early(body, tr), l) for c, bs, body, l in e[2]], e[3]), st[-1])
        out.append(st)
    return out


class V:
    """A surface name in scope: its current core name, kind (let/var/param/...), optional core type, and the
    source block that declared it (for the no-shadowing rule)."""
    def __init__(self, core, kind, ty=None, blk=None): self.core, self.kind, self.ty, self.blk = core, kind, ty, blk


class Exit:
    """What return / break / continue produce in the current translation context."""
    def __init__(self, ret=None, brk=None, cont=None): self.ret, self.brk, self.cont = ret, brk, cont


def mark(node, line):
    if isinstance(node, list) and id(node) not in LINES:  # else it was marked before, with all that is in it; looking again made this quadratic (v0.107)
        mark_one(node, line)
        for x in node:
            mark(x, line)  # ToDo R10: every sub-node maps to its surface line
    return node


def mark_one(node, line):
    if id(node) not in LINES:
        LINES[id(node)] = line
        MARKED.append(node)  # keep it alive: a freed node's id could be reused by another list


def S(name): return Sym(name)


def note(code, line, message, fix):
    w = {"code": code, "path": f"line:{line}", "line": line, "message": message, "fix": fix}
    if w not in NOTES: NOTES.append(w)


def assigned(stmts, out=None):
    """Surface names assigned anywhere in stmts (including nested blocks and loops)."""
    out = [] if out is None else out
    for st in stmts:
        k = st[0]
        if k in ("assign", "iassign") and st[1] not in out: out.append(st[1])
        elif k == "while": assigned(st[4], out)
        elif k == "for": assigned(st[5], out)
        elif k == "expr" and st[1][0] == "if":
            assigned(st[1][2], out); assigned(st[1][3] or [], out)
        elif k == "expr" and st[1][0] == "match":
            for arm in st[1][2]: assigned(arm[2], out)
    return out


def contains_exit(stmts, kinds=("return",)):
    """Does a return (anywhere, also in nested loops) or a break/continue (of this loop) occur in stmts?"""
    for st in stmts:
        k = st[0]
        if k in kinds: return True
        if k in ("while", "for") and "return" in kinds and contains_exit(st[4] if k == "while" else st[5], ("return",)):
            return True
        if k == "expr" and st[1][0] == "if" and (contains_exit(st[1][2], kinds) or contains_exit(st[1][3] or [], kinds)):
            return True
        if k == "expr" and st[1][0] == "match" and any(contains_exit(a[2], kinds) for a in st[1][2]): return True
    return False


def toward(body, down, up):
    """How does the body move the variables of `down`, which have to shrink, and of `up`, which have to grow? A set of "closer", "apart" (`n = 3 * n + 1`
    or `queue.push(x)` for something that has to shrink), "somehow", "by" (`i += d`: only d knows where to), and "waits": on some way through the body they stand still, while another variable
    changes that decides which way is taken (`if n % d == 0 { n = n / d } else { d += 1 }`) (v0.110)."""
    out, changed, tests, from_ = set(), set(), set(), {}

    def times(x, v): return isinstance(x, tuple) and x[:1] == ("bin",) and (x[1] == "*" and v in reads(x) or times(x[2], v) or times(x[3], v))

    def look(st):
        if st[0] == "assign": changed.add(st[1])
        if st[0] in ("let", "var", "assign") and isinstance(st[1], str): from_.setdefault(st[1], set()).update(reads(st[3 if st[0] != "assign" else 2]))
        if st[0] in ("if", "match", "while"): tests.update(reads(st[1]))
        if st[0] == "assign" and (st[1] in down or st[1] in up):
            v, e = st[1], st[2]
            op = e[1] if e[0] in ("bin", "call") and isinstance(e[1], str) else ""
            if op in ("+", "-") and v in reads(e) and not any(x[0] == "num" for x in e[2:4] if isinstance(x, tuple)): out.add("by")
            if v in down and v in up: out.add("somehow")
            elif v in down: out.add("apart" if op in ("+", "*", "push") and v in reads(e) or times(e, v) else "closer")
            else: out.add("apart" if op in ("-", "/", "%", "pop", "slice") and v in reads(e) or e[0] == "num" else "closer")
        for x in st:
            if isinstance(x, (tuple, list)): look(x) if x else None

    def always(stmts):
        """Does every way through the statements move one of them?"""
        for st in stmts:
            if st[0] in ("return", "break") or st[0] == "assign" and (st[1] in down or st[1] in up): return True
            if st[0] == "continue": return False
            if st[0] == "expr" and st[1][0] in ("if", "match"):
                ways = [st[1][2], st[1][3] or []] if st[1][0] == "if" else [a[2] for a in st[1][2]]
                if all(map(always, ways)): return True
                if any(contains_exit(w, ("continue",)) and not always(w) for w in ways): return False
        return False
    look(("body", body))
    if out and not always(body):
        while True:
            more = set().union(*(from_.get(v, ()) for v in tests)) - tests
            if not more: break
            tests |= more
        if (changed & tests) - set(down) - set(up): out.add("waits")
    return out


GUESS, GUESSES = Sym("%guess"), []


def settle(clause, is_int=lambda x: True):
    """(decreases (%guess K HI LO HI LO ...)) is a measure that nobody wrote, with the two ends of every distance that may count. Only the checker knows the
    types, so it decides which of them are Ints (there is no distance between Strs or Floats), and the measure takes the place of the guess (v0.110)."""
    m = clause[1]
    if isinstance(m, list) and m and m[0] == GUESS:
        sides = list(zip(m[2::2], m[3::2]))
        clause[1] = GUESSES[m[1]]([k for k, s in enumerate(sides) if all(map(is_int, s))], sides)


def looks_inside(e):
    """Does the expression read an element or call something other than `len`? The distance between two elements (`a[j - 1] > x`) says nothing about the end of a loop."""
    if isinstance(e, list): return any(map(looks_inside, e))
    return isinstance(e, tuple) and (e[:1] == ("index",) or e[:1] == ("call",) and e[1] != "len" or e[:1] == ("mcall",) and e[2] != "len" or any(map(looks_inside, e[1:])))


def contains_return(stmts): return contains_exit(stmts, ("return",))


EXITS = ("return", "break", "continue")


def terminates(stmts):
    if not stmts: return False
    st = stmts[-1]
    if st[0] in EXITS: return True
    if st[0] == "expr" and st[1][0] == "if" and st[1][3] is not None:
        return terminates(st[1][2]) and terminates(st[1][3])
    if st[0] == "expr" and st[1][0] == "match": return all(terminates(a[2]) for a in st[1][2])
    return False


# Core blocks have no statements: a branch or a loop body that assigns several variables is translated
# once per variable. That is only right for code without effects; a body for which `impure_block` holds is
# translated once, to a `Merge__N` record of all the values (v0.95).
IO_BUILTINS = {"print", "open", "read", "close", *WORLD}


def calls_any(x, own, ext):
    """Does a surface expression call a function in `own` (names) or `ext` ((module, name) pairs)?"""
    if isinstance(x, (tuple, list)):
        if len(x) == 3 and x[0] == "try" and isinstance(x[1], tuple) and own is Translator.failing: return any(calls_any(y, own, ext) for y in (x[1][1:3] if x[1][0] == "call" else x[1][1:4]) if not isinstance(y, str))
        if x and x[0] == "call" and isinstance(x[1], str) and x[1] in own: return True
        if len(x) > 2 and x[0] == "mcall" and isinstance(x[2], str) and (x[2] in own or (
                isinstance(x[1], tuple) and x[1][0] == "name" and (x[1][1], x[2]) in ext)): return True
        return any(calls_any(y, own, ext) for y in x)
    return False


def impure(x): return calls_any(x, Translator.impure, Translator.impure_ext)


def impure_block(stmts):
    """Is there an effect besides calls that are statements of their own? Those are translated once anyway."""
    for st in stmts:
        k, e = st[0], st[1]
        if k == "expr" and e[0] == "if":
            if impure(e[1]) or impure_block(e[2]) or impure_block(e[3] or []): return True
        elif k == "expr" and e[0] == "match":
            if impure(e[1]) or any(impure_block(a[2]) for a in e[2]): return True
        elif k == "expr" and e[0] in ("call", "mcall"):
            if any(impure(x) for x in e[1:]): return True
        elif k == "while":
            if impure(e) or impure_block(st[4]): return True
        elif k == "for":
            if impure(st[2]) or impure(st[3]) or impure_block(st[5]): return True
        elif impure(st): return True
    return False


class Paren(str):
    """The operator of a comparison in parentheses: `(a < b) == c` is no chain of comparisons (v0.105)."""


class Method(str):
    """`push` or `pop` in `xs.push(v)` as a statement. As the last line of a block that is used as a value it is that value (v0.105)."""


class Builtin(str):
    """The name of a builtin in a call that the translator writes itself, for `for x in xs` and `xs[i] = v` (v0.103). It was looked up like a name in
    the program, so with a function `len` or `set` in the module these used that function: a wrong result, or an error about types."""


def expand_iassign(stmts, tr):
    out = []
    for st in stmts:
        if st[0] == "iassign":
            _, name, idx, rhs, ln = st
            if rhs[0] == "bin" and rhs[2][0] == "index" and rhs[2][2] is idx and impure(idx):
                raise err("the index has an effect and `xs[i] += ...` evaluates it twice", ln, fix="bind it first: let i = ...")
            tmp = tr.fresh_surface("elem")
            out.append(("let", tmp, None, rhs, ln))
            out.append(("assign", name, ("call", Builtin("set"), [(None, ("name", name, ln)), (None, idx), (None, ("name", tmp, ln))],
                                          ln), ln))
        elif st[0] == "while":
            out.append(st[:4] + (expand_iassign(st[4], tr),) + st[5:])
        elif st[0] == "for":
            out.append(st[:5] + (expand_iassign(st[5], tr),) + st[6:])
        elif st[0] == "expr" and st[1][0] == "if":
            e = st[1]
            out.append(("expr", ("if", e[1], expand_iassign(e[2], tr), expand_iassign(e[3], tr) if e[3] else None, e[4]), st[2]))
        elif st[0] == "expr" and st[1][0] == "match":
            e = st[1]
            out.append(("expr", ("match", e[1], [(c, b, expand_iassign(body, tr), l) for c, b, body, l in e[2]], e[3]), st[2]))
        else:
            out.append(st)
    return out


def reads(node, out=None):
    """Surface names read by an AST node (statement or expression)."""
    out = set() if out is None else out
    if isinstance(node, tuple):
        if len(node) == 3 and node[0] == "name": out.add(node[1])  # not the argument `name: x`, which is ("name", x)
        if len(node) > 2 and node[0] == "call" and isinstance(node[1], str): out.add(str(node[1]))  # maybe a local that is a function (v0.105)
        if len(node) > 2 and node[0] == "mcall" and isinstance(node[2], str): out.add(str(node[2]))
        for x in node[1:]: reads(x, out)
    elif isinstance(node, list):
        for x in node: reads(x, out)
    return out


def slice_for(stmts, want):
    """Keep only the statements that can affect the final value of `want` (pure code: dropping the rest is
    safe; returns and fails are always kept)."""
    need, out = {want}, []
    for st in reversed(stmts):
        k = st[0]
        if k in ("let", "var"):
            keep = st[1] in need
            if keep: need |= reads(st[3])
        elif k == "assign":
            keep = st[1] in need
            if keep: need |= reads(st[2])
        elif k == "expr" and st[1][0] not in ("if", "match"):
            keep = st[1][0] == "call" and st[1][1] == "fail"
            if keep: need |= reads(st[1])
        else:  # if / match / while / for / return / break / continue
            keep = k in EXITS or contains_exit([st], EXITS) or _has_fail([st]) or bool(set(assigned([st])) & need)
            if keep: need |= reads(st)
        if keep: out.append(st)
    return out[::-1]


def push_returns(stmts, cases=False, step=lambda: None):
    """Move the statements after a branching statement that may return into its non-returning branches,
    so every `return` ends up in tail position. `cases`: also in the cases of a last `match`, which otherwise happens when they are translated (v0.107)."""
    step(); out = []
    for i, st in enumerate(stmts):
        if st[0] == "expr" and st[1][0] in ("if", "match") and contains_exit([st], EXITS) and i < len(stmts) - 1:
            rest = stmts[i + 1:]
            e = st[1]
            if e[0] == "if":
                a = e[2] if terminates(e[2]) else e[2] + rest
                b0 = e[3] or []
                b = b0 if terminates(b0) else b0 + rest
                out.append(("expr", ("if", e[1], push_returns(a, cases, step), push_returns(b, cases, step), e[4]), st[2]))
            else:
                arms = [(c, bs, push_returns(body if terminates(body) else body + rest, cases, step), ln) for c, bs, body, ln in e[2]]
                out.append(("expr", ("match", e[1], arms, e[3]), st[2]))
            return out
        if st[0] == "expr" and st[1][0] == "if":
            e = st[1]; st = ("expr", ("if", e[1], push_returns(e[2], cases, step), push_returns(e[3], cases, step) if e[3] else None, e[4]), st[2])
        elif cases and st[0] == "expr" and st[1][0] == "match": st = with_bodies(st, [push_returns(b, cases, step) for b in bodies(st[1])])
        out.append(st)
    return out


COPIES = 8  # so many copies of the code after branches that may leave are made at most


def falls(stmts, last=True):
    """The number of ways to come to the end of the statements (`last`: or to the last one), which is how often `push_returns` copies what follows."""
    n = 1
    for i, st in enumerate(stmts):
        if st[0] in EXITS: return 0
        if (last or i < len(stmts) - 1) and st[0] == "expr" and st[1][0] in ("if", "match") and contains_exit([st], EXITS): n *= sum(map(falls, bodies(st[1])))
    return n


def bodies(e): return [e[2], e[3] or []] if e[0] == "if" else [arm[2] for arm in e[2]]


def with_bodies(st, new):
    e = st[1]
    return ("expr", ("if", e[1], new[0], new[1] if e[3] is not None or new[1] else None, e[4]) if e[0] == "if" else
            ("match", e[1], [(c, bs, b, l) for (c, bs, _, l), b in zip(e[2], new)], e[3]), st[2])


def join_exits(stmts, ret):
    """Code after a branch that may leave the block is translated in each branch that does not. Fourteen times `if a { if b { return x } }` made 2**14 copies of
    the end of the function. Where there would be more than COPIES, the branch now notes how it ends, and what follows comes once (v0.106):

        var exit = None;  if a { if b { exit = Some(x) } };  match exit { Some(v) => return v, None => {} }"""
    out = []
    for n, st in enumerate(stmts):
        if st[0] == "while": st = (*st[:4], join_exits(st[4], ret), st[5])
        elif st[0] == "for": st = (*st[:5], join_exits(st[5], ret), st[6])
        elif st[0] == "expr" and st[1][0] in ("if", "match"):
            st = with_bodies(st, [join_exits(b, ret) for b in bodies(st[1])])
            if contains_exit([st], EXITS) and sum(map(falls, bodies(st[1]))) > 1 and falls([st, *stmts[n + 1:]], last=False) > COPIES and (
                    not (isinstance(ret, list) and ret[0] == "Fn")) and not leaves_loop([st]):
                out += noted(st, ret); continue
        out.append(st)
    return out


def leave_loops(stmts, ret):
    """`return` in a loop as a `break` with the `return` after the loop, so that `noted` can treat it like any other (v0.107, for large functions only)."""
    if isinstance(ret, list) and ret[0] == "Fn": return stmts
    out = []
    for st in stmts:
        k = st[0]
        if k == "expr" and st[1][0] in ("if", "match"): st = with_bodies(st, [leave_loops(b, ret) for b in bodies(st[1])])
        if k not in ("while", "for"): out.append(st); continue
        i = 4 if k == "while" else 5; body, ln = leave_loops(st[i], ret), st[-1]
        if contains_return(body):
            n = len(INTERNAL); flag, value = f"left_t{n}x", f"left_v_t{n}x"; INTERNAL.update((flag, value))
            def instead(b):
                res = []
                for x in b:
                    if x[0] == "return":
                        return res + ([("assign", flag, ("call", "Some", [(None, x[1])], x[-1]), x[-1])] if ret != "Unit" else
                                      [*([("expr", x[1], x[-1])] if x[1][0] != "unit" else []), ("assign", flag, ("bool", True, x[-1]), x[-1])]) + [("break", x[-1])]
                    res.append(with_bodies(x, [instead(y) for y in bodies(x[1])]) if x[0] == "expr" and x[1][0] in ("if", "match") else x)
                return res
            unit = ret == "Unit"
            out += [("var", flag, None if unit else [S("Option"), ret], ("bool", False, ln) if unit else ("name", "None", ln), ln), (*st[:i], instead(body), ln),
                    ("expr", ("if", ("name", flag, ln), [("return", ("unit", ln), ln)], [], ln) if unit else
                     ("match", ("name", flag, ln), [("Some", [value], [("return", ("name", value, ln), ln)], ln), ("None", [], [], ln)], ln), ln)]
        else: out.append((*st[:i], body, ln))
    return out


def leaves_loop(stmts):
    """Is there a `return` in a loop?"""
    return any(st[0] in ("while", "for") and contains_return([st]) or st[0] == "expr" and st[1][0] in ("if", "match") and any(map(leaves_loop, bodies(st[1]))) for st in stmts)


def noted(st, ret):
    ln, k = st[2], len(INTERNAL); names = {x: f"{x}_t{k}x" for x in ("exit", "exit_v", *EXITS)}; INTERNAL.update(names.values()); found = set()
    name = lambda x: ("name", names[x], ln)

    def note_exit(stmts):
        """The exits are the last statements of their blocks here."""
        if not stmts: return stmts
        *front, x = stmts
        if x[0] == "expr" and x[1][0] in ("if", "match") and contains_exit([x], EXITS): return [*front, with_bodies(x, [note_exit(b) for b in bodies(x[1])])]
        if x[0] not in EXITS: return stmts
        found.add(x[0])
        if x[0] == "return" and ret != "Unit": return [*front, ("assign", names["exit"], ("call", "Some", [(None, x[1])], x[-1]), x[-1])]
        return [*front, *([("expr", x[1], x[-1])] if x[0] == "return" and x[1][0] != "unit" else []), ("assign", names[x[0]], ("bool", True, x[-1]), x[-1])]
    new = note_exit(push_returns([st], cases=COPIES == 1)); before, then = [], []
    for x in EXITS:
        if x not in found: continue
        if x == "return" and ret != "Unit":
            before.append(("var", names["exit"], [S("Option"), ret], ("name", "None", ln), ln))
            then.append(("expr", ("match", name("exit"), [("Some", [names["exit_v"]], [("return", name("exit_v"), ln)], ln), ("None", [], [], ln)], ln), ln))
        else:
            before.append(("var", names[x], None, ("bool", False, ln), ln))
            then.append(("expr", ("if", name(x), [("return", ("unit", ln), ln) if x == "return" else (x, ln)], [], ln), ln))
    return before + new + then


def uses_name(core, name):
    if isinstance(core, Sym): return core == name
    return isinstance(core, list) and any(uses_name(x, name) for x in core)


def pure_value(core):
    """No print and no calls to user functions (which might perform io): safe to drop if unused."""
    if not isinstance(core, list) or not core: return True
    if core[0] in ("??", *IO_BUILTINS) or (isinstance(core[0], Sym) and (
            core[0] in Translator.user_fns or "." in core[0] and not core[0].rpartition(".")[2][:1].isupper())): return False  # module.Constructor is pure
    return all(pure_value(x) for x in core[1:])


def let(name, val, body):
    """(let name val body), dropping it when name is unused and val is pure (keeps output compact). What the program itself computes in
    vain is no `let` any more: see keep_unread."""
    if not uses_name(body, name) and pure_value(val): return body
    return [S("let"), S(name), val, body]


def unknown_variable(name, ln): return err(f"unknown variable '{name}'", ln, code="E_UNBOUND", fix=f"declare it first: var {name} = ...")


STATEMENTS = {"let", "var", "assign", "iassign", "expr", "return", "break", "continue", "while", "for"}


def calls_own(x, hidden):
    """Does the value call a function of the program? Such a value is never dropped where its statement is translated (see pure_value)."""
    own = {n for n in Translator.fn_names if n not in hidden}
    if isinstance(x, (tuple, list)):
        if x and x[0] == "call" and isinstance(x[1], str) and not isinstance(x[1], Builtin) and x[1] in own: return True
        if x and x[0] == "mcall" and isinstance(x[1], tuple) and x[1][0] == "name" and x[1][1] in Translator.modules and x[1][1] not in hidden \
                and not x[2][:1].isupper(): return True
        return any(calls_own(y, hidden) for y in x)
    return False


def keep_unread(stmts, params=(), value=True):
    """The statements of a function, where every value that nothing reads is also a statement of its own (v0.105). The translation of branches and loops
    computes what later code needs, one variable after the other. It left the other values out, and with them their errors and type errors: `let x = p.b`
    with an unknown field, `let x = xs[9]`, `let ok = check(n)` in a branch. Expression statements are always translated.

    `full`: is everything in this place translated anyway? That is so on the straight way through a function, and not in a branch or a loop."""
    hidden, memo, types = set(params), {}, {}  # types: what is declared for each name

    def declared(x, out):
        if isinstance(x, (tuple, list)):
            if x and type(x) is tuple and x[0] in ("let", "var") and len(x) == 5: out.add(x[1]); types.setdefault(x[1], x[2])
            for y in x: declared(y, out)
        return out
    declared(stmts, hidden)

    def uses(x, out):
        """What is read, with the lists that `xs[i] = v` changes (it needs their length) and without `x = x` (see `assign` below)."""
        if type(x) is tuple and x:
            k = x[0]
            if k == "name" and len(x) == 3: out.add(x[1]); return out
            if k == "assign" and len(x) == 4 and x[2][:2] == ("name", x[1]): return out
            if k == "iassign": out.add(x[1])
            elif len(x) > 2 and (k == "call" or k == "mcall"):
                f = x[1 if k == "call" else 2]
                if isinstance(f, str): out.add(str(f))
        for y in x:
            if type(y) is tuple or type(y) is list: uses(y, out)
        return out

    def nested(x):  # blocks inside expressions; the same node gives the same result (expand_iassign compares the index by identity)
        if not isinstance(x, (tuple, list)) or not x: return x
        if id(x) not in memo:
            if isinstance(x, list) and all(type(y) is tuple and y and y[0] in STATEMENTS for y in x): new = block(x, set(), set(), True, True, True)[0]
            else: new = type(x)(nested(y) for y in x) if type(x) in (tuple, list) else x
            memo[id(x)] = x if len(new) == len(x) and all(a is b for a, b in zip(new, x)) else new
        return memo[id(x)]

    def plain(e, ty=None):  # nothing to run and nothing to check
        if ty is not None: return (type(e[1]), ty) in ((int, "Int"), (float, "Float"), (bool, "Bool")) and e[0] in ("num", "bool") or (e[0], ty) in (("str", "Str"), ("unit", "Unit"))
        return e[0] in ("num", "str", "bool", "unit", "lambda") or e[:2] == ("list", [])
    def effect(st):  # a statement that does nothing, so that the translation keeps the branch or loop that it is in
        return ("expr", ("unit", st[-1]), st[-1])

    def scope(stmts, seen):
        """An assignment to an unknown variable is an error also where nothing needs it."""
        seen = set(seen)
        for st in stmts:
            k = st[0]
            if k in ("let", "var"): seen.add(st[1])
            elif k in ("assign", "iassign") and st[1] not in seen: raise unknown_variable(st[1], st[-1])
            elif k == "while": scope(st[4], seen)
            elif k == "for": scope(st[5], seen | {st[1]})
            elif k == "expr" and st[1][0] == "if": scope(st[1][2], seen); scope(st[1][3] or [], seen)
            elif k == "expr" and st[1][0] == "match":
                for arm in st[1][2]: scope(arm[2], seen | set(arm[1]))
    scope(stmts, params)

    def fails(stmts): return _has_fail(stmts) or calls_any(stmts, Translator.failing, Translator.failing_ext)

    def block(stmts, live, loop, full, value, tail):
        """`live`: what is read after the block; `loop`: what is read after `break` or `continue`; `value`: is the last expression the value of the
        block? `tail`: does the function end where the block ends? Returns the statements and what is read from here on."""
        out, read, given, failing = [], set(), set(), False  # of the statements in `out`: what they read and assign, and may one of them fail?
        for n in range(len(stmts) - 1, -1, -1):
            st = stmts[n]; k, ln, last = st[0], st[-1], n == len(stmts) - 1
            if k in ("let", "var"):
                _, name, ty, val, _ = st; val = nested(val); new = [(k, name, ty, val, ln)]
                if not plain(val, ty) and not impure(val):
                    own = calls_own(val, hidden)
                    if name not in read | given:  # nothing needs the variable: any value will do
                        if named(val) and ty is None: val = ("num", 0, ln); new = [(k, name, None, val, ln)]
                        elif not (full and own): new = [("expr", ("typed", ty, val, ln), ln), (k, name, None, ("num", 0, ln), ln)]
                    elif (name not in live or not full and failing) and not (own and (full or name in read)): new.insert(0, ("expr", ("typed", ty, val, ln), ln))
                live = live - {name} | reads(val)
            elif k == "assign":
                _, name, val, _ = st; val = nested(val); new = [("assign", name, val, ln)]
                if name not in live and not impure(val) and not (last and value and isinstance(val[1], Method)) and not (full and calls_own(val, hidden)):
                    new = [("assign", name, ("name", name, ln), ln)]
                    if plain(val, types.get(name)) or named(val) and types.get(name) is None: val = ("num", 0, ln)
                    else: new.insert(0, ("expr", ("typedlike", name, val, ln), ln))
                elif not (full or plain(val) or named(val) or impure(val) or calls_own(val, hidden)) and failing: new.insert(0, ("expr", ("typedlike", name, val, ln), ln))
                live = live - {name} | reads(val)
            elif k == "iassign":
                _, name, idx, val, _ = st; idx, val = nested(idx), nested(val); new = [("iassign", name, idx, val, ln)]
                if (name not in live or not full and failing) and not impure(idx) and not impure(val):
                    tmp = f"elem_d{len(memo)}_{ln}_{n}x"  # the value comes before the index, as in expand_iassign
                    new = [("let", tmp, None, val, ln), ("expr", ("call", Builtin("set"), [(None, ("name", name, ln)), (None, idx), (None, ("name", tmp, ln))], ln), ln),
                           ("assign", name, ("name", name, ln), ln) if name not in live else ("iassign", name, idx, ("name", tmp, ln), ln)]
                live = live | {name} | reads(idx) | reads(val)
            elif k == "expr" and st[1][0] in ("if", "match"):
                e, ends = st[1], tail and last; all_ = full and (ends or contains_exit([st], EXITS)); c = nested(e[1])
                if e[0] == "if":
                    a, la = block(e[2], live, loop, all_, value and last, ends); b, lb = block(e[3], live, loop, all_, value and last, ends) if e[3] is not None else (None, live)
                    kept = _has_effects(a) or _has_effects(b or []); after = la | lb
                else:
                    arms = [(x, bs, *block(body, live, loop, all_, value and last, ends), l3) for x, bs, body, l3 in e[2]]
                    kept = any(_has_effects(body) for _, _, body, _, _ in arms); after = set().union(*(l for _, _, _, l, _ in arms))
                if not (all_ or kept or plain(c) or contains_exit([st], EXITS) or impure_block([st]) or set(assigned([st])) & live
                        or value and last):  # nothing needs the statement, but its condition has to be evaluated
                    if e[0] == "if": a = [effect(st), *a]
                    else: arms = [(x, bs, [effect(st), *body], l, l3) for x, bs, body, l, l3 in arms]
                new = [("expr", ("if", c, a, b, e[-1]) if e[0] == "if" else ("match", c, [(x, bs, body, l3) for x, bs, body, _, l3 in arms], e[-1]), ln)]
                live = after | reads(c)
            elif k in ("while", "for"):
                at = 4 if k == "while" else 5; body = st[at]; own_names = declared(body, set()); inside = live | uses(st, set()) - own_names
                p = next((i for i, x in enumerate(body) if x[0] not in ("let", "var", "assign", "iassign")), len(body))  # these are translated once, for all
                def loop_with(then): return tuple([nested(x) for x in body[:p]] + then if i == at else nested(y) for i, y in enumerate(st))
                then = block(body[p:], inside, inside, False, False, False)[0]
                while True:  # `var w = v` in the loop reads v, but not if nothing needs w: then a value of v that is wrong must not get lost either (v0.106)
                    less = live | uses(loop_with(then), set()) - own_names
                    if not less < inside: break
                    again = block(body[p:], less, less, False, False, False)[0]
                    if not live | uses(loop_with(again), set()) - own_names <= less: break
                    then, inside = again, less
                if not full and not _has_effects(then) and not contains_return(body) and not set(assigned([st])) & live: then = [effect(st), *then]
                new = [loop_with(then)]; live = inside
            elif k == "return": new = [nested(st)]; live = reads(st)
            elif k in ("break", "continue"): new = [st]; live = loop
            else: new = [nested(st)]; live = live | reads(st)
            out[:0] = new; uses(new, read); given |= set(assigned(new)); failing = failing or not full and fails(new)
        return out, live
    return block(stmts, set(), set(), True, value, True)[0]


def typed(ty, val):
    """A value with the type that the program declares for it. `axon.load_forms` takes the declaration out again and the checker compares (v0.105)."""
    return val if ty is None else [S("%type"), ty, val]


def pack(values):
    """One core value that holds several (just the value if there is one)."""
    if len(values) == 1: return values[0]
    Translator.merges.add(len(values))
    return [S(f"Merge__{len(values)}"), *values]


def unpack(name, n): return [S(name)] if n == 1 else [[S("field"), S(name), S(f"m{i}")] for i in range(1, n + 1)]


def merge_type(n):
    ts = [S(f"T{i}") for i in range(1, n + 1)]
    return [S("type"), S(f"Merge__{n}"), [S("type-params"), *ts],
            [S(f"Merge__{n}")] + [[S(f"m{i}"), t] for i, t in enumerate(ts, 1)]]


class Grows(Exception):
    """A translation that copies too much (v0.107)."""


STEPS = 5000  # the largest function in the examples and in what models wrote takes 1,376


def small_enough(translate_with, **kw):
    """The result of `translate_with(Translator)`. A branch or loop that changes k variables is translated k times, once for the new value of each, and one
    inside another multiplies that: k * k * k ... The statements after an early exit are copied too, up to COPIES times. After STEPS statements it starts
    again: every branch and loop is translated once, to a record of all new values, as for code with effects, and early exits are noted in a variable
    (v0.107). Programs below the limit keep their form, so also their hash."""
    global COPIES
    merges, cv, copies = set(Translator.merges), Translator.cv_n, COPIES
    try: return translate_with(Translator(**kw))
    except Grows: Translator.merges, Translator.cv_n = merges, cv
    tr = Translator(**kw); tr.once = True; COPIES = 1
    try: return translate_with(tr)
    finally: COPIES = copies


class Translator:
    user_fns, ctors, fn_names, fn_params = set(), set(), {}, {}
    impure, impure_ext, failing, failing_ext, merges = set(), set(), set(), set(), set()

    def __init__(self, fn_ret=None, inner=False):
        self.n, self.fn_ret, self.inner = 0, fn_ret, inner
        self.once, self.steps = False, 0  # v0.107: see `small_enough`

    def step(self):
        self.steps += 1
        if self.steps > STEPS and not self.once: raise Grows()

    def fresh(self, base):
        self.n += 1
        return f"{base}__{self.n}"

    def fresh_surface(self, base):
        self.n += 1
        return f"{base}_t{self.n}x"

    def declare(self, name, kind, ln, env, decl_kind=None):
        """Core name for a new surface binding. Redeclaring a name of the same or an enclosing scope is an
        error; reusing a name from a sibling scope (another branch, arm or loop) is fine."""
        blk = DECL.get((decl_kind or kind, name, ln))
        if name in env:
            old = env[name]
            if old.blk is None or blk is None or encloses(old.blk, blk):
                raise err(f"'{name}' is already bound in this scope; shadowing is not allowed", ln, code="E_SHADOW",
                          fix=f"assign to it instead ({name} = ...)" if old.kind == "var" else "choose a fresh name")
        cores = {v.core for v in env.values()}
        base = name + "__0" if name in CORE_RESERVED else name
        core = base if base not in cores else self.fresh(name)
        return core, blk

    # ---- expressions
    def E(self, e, env):
        return mark(self._E(e, env), e[-1])

    def _E(self, e, env):
        k = e[0]
        if k == "num": return e[1]
        if k == "str": return Str(e[1])
        if k == "bool": return e[1]
        if k == "unit": return S("unit")
        if k == "typed": return self.declared(e[1], self.E(e[2], env), e[-1])
        if k == "nocase": return [S("%nocase"), Str(e[1])]
        if k == "block": return self.block(e[1], env, "value", None, None)
        if k == "typedlike": return typed(env[e[1]].ty if e[1] in env else None, self.E(e[2], env))
        if k == "hole": return [S("??"), e[1] if e[1] is not None else S("_"), e[2]]
        if k == "name":
            if e[1] == "None" or (e[1] in Translator.ctors and e[1] not in env): return [S(e[1])]
            if e[1] in env: return S(env[e[1]].core)
            if e[1] == "result": return S("result")
            if e[1] in Translator.fn_names:  # ToDo P1-4 part 2: a function used as a value
                return S(Translator.fn_names[e[1]])
            raise err(f"unknown name '{e[1]}'", e[2], code="E_UNBOUND", fix=WORDS.get(e[1]) or (
                f"in a pattern '{e[1]}' is a constructor: start the name of the variable with a small letter" if e[1] in CAPITALS else None) or _suggest(e[1], list(env)) or (
                "a function inside a function does not see its variables: pass the value as a parameter" if self.inner else None))
        if k == "list":
            return [S("list")] + [self.E(x, env) for x in e[1]] if e[1] else [S("nil"), S("?")]
        if k == "bin":
            op, a, b = e[1], self.E(e[2], env), self.E(e[3], env)
            if op == "!=": return [S("not"), [S("="), a, b]]
            return [S(BINOP[op]), a, b]
        if k == "neg": return [S("neg"), self.E(e[1], env)]
        if k == "not": return [S("not"), self.E(e[1], env)]
        if k == "bitnot": return [S("~"), self.E(e[1], env)]
        if k == "index": return [S("get"), self.E(e[1], env), self.E(e[2], env)]
        if k == "field":
            if (isinstance(e[1], tuple) and e[1][0] == "name" and e[1][1] not in env
                    and e[1][1] in getattr(Translator, "modules", ())):
                return S(e[1][1] + "." + core_name(e[2]))  # ToDo P1-4 part 2: mod.f as a value
            return [S("field"), self.E(e[1], env), S(e[2])]
        if k == "call": return self.call(e[1], e[2], env, e[3])
        if k == "callv":  # ToDo P1-4 part 2: f(1)(2) -> (let $cvN (f 1) ($cvN 2))
            if any(n for n, _ in e[2]):
                raise err("a computed function value takes positional arguments only", e[3])
            Translator.cv_n = getattr(Translator, "cv_n", 0) + 1
            tmp = S(f"$cv{Translator.cv_n}")
            return [S("let"), tmp, self.E(e[1], env), [tmp] + [self.E(a, env) for _, a in e[2]]]
        if k == "try": return [S("try"), self.E(e[1], env)]
        if k == "model": return [S("model")] + [y for c, x in zip(e[1], e[2]) for y in (S(":" + c), self.E(x, env))]  # v0.112
        if k == "mcall":
            name, args = e[2], e[3]
            if name == "code": name = "str-code" if args else "code"
            if isinstance(e[1], tuple) and e[1][0] == "name" and e[1][1] in getattr(Translator, "modules", ()):
                out = [S(e[1][1] + "." + core_name(name))]  # mod.f(...)
                for n, a in args:  # v0.99: the names used to be dropped, so the values went by position
                    if n is not None: out.append(S(":" + (n if name[:1].isupper() else core_name(n))))
                    out.append(self.E(a, env))
                return out
            return self.call(name, [(None, e[1])] + args, env, e[4])
        if k == "quant":
            _, q, v, a, b, body, ln = e
            core, blk = self.declare(v, "let", ln, env, "quant")
            return [S(q), [S(core), self.E(a, env), self.E(b, env)], self.E(body, {**env, v: V(core, "let", None, blk)})]
        if k == "lambda":
            _, ps, body, ln = e
            env2, cores = dict(env), []
            for p in ps:
                pn, pt = (p, None) if isinstance(p, str) else p
                core, blk = self.declare(pn, "let", ln, env2, "lambda")
                env2[pn] = V(core, "let", None, blk)
                cores.append(S(core) if pt is None else [S(core), pt])
            return [S("lambda"), cores, self.block(body, env2, "value", None, None)]
        if k == "if":
            _, c, a, b, ln = e
            if b is None: raise err("an if used as a value needs an else branch", ln)
            return [S("if"), self.E(c, env), self.block(a, env, "value", None, None),
                    self.block(b, env, "value", None, None)]
        if k == "match":
            _, sc, arms, ln = e
            return [S("match"), self.E(sc, env)] + [self.arm(arm, env, "value", None, None) for arm in arms]
        raise err(f"unsupported expression {k}", e[-1])

    ALIASES = {"str_from_code": "str-from-code"}

    def call(self, name, args, env, ln):
        if isinstance(name, Builtin): return [S(name)] + [self.E(a, env) for _, a in args]
        if name == "fail" and len(args) == 1: return [S("fail"), self.E(args[0][1], env)]
        if name in env and not any(n for n, _ in args) and (
                (isinstance(env[name].ty, list) and env[name].ty[:1] == [S("Fn")])
                or (name not in Translator.fn_names and name not in self.ALIASES
                    and name not in CORE_RESERVED and name not in LIB_NAMES)):
            # ToDo P1-4 part 2: a call through a local function value. A local that may not be a
            # function and shares its name with a function or builtin keeps calling that one.
            return [S(env[name].core)] + [self.E(a, env) for _, a in args]
        pmap = Translator.fn_params.get(name, {})
        name = Translator.fn_names.get(name, self.ALIASES.get(name, name))
        out = [S(name)]
        for n, a in args:
            if n is not None: out.append(S(":" + pmap.get(n, n)))
            out.append(self.E(a, env))
        return out

    def arm(self, arm, env, mode, k, ret, want=None):
        ctor, binders, body, ln = arm
        env2, cores = dict(env), []
        for b in binders:
            if b == "_": cores.append("_"); continue
            core, blk = self.declare(b, "let", ln, env2, "arm")
            env2[b] = V(core, "let", None, blk); cores.append(core)
        return [S("case"), [S(ctor)] + [S(c) for c in cores], self.block(body, env2, mode, k, ret, want)]

    # ---- blocks
    def block(self, stmts, env, mode, k, ret, want=None):
        """mode: 'value' (block's value is its last expression), 'io' (keep effects, value unit / k),
        'var' (only compute k(env); expression statements other than fail are dropped). In var mode,
        `want` names the surface variable whose final value k returns; unrelated statements are sliced away.
        `ret` is the Exit context (what return/break/continue mean here)."""
        stmts = push_returns(expand_iassign(stmts, self), step=self.step)
        if mode == "var" and want is not None: stmts = slice_for(stmts, want)
        return self.seq(stmts, 0, dict(env), mode, k, ret)

    def declared(self, ty, v, ln):
        """The value v of `let x: ty = v`."""
        if ty is not None and isinstance(v, list) and v[:2] == [S("nil"), S("?")] and isinstance(ty, list):
            v = mark([S("nil"), ty[1]], ln)
        if (ty is not None and isinstance(ty, list) and ty and ty[0] == "Fn" and isinstance(v, list)
                and v and v[0] == "lambda" and len(v[1]) == len(ty[1])):
            # ToDo P1-4 part 2: `let f: Fn(Int) -> Int = |x| ...` types the lambda's parameters
            v = mark([v[0], [p if not isinstance(p, Sym) else [p, t] for p, t in zip(v[1], ty[1])], v[2]], ln)
        return typed(ty, v)

    def seq(self, stmts, i, env, mode, k, ret):
        if i == len(stmts):
            return k(env) if k else S("unit")
        st, last = stmts[i], i == len(stmts) - 1
        kind, ln = st[0], st[-1]
        self.step()
        nxt = lambda env2: self.seq(stmts, i + 1, env2, mode, k, ret)
        if kind in ("let", "var"):
            _, name, ty, val, _ = st
            v = self.declared(ty, self.E(val, env), ln)
            core, blk = self.declare(name, kind, ln, env)
            return mark(let(core, v, nxt({**env, name: V(core, kind, ty, blk)})), ln)
        if kind == "assign":
            _, name, val, _ = st
            if last and mode == "value" and isinstance(val[1], Method) and (ret is None or self.fn_ret != "Unit"): return self.E(val, env)
            if name not in env and mode == "var": return nxt(env)  # `slice_for` left the variable out: what is wanted here does not need it (v0.106)
            if name not in env: raise unknown_variable(name, ln)
            if env[name].kind != "var":
                raise err(f"cannot assign to '{name}': it is not a var", ln, fix=f"declare it with: var {name} = ...")
            core = self.fresh(name)
            return mark(let(core, typed(env[name].ty, self.E(val, env)), nxt({**env, name: V(core, "var", env[name].ty, env[name].blk)})), ln)
        if kind == "return":
            if ret is None or ret.ret is None: raise err("return is only allowed in a function body", ln) if self.fn_ret is None else err(
                "this `return` is in the middle of an expression", ln, fix="compute the value first: `let v = match ... { ..., _ => return x }`, then use v")
            return ret.ret(self.E(st[1], env), env)
        if kind in ("break", "continue"):
            h = ret.brk if (ret and kind == "break") else ret.cont if ret else None
            if h is None: raise err(f"{kind} outside a loop", ln)
            return h(env)
        if kind == "expr" and st[1][0] in ("if", "match"):
            return self.branch(st[1], stmts, i, env, mode, k, ret, last)
        if kind == "expr":
            e = st[1]
            if mode == "value" and last: return self.E(e, env)
            is_fail = e[0] == "call" and e[1] == "fail"
            if mode == "var" and not is_fail: return nxt(env)
            return mark([S("do"), self.E(e, env), nxt(env)], ln)
        if kind == "while": return self.while_(st, stmts, i, env, mode, k, ret)
        if kind == "for": return self.for_(st, stmts, i, env, mode, k, ret)
        raise err(f"unsupported statement {kind}", ln)

    def branch(self, e, stmts, i, env, mode, k, ret, last):
        ln = e[-1]
        if e[0] == "if":
            parts = [(None, e[2]), (None, e[3] or [])]
            build = lambda vals: [S("if"), self.E(e[1], env), vals[0], vals[1]]
        else:
            parts = [(arm, arm[2]) for arm in e[2]]
            build = lambda vals: [S("match"), self.E(e[1], env)] + vals

        def sub(arm, body, md, kk, want=None):
            if arm is None: return self.block(body, env, md, kk, ret, want)
            return self.arm((arm[0], arm[1], body, arm[3]), env, md, kk, ret, want)
        if last or contains_exit([("expr", e, ln)], EXITS):  # tail position: each branch continues to the end
            if mode == "value" and e[0] == "if" and e[3] is None and not contains_exit(e[2], EXITS):
                return mark([S("do"), build([sub(a, b, "io", lambda en: S("unit")) for a, b in parts]), S("unit")], ln)
            return mark(build([sub(a, b, mode, k) for a, b in parts]), ln)
        # not in tail position: merge the variables the branches assign, keep their effects once
        names = [n for n in assigned([("expr", e, ln)]) if n in env and env[n].kind == "var"]
        has_fx = any(_has_effects(body) for _, body in parts)
        out_env, lets, whole = dict(env), [], None
        if self.once or impure_block([("expr", e, ln)]):  # one evaluation that yields every assigned variable
            if names:
                m = names[0] if len(names) == 1 else "merge"
                m = self.fresh(m)
                if self.once: whole = m  # the branch may fail, also where nothing reads the new values
                lets.append((m, build([sub(a, b, "io", lambda en: pack([S(en[n].core) for n in names])) for a, b in parts])))
                if len(names) > 1: INTERNAL.add(m)
                for n, v in zip(names, unpack(m, len(names))):
                    core = m if len(names) == 1 else self.fresh(n)
                    if len(names) > 1: lets.append((core, v))
                    out_env[n] = V(core, "var", env[n].ty, env[n].blk)
                names = []
            else: lets.append((None, build([sub(a, b, "io", lambda en: S("unit")) for a, b in parts])))
        elif mode != "var" and has_fx:
            lets.append((None, build([sub(a, b, "io", lambda en: S("unit")) for a, b in parts])))
        elif mode == "var" and any(_has_fail(body) for _, body in parts):
            lets.append((None, build([sub(a, b, "var", lambda en: S("unit")) for a, b in parts])))
        for n in names:
            core = self.fresh(n)
            lets.append((core, build([sub(a, b, "var", lambda en, n=n: S(en[n].core), n) for a, b in parts])))
            out_env[n] = V(core, "var", env[n].ty, env[n].blk)
        body = self.seq(stmts, i + 1, out_env, mode, k, ret)
        for name, val in reversed(lets):
            body = [S("do"), val, body] if name is None else [S("let"), S(name), val, body] if name == whole else let(name, val, body)
        return mark(body, ln)

    def infer_measure(self, cond, body, env, ln):
        if impure(cond): return S("_")  # a measure is evaluated on its own, and must be pure
        gaps, todo = [], [cond]
        while todo:
            c = todo.pop(0)
            if c[0] == "bin" and c[1] == "&&": todo[:0] = [c[2], c[3]]
            elif c[0] == "bin" and c[1] in ("<", "<=", ">", ">="):
                gaps.append((c[3], c[2], c[1]) if c[1] in ("<", "<=") else (c[2], c[3], c[1]))  # what must shrink, what must grow
        GUESSES.append(lambda keep, sides: mark(self.measure_of([(*gaps[k], *sides[k]) for k in keep], body), ln))
        return [GUESS, len(GUESSES) - 1] + [self.E(x, env) for g in gaps for x in g[:2]]

    def measure_of(self, gaps, body):
        if not gaps: return S("_")  # v0.94: accepted; the checker warns (W_TERMINATION_UNCHECKED), nothing is proved
        # v0.110: `i < a && j < b` needs both distances; until v0.109 only the first counted, and a correct merge stopped with E_DECREASES.
        moved = [g for g in gaps if toward(body, *map(reads, g[:2]))]
        moved = [g for g in moved if not looks_inside(list(g[:2]))] or moved or gaps[:1]
        # `0 <= i && i < n` bounds a variable on both sides: only the bound that it moves to counts, and with `i += d` nobody knows which one that is.
        each = [toward(body, *map(reads, g[:2])) for g in moved]
        away = [w for w in each if "apart" in w and "closer" not in w]
        if away and len(away) < len(moved):
            if any("by" in w for w in away): return S("_")
            moved = [g for g, w in zip(moved, each) if w not in away]
        # A loop that goes both ways (a queue that grows while it is read, `n = 3 * n + 1`) may well end, but no guess can show it. One that stands still
        # or only runs away keeps its measure: E_DECREASES names the line at once, where a test without a measure would run until its time is up.
        ways = toward(body, *(set().union(*(reads(g[i]) for g in moved)) for i in (0, 1)))
        if {"closer", "apart"} <= ways or "waits" in ways: return S("_")
        m = None
        for _, _, op, hi, lo in moved:
            d = [S("-"), hi, lo]
            if op in ("<=", ">="): d = [S("+"), d, 1]
            m = d if m is None else [S("+"), m, d]
        return m

    def while_(self, st, stmts, i, env, mode, k, ret, hide=(), prefix=()):
        """`prefix`: statements run at the start of every iteration before the body (used by for loops)."""
        _, cond, invs, dec, body, ln = st
        body = list(prefix) + body
        names = [n for n in assigned(body) if n in env]
        for n in names:
            if env[n].kind != "var":
                raise err(f"cannot assign to '{n}' inside the loop: it is not a var", ln,
                          fix=f"declare it with: var {n} = ...")
        has_ret = contains_return(body)
        has_brk = contains_exit(body, ("break",))
        body = push_returns(expand_iassign(body, self), step=self.step)
        has_fx = mode != "var" and _has_effects(body)  # in var mode the effects already happened, in the io pass
        lenv, lvars = dict(env), []
        for n in names:
            core = self.fresh(n)
            lvars.append((core, env[n].ty if env[n].ty is not None else S("_"), S(env[n].core), n))
            lenv[n] = V(core, "var", env[n].ty, env[n].blk)
        done = ret_v = io = brk = None
        if has_ret:
            done, ret_v = self.fresh("done"), self.fresh("ret")
            lvars += [(done, S("Bool"), False, None), (ret_v, [S("Option"), self.fn_ret], [S("None")], None)]
        if has_brk:
            brk = self.fresh("brk")
            lvars.append((brk, S("Bool"), False, None))
        if has_fx:
            io = self.fresh("io")
            lvars.insert(0, (io, S("Unit"), S("unit"), None))
        INTERNAL.update(x for x in (done, ret_v, brk, io) if x)
        c = self.E(cond, lenv)
        until = [S("not"), c]
        flags = [S(x) for x in (done, brk) if x]
        if flags: until = [S("or")] + flags + [until]
        measure = self.E(dec, lenv) if dec is not None else self.infer_measure(cond, body, lenv, ln)
        # straight-line prefix of the body -> `with` bindings shared by all next values
        withs, wenv, j, direct = [], dict(lenv), 0, {}
        prefix_len = 0
        while prefix_len < len(body) and body[prefix_len][0] in ("let", "var", "assign"): prefix_len += 1
        while j < len(body) and body[j][0] in ("let", "var", "assign"):
            s2 = body[j]
            later = body[j + 1:]
            if s2[0] == "assign" and s2[1] in lenv and prefix_len == len(body) and not impure(s2[2]) \
                    and not calls_any(s2[2], Translator.failing, Translator.failing_ext) \
                    and not any(s2[1] in reads(x) or (x[0] == "assign" and x[1] == s2[1]) for x in later):
                direct[s2[1]] = self.E(s2[2], wenv)  # last update, read by nothing after: the next value itself
            elif s2[0] == "assign" and s2[1] not in wenv: pass  # this translation is for another variable, and slice_for left this one out (v0.105)
            elif s2[0] == "assign":
                core = self.fresh(s2[1]); withs.append([S(core), typed(wenv[s2[1]].ty, self.E(s2[2], wenv))])
                wenv[s2[1]] = V(core, "var", wenv[s2[1]].ty, wenv[s2[1]].blk)
            else:
                v = self.declared(s2[2], self.E(s2[3], wenv), s2[-1])
                core, blk = self.declare(s2[1], s2[0], s2[-1], wenv)
                withs.append([S(core), v]); wenv[s2[1]] = V(core, s2[0], s2[2], blk)
            j += 1
        rest = body[j:]
        exits_rest = contains_exit(rest, EXITS)
        rest_assigned = set(assigned(rest))
        lookup = {core: n for core, _, _, n in lvars if n is not None}

        def handlers(var):
            """Exit context while computing the next value of loop variable `var`."""
            cur = lambda en: S(en[lookup[var]].core) if var in lookup else S(var)
            if var == io:
                unit = lambda *a: S("unit")
                return Exit(ret=unit, brk=unit, cont=unit)
            return Exit(ret=lambda e, en: True if var == done else [S("Some"), e] if var == ret_v else cur(en),
                        brk=lambda en: True if var == brk else cur(en),
                        cont=lambda en: cur(en))
        nexts, once = [], {}
        if self.once or impure_block(rest):
            todo = [core for core, _, _, n in lvars if core != io and (exits_rest or n in rest_assigned)]
            if todo or exits_rest:  # one evaluation of the rest of the body, for all next values
                value = lambda var, en: S(en[lookup[var]].core) if var in lookup else S(var)
                exits = [handlers(v) for v in todo]
                m = self.fresh("merge")
                INTERNAL.add(m)
                withs.append([S(m), self.block(rest, wenv, "io", lambda en: pack([value(v, en) for v in todo]), Exit(
                    ret=lambda e, en: pack([x.ret(e, en) for x in exits]), brk=lambda en: pack([x.brk(en) for x in exits]),
                    cont=lambda en: pack([x.cont(en) for x in exits])))])
                once = dict(zip(todo, unpack(m, len(todo))))
                if io: once[io] = S("unit")
        for core, _, _, n in lvars:
            if core in once:
                nexts.append(once[core]); continue
            if n in direct and n not in rest_assigned:
                nexts.append(direct[n]); continue
            if core == io:
                nexts.append(self.block(rest, wenv, "io", lambda en: S("unit"), handlers(core)))
            elif not exits_rest and (n is None or n not in rest_assigned):
                nexts.append(S(wenv[n].core) if n is not None else S(core))
            else:
                kk = (lambda en, n=n: S(en[n].core)) if n is not None else (lambda en, c2=core: S(c2))
                nexts.append(self.block(rest, wenv, "var", kk, handlers(core), n))
        after = {nm: v for nm, v in lenv.items() if nm not in hide}
        result = self.seq(stmts, i + 1, after, mode, k, ret)
        if has_ret:
            if ret is None or ret.ret is None: raise err("return is only allowed in a function body", ln) if self.fn_ret is None else err(
                "this `return` is in the middle of an expression", ln, fix="compute the value first: `let v = match ... { ..., _ => return x }`, then use v")
            r = self.fresh("r")
            result = [S("match"), S(ret_v), [S("case"), [S("Some"), S(r)], ret.ret(S(r), after)],
                      [S("case"), [S("None")], result]]
        if not lvars:  # a loop that changes nothing: still runs (for its termination/invariant checks)
            dummy = self.fresh("tick")
            lvars.append((dummy, S("Unit"), S("unit"), None)); nexts.append(S("unit"))
        form = [S("loop"), [S("vars")] + [[S(cn), t, init] for cn, t, init, _ in lvars]]
        if invs: form.append([S("invariant")] + [self.E(x, lenv) for x in invs])
        form += [[S("decreases"), measure], [S("until"), until]]
        if withs: form.append([S("with")] + withs)
        form += [[S("next")] + nexts, [S("result"), result]]
        return mark(form, ln)

    def for_(self, st, stmts, i, env, mode, k, ret):
        """for x in a..b / for x in xs  ->  a counter loop whose iteration starts with `let x = ...; counter += 1`,
        so `continue` can skip the rest of the body without skipping the increment."""
        _, var, a, b, invs, body, ln = st
        if var in assigned(body): raise err(f"cannot assign to the loop variable '{var}'", ln)
        self.n += 1
        n = self.n
        ctr, end, coll = f"for_k{n}", f"for_end{n}", f"for_xs{n}"
        INTERNAL.update((ctr, end, coll))
        L = lambda nm: ("name", nm, ln)
        if b is None:  # for x in xs
            pre = [("let", coll, a), ("let", end, ("call", Builtin("len"), [(None, L(coll))], ln)), ("var", ctr, ("num", 0, ln))]
            item = ("index", L(coll), L(ctr), ln)
        else:
            pre = [("let", end, b), ("var", ctr, a)]
            if a[0] not in ("num", "name") and b[0] not in ("num", "name"): pre.reverse()  # both may fail or have an effect: the start comes first (v0.105)
            item = L(ctr)
        DECL.setdefault(("let", var, ln), DECL.get(("for", var, ln)))
        prefix = [("let", var, None, item, ln), ("assign", ctr, ("bin", "+", L(ctr), ("num", 1, ln), ln), ln)]
        wh = ("while", ("bin", "<", L(ctr), L(end), ln), invs, None, body, ln)
        env2, out_lets = dict(env), []
        for kind, nm, val in pre:
            out_lets.append((nm, self.E(val, env2)))
            env2[nm] = V(nm, kind)
        core = self.while_(wh, stmts, i, env2, mode, k, ret, hide=(ctr, end, coll), prefix=prefix)
        for nm, v in reversed(out_lets): core = [S("let"), S(nm), v, core]
        return mark(core, ln)


def _has_effects(stmts):
    for i, st in enumerate(stmts):
        if st[0] in ("let", "var") and st[1] not in reads(stmts[i + 1:]) and calls_any(
                st[3], Translator.failing, Translator.failing_ext): return True  # `let ok = check(x)` may fail
        if st[0] == "expr" and st[1][0] not in ("if", "match"): return True
        if st[0] == "expr" and st[1][0] == "if" and (_has_effects(st[1][2]) or _has_effects(st[1][3] or [])): return True
        if st[0] == "expr" and st[1][0] == "match" and any(_has_effects(a[2]) for a in st[1][2]): return True
        if st[0] in ("while", "for") and _has_effects(st[4] if st[0] == "while" else st[5]): return True
    return False


def _has_fail(stmts):
    for st in stmts:
        if st[0] == "expr" and st[1][0] == "call" and st[1][1] == "fail": return True
        if st[0] == "expr" and st[1][0] == "if" and (_has_fail(st[1][2]) or _has_fail(st[1][3] or [])): return True
        if st[0] == "expr" and st[1][0] == "match" and any(_has_fail(a[2]) for a in st[1][2]): return True
    return False


def _suggest(name, cands):
    import difflib
    m = difflib.get_close_matches(name, cands, n=1)
    return f"did you mean '{m[0]}'?" if m else None


def core_name(name): return name + "__0" if name in CORE_RESERVED else name


def reset_lines(): LINES.clear(); MARKED.clear(); ITEM_LINES.clear()


def item_key(kind, name, prefix=None):
    """The head of a diagnostic path: fn:NAME, and in an imported module fn:MODULE.NAME or test:MODULE:NAME."""
    return f"{kind}:{name}" if not prefix else f"{kind}:{prefix}{':' if kind == 'test' else '.'}{name}"


def translate(src, effects_of=lambda module: {}, prefix=None, keep_lines=False):
    """Surface source -> list of core top-level forms. `effects_of(module)` gives the declared effects
    ({function: set}) of an imported module. `keep_lines`: the module is part of a program (load_file), so the
    lines of the modules translated before it stay valid; `prefix` is its name there."""
    Translator.cv_n = 0
    if not keep_lines: reset_lines()
    DECL.clear(); PARENT.clear(); PARENT[0] = None
    ERRS.clear(); NOTES.clear()
    items = Parser(src).program()
    if len(ERRS) == 1:  # v0.106: with its own code and fix
        e = ERRS[0]; e.d["syntax_errors"] = [dict(e.d)]; raise e
    if ERRS:  # one-pass reporting: every recovered parse error in a single message
        msg = f"{len(ERRS)} syntax errors:\n" + "\n".join(
            f"line {e.d.get('line', '?')}: {e.d['message']}"
            + (f"  (fix: {e.d['fix']})" if e.d.get("fix") else "") for e in ERRS)
        e = AxError("E_SYNTAX", msg, f"line:{ERRS[0].d.get('line', 1)}")
        e.d["line"] = ERRS[0].d.get("line", 1)
        e.d["syntax_errors"] = [x.d for x in ERRS]
        raise e
    own = {}
    for it in items:
        # ToDo R10 (v0.75): a fn item's line is it[6] (it[-1] is the optional tparams list since v0.66)
        if it[0] in ("fn", "test", "type"):
            key, line = item_key(it[0], it[1], prefix), it[6] if it[0] == "fn" else it[3]
            if it[0] != "test" and key in own:  # v0.99: with both lines
                e = AxError("E_DUPLICATE", f"{it[0]} '{key.partition(':')[2]}' defined twice, on lines {own[key]} and {line}", key, fix="remove or rename one of them")
                e.d["line"] = line; raise e
            own[key] = ITEM_LINES[key] = line
    Translator.user_fns = {core_name(it[1]) for it in items if it[0] == "fn"}
    Translator.fn_names = {it[1]: core_name(it[1]) for it in items if it[0] == "fn"}
    Translator.fn_params = {it[1]: {p: core_name(p) for p, _ in it[2]} for it in items if it[0] == "fn"}
    Translator.ctors = {c for it in items if it[0] == "type" for c, _ in it[2]}
    Translator.modules = {it[1] for it in items if it[0] == "import"}
    effs = {it[1]: {"fail" if isinstance(x, list) else x for x in it[4]["effects"]} for it in items if it[0] == "fn"}
    ext = {(m, f): fx for m in Translator.modules for f, fx in effects_of(m).items()}
    Translator.impure = {f for f, fx in effs.items() if fx - {"fail"}} | (IO_BUILTINS - set(effs))
    Translator.failing = {f for f, fx in effs.items() if "fail" in fx}
    Translator.impure_ext = {k for k, fx in ext.items() if fx - {"fail"}}
    Translator.failing_ext = {k for k, fx in ext.items() if "fail" in fx}
    Translator.merges = set()
    forms = []
    for it in items:
        if it[0] == "module": forms.append([S("module"), S(it[1])])
        elif it[0] == "import": forms.append([S("import"), S(it[1])])
        elif it[0] == "assume": forms.append(mark([S("assume"), Str(it[1])], it[2]))
        elif it[0] == "type":
            f = [S("type"), S(it[1])]
            if len(it) > 4 and it[4]:  # v0.66: type Tree<T> = ...
                f.append([S("type-params")] + [S(tp) for tp in it[4]])
            f += [[S(c)] + [[S(fn), t] for fn, t in fs] for c, fs in it[2]]
            for c, x, ln in it[5] if len(it) > 5 else ():  # v0.109: (invariant CTOR EXPR)
                env = {p: V(p, "param", t, 0) for p, t in dict(it[2])[c]}
                f.append(mark([S("invariant"), S(c), Translator(fn_ret="Bool", inner=False).E(x, env)], ln))
            forms.append(mark(f, it[3]))
        elif it[0] == "test":
            e = small_enough(lambda tr: tr.block(keep_unread(join_exits(leave_early(it[2], tr), "Unit")), {}, "value", None, None))
            if it[4]: e = [S("fails"), S(it[4]), e]  # ToDo R8: expected-failure test
            forms.append(mark([S("test"), S(it[1]), *([[S("replay"), Str(it[5])]] if it[5] else []), e], it[3]))
        else:
            _, name, params, rett, cl, body, ln = it[:7]
            tparams = it[7] if len(it) > 7 else []
            tr = Translator(fn_ret=rett, inner=cl.get("inner", False))
            env = {p: V(core_name(p), "param", t, 0) for p, t in params}
            if "result" not in env: env_c = env
            effects = []
            for x in cl["effects"]:
                effects.append([S("fail"), x[1]] if isinstance(x, list) else S(x))
            f = [S("fn"), S(core_name(name))]
            if cl.get("pub"): f.append([S("pub")])
            if tparams:
                f.append([S("type-params")] + [S(tp) if isinstance(tp, str) else [S(tp[0])] + [S(c) for c in tp[1]]
                                               for tp in tparams])
            f += [[S("params")] + [[S(core_name(p)), t] for p, t in params],
                  [S("returns"), rett], [S("effects")] + effects]
            if cl["requires"]: f.append([S("requires")] + [tr.E(x, env) for x in cl["requires"]])
            if cl["ensures"]: f.append([S("ensures")] + [tr.E(x, env) for x in cl["ensures"]])
            if cl["fails"]: f.append([S("fails")] + [tr.E(x, env) for x in cl["fails"]])
            if cl["domain"]: f.append([S("domain")] + [[S(core_name(p)), lo, hi] for p, lo, hi in cl["domain"]])
            if cl["assumes"]: f.append([S("assumes")] + [Str(x) for x in cl["assumes"]])
            if cl["doc"]: f.append([S("doc"), Str(cl["doc"])])
            n0 = tr.n

            def to_core(tr):
                tr.n = n0  # names go on where those of the contracts end
                stmts = leave_early(body, tr)
                if tr.once: stmts = leave_loops(stmts, rett)
                return tr.block(keep_unread(join_exits(stmts, rett), [p for p, _ in params], rett != "Unit"), env, "value", None, Exit(ret=lambda e, en: e))
            f.append([S("body"), small_enough(to_core, fn_ret=rett, inner=cl.get("inner", False))])
            forms.append(mark(f, ln))
    return [merge_type(n) for n in sorted(Translator.merges)] + forms
