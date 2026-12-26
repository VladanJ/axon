"""Axon surface syntax (.axs): a familiar, Rust/Python-like notation that translates to core Axon.

The core language (S-expressions) stays the canonical, hashed, verified form; this module only parses
surface text and translates it. Mutable-looking code is translated to immutable core constructs:
`var` + assignment become fresh bindings (SSA), `while`/`for` become the verified `loop` form (with
the termination measure inferred), and `return` inside a loop becomes an exit flag.
"""
import re
from axon import Sym, Str, AxError, U64, RESERVED as CORE_RESERVED, u64_literal, FAILS, LIB, WORLD

LIB_NAMES = LIB | set(WORLD)
KEYWORDS = {"fn", "let", "var", "if", "else", "while", "for", "in", "return", "break", "continue", "match", "type",
            "test", "requires",
            "ensures", "invariant", "decreases", "domain", "effects", "doc", "true", "false", "forall", "exists",
            "module"}
OPS = ["??", "..", "==", "!=", "<=", ">=", "&&", "||", "->", "=>", "+=", "-=", "*=", ",", ":", ";", "(", ")", "[", "]",
       "{", "}", "|", "&", "^", "~", ".", "+", "-", "*", "/", "%", "<", ">", "=", "!"]
CONTINUE_AFTER = {"+", "-", "*", "/", "%", "==", "!=", "<", "<=", ">", ">=", "&&", "||", "=", "+=", "-=", "*=", ",",
                  "(", "[", "{", "->", "=>", ":", ".", "|", "..", "&", "^"}
ESC = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "'": "'", "0": "\0"}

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


def lex(src):
    toks, i, line, depth = [], 0, 1, 0
    while i < len(src):
        c = src[i]
        if c == "\n":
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
        elif c.isdigit():
            u64_at = lambda j: src.startswith("u64", j) and not (j + 3 < len(src) and (src[j + 3].isalnum() or src[j + 3] == "_"))
            if src.startswith("0x", i) or src.startswith("0X", i):
                j = i + 2
                while j < len(src) and (src[j] in "0123456789abcdefABCDEF" or src[j] == "_"): j += 1
                if u64_at(j):
                    toks.append(("NUM", u64_literal(src[i:j], line, "E_SYNTAX"), line)); i = j + 3
                else:
                    toks.append(("NUM", int(src[i:j].replace("_", ""), 16), line)); i = j
            elif (m := _U64_DEC.match(src, i)):
                toks.append(("NUM", u64_literal(m.group(0)[:-3], line, "E_SYNTAX"), line)); i += len(m.group(0))
            else:
                j = i
                while j < len(src) and (src[j].isdigit() or src[j] == "_"): j += 1
                is_float = False
                if j < len(src) and src[j] == "." and j + 1 < len(src) and src[j + 1].isdigit():
                    is_float = True
                    j += 1
                    while j < len(src) and (src[j].isdigit() or src[j] == "_"): j += 1
                if j < len(src) and src[j] in "eE":
                    k = j + 1
                    if k < len(src) and src[k] in "+-": k += 1
                    if k < len(src) and src[k].isdigit():
                        is_float = True
                        j = k
                        while j < len(src) and src[j].isdigit(): j += 1
                val = src[i:j].replace("_", "")
                if is_float and float(val) in (float("inf"), float("-inf")):
                    raise err(f"float literal {src[i:j]} is out of range (beyond ±1.8e308)", line,
                              fix="use a finite literal")
                toks.append(("NUM", float(val) if is_float else int(val), line)); i = j
        elif c.isalpha() or c == "_":
            j = i
            while j < len(src) and (src[j].isalnum() or src[j] == "_"): j += 1
            w = src[i:j]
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

class Parser:
    def __init__(self, src):
        self.t, self.p, self.stack, self.nblk = lex(src), 0, [0], 0
        self.imported = set()  # ToDo R6: module names imported so far (nullary qualified ctors)
        self.assumes, self.nholes = [], 0  # v0.94: `assume "..."` of the current item; holes so far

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
            raise err(f"expected {want}, found {got}", tk[2])
        self.p += 1
        return tk

    def nl(self):
        while self.peek()[0] == "NL" or self.at(";"): self.p += 1

    def end_stmt(self):
        if self.at("}") or self.peek()[0] == "EOF": return
        if self.t[self.p - 1][1] == "}" and self.t[self.p - 1][0] == "OP": self.nl(); return  # `if c { ... } next`
        if self.peek()[0] != "NL" and not self.at(";"):
            raise err(f"unexpected {self.peek()[1]!r} (one statement per line, or separate with ';')", self.line())
        self.nl()

    def at_assume(self):
        """`assume "text"` (v0.94); `assume` is an ordinary name everywhere else."""
        return self.peek()[:2] == ("ID", "assume") and self.peek(1)[0] == "STR"

    def assume(self):
        self.eat()
        text = self.eat(kind="STR")[1]
        if text not in self.assumes: self.assumes.append(text)

    def no_tuples(self, what, ln):
        return err(f"Axon has no tuple {what}", ln, fix="declare a record: `type Pair { first: Int, second: Str }`, "
                   "build it with `Pair(first: a, second: b)` and read `p.first`")

    # ---- items
    def program(self):
        items = []
        self.nl()
        while self.peek()[0] != "EOF":
            try:
                items.append(self.item()); self.nl()
            except AxError:
                # skip to the next top-level item, so every item gets a chance to report its error
                while True:
                    if self.peek()[0] == "EOF": return items
                    if self.peek()[0] == "NL" or self.at(";"):
                        nxt = self.peek(1)
                        if nxt[0] == "EOF" or (nxt[0] in ("OP", "KW") and nxt[1] in
                                               ("module", "type", "fn", "test")) \
                                or (nxt[0] == "ID" and nxt[1] in ("import", "pub")) \
                                or (nxt[:2] == ("ID", "assume") and self.peek(2)[0] == "STR"):
                            self.p += 1
                            break
                    self.p += 1
        return items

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
        if self.peek()[:2] == ("ID", "pub") and self.t[self.p + 1][1] == "type":
            self.p += 1  # v0.97: types can always be imported; `pub type` is what Rust writers add
        if self.at("type"): return self.type_decl()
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
            self.eat(":"); return ("test", name, [("expr", self.expr(), ln)], ln, code, trace)
        raise err(f"expected fn, type, test or module, found {self.peek()[1]!r}", ln)

    def type_decl(self):
        ln = self.eat("type")[2]
        name = self.eat(kind="ID")[1]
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
            return ("type", name, [(name, fields)], ln, tparams)
        self.eat("=")
        ctors = []
        while True:
            self.nl()
            c = self.eat(kind="ID")[1]
            fields = []
            if self.at("("): self.eat("("); fields = self.fields(")"); self.eat(")")
            ctors.append((c, fields))
            if not self.at("|"): break
            self.eat("|")
        return ("type", name, ctors, ln, tparams)

    def fields(self, close):
        out = []
        while not self.at(close):
            n = self.eat(kind="ID")[1]; self.eat(":"); out.append((n, self.typ()))
            self.nl()
            if self.at(","): self.eat(","); self.nl()
        return out

    def typ(self):
        if self.at("("): raise self.no_tuples("types", self.line())
        name = self.eat(kind="ID")[1]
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
            pn = self.eat(kind="ID")[1]; self.eat(":"); params.append((pn, self.typ()))
            if self.at(","): self.eat(",")
        self.eat(")")
        ret = Sym("Unit")
        if self.at("->"): self.eat("->"); ret = self.typ()
        clauses = {"requires": [], "ensures": [], "effects": [], "domain": [], "doc": None}
        self.nl()
        while not self.at("{"):
            kw = self.peek()
            if self.at("requires") or self.at("ensures"):
                self.eat(); clauses[kw[1]].append(self.expr())
            elif self.at("effects"):
                self.eat()
                while self.peek()[0] == "ID":
                    eff_name = self.eat()[1]
                    if eff_name == "fail" and self.peek()[0] == "ID":
                        clauses["effects"].append([S("fail"), self.typ()])
                    else:
                        clauses["effects"].append(eff_name)
                    if self.at(","): self.eat(",")
            elif self.at("domain"):
                self.eat(); pn = self.eat(kind="ID")[1]; self.eat("in")
                lo = self.signed_int(); self.eat(".."); hi = self.signed_int()
                clauses["domain"].append((pn, lo, hi))
            elif self.at_assume(): self.assume()
            elif self.at("doc"):
                self.eat(); clauses["doc"] = self.eat(kind="STR")[1]
            else:
                raise err(f"expected requires/ensures/effects/domain/assume/doc or '{{', found {kw[1]!r}", kw[2])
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
        self.eat("{"); self.nl()
        b = self.open_scope()
        for d in decls: self.decl(*d)
        stmts = []
        while not self.at("}"):
            if self.peek()[0] == "EOF":
                raise err("expected '}', found end of file", self.line())
            try:
                if self.at_assume(): self.assume()  # hoisted to the function: it has no runtime effect
                else: stmts.append(self.stmt())
                self.end_stmt()
            except AxError:
                # skip to the next statement, so every statement gets a chance to report its error
                while self.peek()[0] not in ("NL", "EOF") and not self.at("}") and not self.at(";"):
                    self.p += 1
                if self.peek()[0] == "EOF" or self.at("}"):
                    break
                self.nl()
        self.eat("}")
        self.close_scope()
        return stmts

    def stmt(self):
        ln = self.line()
        if self.at("let") or self.at("var"):
            kind = self.eat()[1]
            if self.at("("): raise self.no_tuples("patterns", ln)
            name = self.eat(kind="ID")[1]
            if kind == "let" and name == "mut" and self.peek()[0] == "ID":  # v0.94: the Rust habit
                kind, name = "var", self.eat()[1]
                note("W_RUST_SYNTAX", ln, f"`let mut {name}` was read as `var {name}`", f"write `var {name} = ...`")
            ty = None
            if self.at(":"): self.eat(":"); ty = self.typ()
            self.eat("=")
            self.decl(kind, name, ln)
            return (kind, name, ty, self.expr(), ln)
        if self.at("break") or self.at("continue"):
            return (self.eat()[1], ln)
        if self.at("return"):
            self.eat()
            if self.at("}") or self.peek()[0] == "NL": return ("return", ("unit", ln), ln)
            return ("return", self.expr(), ln)
        if self.at("while"):
            self.eat(); cond = self.expr()
            inv, dec = [], None
            self.nl()
            while self.at("invariant") or self.at("decreases"):
                if self.eat()[1] == "invariant": inv.append(self.expr())
                else: dec = self.expr()
                self.nl()
            return ("while", cond, inv, dec, self.block(), ln)
        if self.at("for"):
            self.eat(); var = self.eat(kind="ID")[1]; self.eat("in")
            a = self.expr()
            b = None
            if self.at(".."): self.eat(".."); b = self.expr()
            inv = []
            self.nl()
            while self.at("invariant"): self.eat(); inv.append(self.expr()); self.nl()
            return ("for", var, a, b, inv, self.block(decls=[("for", var, ln)]), ln)
        e = self.expr()
        if self.at("=") or self.at("+=") or self.at("-=") or self.at("*="):
            op = self.eat()[1]
            rhs = self.expr()
            if op != "=": rhs = ("bin", op[0], e, rhs, ln)
            if e[0] == "name": return ("assign", e[1], rhs, ln)
            if e[0] == "index" and e[1][0] == "name":
                return ("iassign", e[1][1], e[2], rhs, ln)
            raise err("can only assign to a variable or an element xs[i] of a variable", ln)
        if e[0] == "mcall" and e[2] in ("push", "pop") and e[1][0] == "name":  # xs.push(v) as a statement
            return ("assign", e[1][1], ("call", Method(e[2]), [(None, e[1])] + e[3], ln), ln)
        return ("expr", e, ln)

    # ---- expressions
    def expr(self):
        if self.at("forall") or self.at("exists"):
            ln = self.line(); q = self.eat()[1]; v = self.eat(kind="ID")[1]; self.eat("in")
            a = self.binary(0); self.eat(".."); b = self.binary(0); self.eat(":")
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
        while self.peek()[0] == "OP" and self.peek()[1] in self.PREC[lvl]:
            op, ln = self.eat()[1], self.line()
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
        if self.at("~"): self.eat(); return ("bitnot", self.unary(), ln)
        return self.postfix(self.primary())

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
                self.eat(); m = self.eat(kind="ID")[1]
                if self.at("("):
                    e = ("mcall", e, m, self.args(), ln)
                elif e[0] == "name" and e[1] in self.imported and m[:1].isupper():
                    e = ("call", f"{e[1]}.{m}", [], ln)  # ToDo R6: a nullary qualified ctor
                else:
                    e = ("field", e, m, ln)
            elif self.at("["):
                self.eat("["); i = self.expr(); self.eat("]"); e = ("index", e, i, ln)
            elif self.at("("):  # ToDo P1-4 part 2: calling a computed function value, f(1)(2)
                e = ("callv", e, self.args(), ln)
            else:
                return e

    def primary(self):
        tk = self.peek(); ln = tk[2]
        if tk[0] == "NUM": self.eat(); return ("num", _i64_lit(tk[1], ln), ln)
        if tk[0] == "STR": self.eat(); return ("str", tk[1], ln)
        if self.at("true") or self.at("false"): self.eat(); return ("bool", tk[1] == "true", ln)
        if tk[0] == "ID":
            self.eat()
            if self.at("("): return ("call", tk[1], self.args(), ln)
            return ("name", tk[1], ln)
        if self.at("("):
            self.eat("(")
            if self.at(")"): self.eat(")"); return ("unit", ln)
            e = self.expr()
            if self.at(","): raise self.no_tuples("values", ln)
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
            while not self.at("|"):
                pn_ = self.eat(kind="ID")[1]
                if self.at(":"):  # ToDo P1-4 part 2: a typed parameter |x: Int|
                    self.eat(":"); ps.append((pn_, self.typ()))
                else:
                    ps.append(pn_)
                if self.at(","): self.eat(",")
            self.eat("|")
            self.open_scope()
            for p_ in ps: self.decl("lambda", p_ if isinstance(p_, str) else p_[0], ln)
            body = self.block() if self.at("{") else [("expr", self.expr(), ln)]
            self.close_scope()
            return ("lambda", ps, body, ln)
        if self.at("if"):
            self.eat(); c = self.expr(); a = self.block()
            b = None
            save = self.p
            self.nl()
            if self.at("else"):
                self.eat()
                b = [("expr", self.primary(), self.line())] if self.at("if") else self.block()
            else:
                self.p = save
            return ("if", c, a, b, ln)
        if self.at("match"):
            self.eat(); s = self.expr(); self.eat("{"); self.nl()
            arms = []
            while not self.at("}"):
                aln = self.line()
                ctor = self.eat(kind="ID")[1]
                if self.at("."):  # ToDo R6: a qualified pattern ctor: `mod.Ctor(x) => ...`
                    self.eat("."); ctor = f"{ctor}.{self.eat(kind='ID')[1]}"
                binders = []
                if self.at("("):
                    self.eat("(")
                    while not self.at(")"):
                        binders.append(self.eat(kind="ID")[1])
                        if self.at(","): self.eat(",")
                    self.eat(")")
                self.eat("=>")
                self.open_scope()
                for b_ in binders: self.decl("arm", b_, aln)
                body = self.block() if self.at("{") else [self.stmt()]
                self.close_scope()
                arms.append((ctor, binders, body, aln))
                self.nl()
                if self.at(","): self.eat(","); self.nl()
            self.eat("}")
            return ("match", s, arms, ln)
        what = "end of line" if tk[0] == "NL" else repr(tk[1])
        raise err(f"expected an expression, found {what}", ln)


# ------------------------------------------------------------------ translation to core

BINOP = {"+": "+", "-": "-", "*": "*", "/": "fdiv", "%": "rem", "==": "=", "<": "<", "<=": "<=", ">": ">",
         ">=": ">=", "&&": "and", "||": "or", "&": "&", "|": "|", "^": "^"}


class V:
    """A surface name in scope: its current core name, kind (let/var/param/...), optional core type, and the
    source block that declared it (for the no-shadowing rule)."""
    def __init__(self, core, kind, ty=None, blk=None): self.core, self.kind, self.ty, self.blk = core, kind, ty, blk


class Exit:
    """What return / break / continue produce in the current translation context."""
    def __init__(self, ret=None, brk=None, cont=None): self.ret, self.brk, self.cont = ret, brk, cont


def mark(node, line):
    if isinstance(node, list):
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


def push_returns(stmts):
    """Move the statements after a branching statement that may return into its non-returning branches,
    so every `return` ends up in tail position."""
    out = []
    for i, st in enumerate(stmts):
        if st[0] == "expr" and st[1][0] in ("if", "match") and contains_exit([st], EXITS) and i < len(stmts) - 1:
            rest = stmts[i + 1:]
            e = st[1]
            if e[0] == "if":
                a = e[2] if terminates(e[2]) else e[2] + rest
                b0 = e[3] or []
                b = b0 if terminates(b0) else b0 + rest
                out.append(("expr", ("if", e[1], push_returns(a), push_returns(b), e[4]), st[2]))
            else:
                arms = [(c, bs, push_returns(body if terminates(body) else body + rest), ln) for c, bs, body, ln in e[2]]
                out.append(("expr", ("match", e[1], arms, e[3]), st[2]))
            return out
        if st[0] == "expr" and st[1][0] == "if":
            e = st[1]; st = ("expr", ("if", e[1], push_returns(e[2]), push_returns(e[3]) if e[3] else None, e[4]), st[2])
        out.append(st)
    return out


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

    def named(e): return e[0] == "name" or e[0] == "call" and "." in e[1] and not e[2]  # a variable or a constructor without fields, also `module.Leaf`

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
                at = 4 if k == "while" else 5; body = st[at]; inside = live | uses(st, set()) - declared(body, set())
                p = next((i for i, x in enumerate(body) if x[0] not in ("let", "var", "assign", "iassign")), len(body))  # these are translated once, for all
                then = block(body[p:], inside, inside, False, False, False)[0]
                if not full and not _has_effects(then) and not contains_return(body) and not set(assigned([st])) & live: then = [effect(st), *then]
                new = [tuple([nested(x) for x in body[:p]] + then if i == at else nested(y) for i, y in enumerate(st))]; live = inside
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


class Translator:
    user_fns, ctors, fn_names, fn_params = set(), set(), {}, {}
    impure, impure_ext, failing, failing_ext, merges = set(), set(), set(), set(), set()

    def __init__(self, fn_ret=None):
        self.n, self.fn_ret = 0, fn_ret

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
        if k == "typedlike": return typed(env[e[1]].ty if e[1] in env else None, self.E(e[2], env))
        if k == "hole": return [S("??"), e[1] if e[1] is not None else S("_"), e[2]]
        if k == "name":
            if e[1] == "None" or (e[1] in Translator.ctors and e[1] not in env): return [S(e[1])]
            if e[1] in env: return S(env[e[1]].core)
            if e[1] == "result": return S("result")
            if e[1] in Translator.fn_names:  # ToDo P1-4 part 2: a function used as a value
                return S(Translator.fn_names[e[1]])
            raise err(f"unknown name '{e[1]}'", e[2], code="E_UNBOUND", fix=_suggest(e[1], list(env)))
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
        stmts = push_returns(expand_iassign(stmts, self))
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
        nxt = lambda env2: self.seq(stmts, i + 1, env2, mode, k, ret)
        if kind in ("let", "var"):
            _, name, ty, val, _ = st
            v = self.declared(ty, self.E(val, env), ln)
            core, blk = self.declare(name, kind, ln, env)
            return mark(let(core, v, nxt({**env, name: V(core, kind, ty, blk)})), ln)
        if kind == "assign":
            _, name, val, _ = st
            if last and mode == "value" and isinstance(val[1], Method) and (ret is None or self.fn_ret != "Unit"): return self.E(val, env)
            if name not in env: raise unknown_variable(name, ln)
            if env[name].kind != "var":
                raise err(f"cannot assign to '{name}': it is not a var", ln, fix=f"declare it with: var {name} = ...")
            core = self.fresh(name)
            return mark(let(core, typed(env[name].ty, self.E(val, env)), nxt({**env, name: V(core, "var", env[name].ty, env[name].blk)})), ln)
        if kind == "return":
            if ret is None or ret.ret is None: raise err("return is only allowed in a function body", ln)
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
        out_env, lets = dict(env), []
        if impure_block([("expr", e, ln)]):  # one evaluation that yields every assigned variable
            if names:
                m = names[0] if len(names) == 1 else "merge"
                m = self.fresh(m)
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
            body = [S("do"), val, body] if name is None else let(name, val, body)
        return mark(body, ln)

    def infer_measure(self, cond, env, ln):
        if impure(cond): return S("_")  # a measure is evaluated on its own, and must be pure
        c = cond
        while c[0] == "bin" and c[1] == "&&":
            for side in (c[2], c[3]):
                if side[0] == "bin" and side[1] in ("<", "<=", ">", ">="): c = side; break
            else: break
        if not (c[0] == "bin" and c[1] in ("<", "<=", ">", ">=")):
            return S("_")  # v0.94: accepted; the checker warns (W_TERMINATION_UNCHECKED), nothing is proved
        a, b = self.E(c[2], env), self.E(c[3], env)
        if c[1] in ("<", "<="): a, b = b, a
        m = [S("-"), a, b]
        return [S("+"), m, 1] if c[1] in ("<=", ">=") else m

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
        body = push_returns(expand_iassign(body, self))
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
        measure = self.E(dec, lenv) if dec is not None else self.infer_measure(cond, lenv, ln)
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
        if impure_block(rest):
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
            if ret is None or ret.ret is None: raise err("return is only allowed in a function body", ln)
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
            forms.append(mark(f, it[3]))
        elif it[0] == "test":
            tr = Translator()
            e = tr.block(keep_unread(it[2]), {}, "value", None, None)
            if it[4]: e = [S("fails"), S(it[4]), e]  # ToDo R8: expected-failure test
            forms.append(mark([S("test"), S(it[1]), *([[S("replay"), Str(it[5])]] if it[5] else []), e], it[3]))
        else:
            _, name, params, rett, cl, body, ln = it[:7]
            tparams = it[7] if len(it) > 7 else []
            tr = Translator(fn_ret=rett)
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
            if cl["domain"]: f.append([S("domain")] + [[S(core_name(p)), lo, hi] for p, lo, hi in cl["domain"]])
            if cl["assumes"]: f.append([S("assumes")] + [Str(x) for x in cl["assumes"]])
            if cl["doc"]: f.append([S("doc"), Str(cl["doc"])])
            f.append([S("body"), tr.block(keep_unread(body, [p for p, _ in params], rett != "Unit"), env, "value", None, Exit(ret=lambda e, en: e))])
            forms.append(mark(f, ln))
    return [merge_type(n) for n in sorted(Translator.merges)] + forms
