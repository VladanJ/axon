"""Round 2 benchmark tasks: novel, specification-dense problems with many interacting rules.
Same structure as tasks.py (spec, signature, reference implementation, hidden-test generator)."""
import random, re, datetime
from tasks import RUST_IN, RUST_OUT, AXON_T, rnd_str  # noqa: F401  (re-exported for the harness)

TASKS = []


def task(name, params, ret, spec):
    def deco(cls):
        TASKS.append(dict(name=name, params=params, ret=ret, spec=spec.strip(), ref=cls.ref, gen=cls.gen,
                          examples=cls.examples))
        return cls
    return deco


# ---------------------------------------------------------------- 1
@task("date_add", [("date", "str"), ("days", "int")], "str", """
`date` is a calendar date in the proleptic Gregorian calendar, written exactly as `YYYY-MM-DD` (4 digits, `-`,
2 digits, `-`, 2 digits; nothing else, no spaces). It is valid if the year is 0001..9999, the month 01..12 and
the day exists in that month. February has 29 days in leap years: years divisible by 4, except years divisible by
100 that are not divisible by 400 (2000 is a leap year, 1900 is not).

Return the date that is `days` days later (`days` may be negative or zero) in the same `YYYY-MM-DD` format.
Return the empty string if the input is invalid or the result falls outside 0001-01-01 ..= 9999-12-31.
In the tests, |days| <= 4000000.
""")
class DateAdd:
    examples = [["2024-02-28", 1], ["2023-02-28", 1], ["2000-01-01", -1], ["1900-02-29", 0]]

    @staticmethod
    def ref(date, days):
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date): return ""
        try: d = datetime.date(int(date[:4]), int(date[5:7]), int(date[8:]))
        except ValueError: return ""
        o = d.toordinal() + days
        if not 1 <= o <= datetime.date(9999, 12, 31).toordinal(): return ""
        return datetime.date.fromordinal(o).isoformat()

    @staticmethod
    def gen(r):
        cases = [[d, k] for d, k in [("2024-02-28", 1), ("2024-02-29", 1), ("2023-02-29", 0), ("1900-02-29", 0),
                                     ("2000-02-29", 365), ("2100-02-28", 1), ("0001-01-01", -1), ("0001-01-01", 0),
                                     ("9999-12-31", 1), ("9999-12-31", 0), ("2024-13-01", 0), ("2024-00-10", 0),
                                     ("2024-04-31", 0), ("2024-4-01", 0), (" 2024-04-01", 0), ("2024/04/01", 0),
                                     ("0000-01-01", 0), ("2024-01-01", -738885), ("1970-01-01", 2932896),
                                     ("2024-02-29", -366), ("1600-02-29", 146097), ("１９７０-01-01", 0)]]
        for _ in range(140):
            y, m = r.choice([r.randint(1, 9999), r.choice([1600, 1700, 1900, 2000, 2004, 2100, 2400])]), r.randint(1, 12)
            d = r.randint(1, 31)
            s = f"{y:04d}-{m:02d}-{d:02d}"
            k = r.choice([r.randint(-400, 400), r.randint(-100000, 100000), r.randint(-4000000, 4000000), 0])
            cases.append([s, k])
        return cases


# ---------------------------------------------------------------- 2
@task("csv_fields", [("line", "str")], "strs", """
Split one CSV line into its fields. Fields are separated by commas. Each field is either
- **unquoted**: zero or more characters, none of which is a comma or a double quote `"`; taken literally
  (spaces are significant), or
- **quoted**: starts with `"` and ends with `"`; between them any characters including commas, where a
  doubled quote `""` stands for one literal `"`. The quotes are not part of the field value. A quoted field
  must be followed immediately by a comma or the end of the line.

Return the list of field values. The empty line has exactly one field, the empty string. If the line is not
valid (a `"` inside an unquoted field, an unterminated quoted field, or any character between a closing quote
and the next comma), return an empty list.
""")
class Csv:
    examples = [['a,"b,c",d'], ['"say ""hi""",x'], [''], ['a"b']]

    @staticmethod
    def ref(line):
        fields, i, n = [], 0, len(line)
        while True:
            if i < n and line[i] == '"':
                i += 1; buf = []
                while True:
                    if i >= n: return []
                    if line[i] == '"':
                        if i + 1 < n and line[i + 1] == '"': buf.append('"'); i += 2
                        else: i += 1; break
                    else: buf.append(line[i]); i += 1
                fields.append("".join(buf))
                if i == n: return fields
                if line[i] != ",": return []
                i += 1
            else:
                j = i
                while j < n and line[j] not in ',"': j += 1
                if j < n and line[j] == '"': return []
                fields.append(line[i:j])
                if j == n: return fields
                i = j + 1

    @staticmethod
    def gen(r):
        cases = [[x] for x in ['', ',', ',,', '""', '"",""', '"a', 'a"', '"a"b', '"a" ', ' "a"', '"a""b"', '""""',
                               '"a,b",', 'x,"y', '"é","ü"', 'a,b,c', '"multi\nline",z', '"""a"""', '"a""', 'a,"b"c,d']]
        for _ in range(140):
            parts = []
            for _ in range(r.randint(1, 5)):
                v = rnd_str(r, 'ab ,"é', 0, 5)
                if '"' in v or ',' in v or r.random() < 0.3: parts.append('"' + v.replace('"', '""') + '"')
                else: parts.append(v)
            s = ",".join(parts)
            if r.random() < 0.2:
                i = r.randint(0, len(s)); s = s[:i] + r.choice(['"', 'x', ',']) + s[i:]
            cases.append([s])
        return cases


# ---------------------------------------------------------------- 3
@task("semver_cmp", [("a", "str"), ("b", "str")], "int", """
Compare two version strings by Semantic Versioning 2.0.0 precedence. Return -1 if `a` < `b`, 0 if they have
equal precedence, 1 if `a` > `b`, and 2 if either string is not a valid version.

Valid version: `MAJOR.MINOR.PATCH`, optionally followed by `-PRERELEASE`, optionally followed by `+BUILD`.
- MAJOR, MINOR, PATCH are numeric identifiers: one or more ASCII digits without leading zeros (`0` is fine,
  `01` is not).
- PRERELEASE is one or more dot-separated identifiers; each is non-empty and uses only `[0-9A-Za-z-]`; an
  identifier made only of digits is numeric and must not have leading zeros.
- BUILD is one or more dot-separated non-empty identifiers of `[0-9A-Za-z-]` (leading zeros allowed).

Precedence: compare MAJOR, MINOR, PATCH numerically, in that order. If equal, a version **without** a
pre-release is greater than one with a pre-release. Two pre-releases are compared identifier by identifier from
left to right: numeric identifiers compare numerically; alphanumeric identifiers compare in ASCII order;
a numeric identifier is lower than an alphanumeric one; if all compared identifiers are equal, the one with
fewer identifiers is lower. BUILD is ignored for precedence (`1.0.0+a` and `1.0.0+b` are equal).
Numbers in the tests have at most 9 digits.
""")
class Semver:
    examples = [["1.0.0-alpha", "1.0.0"], ["1.0.0-alpha.1", "1.0.0-alpha.beta"], ["1.0.0+x", "1.0.0+y"], ["01.0.0", "1.0.0"]]

    IDENT = r"[0-9A-Za-z-]+"

    @staticmethod
    def parse(v):
        m = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                         r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?", v)
        if not m: return None
        pre = m.group(4).split(".") if m.group(4) else []
        if any(p.isdigit() and len(p) > 1 and p[0] == "0" for p in pre): return None
        return (int(m.group(1)), int(m.group(2)), int(m.group(3))), pre

    @staticmethod
    def ref(a, b):
        pa, pb = Semver.parse(a), Semver.parse(b)
        if pa is None or pb is None: return 2
        if pa[0] != pb[0]: return -1 if pa[0] < pb[0] else 1
        x, y = pa[1], pb[1]
        if not x and not y: return 0
        if not x: return 1
        if not y: return -1
        for i, j in zip(x, y):
            if i == j: continue
            ni, nj = i.isdigit(), j.isdigit()
            if ni and nj: return -1 if int(i) < int(j) else 1
            if ni: return -1
            if nj: return 1
            return -1 if i < j else 1
        return (len(x) > len(y)) - (len(x) < len(y))

    @staticmethod
    def gen(r):
        chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11",
                 "1.0.0-rc.1", "1.0.0"]
        cases = [[a, b] for a in chain for b in chain if r.random() < 0.4]
        cases += [[a, b] for a, b in [("1.0.0", "1.0.0+build.01"), ("1.0.0-01", "1.0.0"), ("1.0.0-0", "1.0.0-a"),
                                      ("1.0", "1.0.0"), ("1.0.0.0", "1.0.0"), ("1.0.0-", "1.0.0"), ("1.0.0+", "1.0.0"),
                                      ("1.0.0-a..b", "1.0.0"), ("v1.0.0", "1.0.0"), ("1.0.0-A", "1.0.0-a"),
                                      ("1.0.0-a-b", "1.0.0-a"), ("10.0.0", "9.0.0"), ("1.10.0", "1.9.0"),
                                      ("0.0.0", "0.0.0-0"), ("1.0.0-alpha+001", "1.0.0-alpha"), ("1.0.0-è", "1.0.0"),
                                      (" 1.0.0", "1.0.0"), ("1.0.0-00a", "1.0.0-00b"), ("1.0.0-1.2.3", "1.0.0-1.2")]]
        ident = lambda: r.choice([str(r.randint(0, 20)), rnd_str(r, "abAZ-", 1, 3), "0" + str(r.randint(0, 9)),
                                  rnd_str(r, "ab1", 1, 3)])
        def ver():
            v = ".".join(str(r.choice([0, 1, 2, r.randint(0, 999)])) for _ in range(3))
            if r.random() < 0.6: v += "-" + ".".join(ident() for _ in range(r.randint(1, 3)))
            if r.random() < 0.25: v += "+" + ".".join(rnd_str(r, "a0Z-", 1, 3) for _ in range(r.randint(1, 2)))
            return v
        for _ in range(110):
            a = ver()
            b = a if r.random() < 0.15 else (a.split("-")[0] + "-" + ".".join(ident() for _ in range(r.randint(1, 3)))
                                             if r.random() < 0.4 else ver())
            cases.append([a, b])
        return cases


# ---------------------------------------------------------------- 4
@task("glob_match", [("pattern", "str"), ("text", "str")], "bool", """
Return true if the whole of `text` matches the glob `pattern`. Characters are Unicode code points.
- `?` matches exactly one character.
- `*` matches any sequence of characters, including the empty one.
- `[...]` matches one character from a set. Inside the brackets: if the first character is `!`, the set is
  negated; after that optional `!`, a `]` as the very first character is a literal `]`; `a-z` is an inclusive range
  of code points (`-` is literal when it is the first or last character in the set); every other character is
  literal (including `*`, `?`, `[` and `\\`). The set ends at the first `]` that is not in the literal-first position.
- `\\` makes the next character literal (so `\\*` matches only `*`).
- Every other character matches itself.
A pattern with an unterminated `[` set or a trailing lone `\\` is invalid and matches nothing (return false).
Patterns and texts in the tests are short (at most 12 and 16 characters).
""")
class Glob:
    examples = [["*.rs", "main.rs"], ["[!a-c]?", "dx"], ["\\*x", "*x"], ["[]]", "]"]]

    @staticmethod
    def compile(p):
        """List of tokens: ('lit', c) | ('any',) | ('star',) | ('set', neg, [(lo, hi)]); None if invalid."""
        out, i, n = [], 0, len(p)
        while i < n:
            c = p[i]
            if c == "\\":
                if i + 1 >= n: return None
                out.append(("lit", p[i + 1])); i += 2
            elif c == "?": out.append(("any",)); i += 1
            elif c == "*": out.append(("star",)); i += 1
            elif c == "[":
                j, neg = i + 1, False
                if j < n and p[j] == "!": neg, j = True, j + 1
                items, first = [], True
                while True:
                    if j >= n: return None
                    ch = p[j]
                    if ch == "]" and not first: j += 1; break
                    if j + 2 < n and p[j + 1] == "-" and p[j + 2] != "]":
                        items.append((ch, p[j + 2])); j += 3
                    else:
                        items.append((ch, ch)); j += 1
                    first = False
                out.append(("set", neg, items)); i = j
            else: out.append(("lit", c)); i += 1
        return out

    @staticmethod
    def ref(pattern, text):
        toks = Glob.compile(pattern)
        if toks is None: return False
        def one(t, ch):
            if t[0] == "lit": return t[1] == ch
            if t[0] == "any": return True
            hit = any(lo <= ch <= hi for lo, hi in t[2])
            return hit != t[1]
        # dp[i][j]: toks[i:] matches text[j:]
        n, m = len(toks), len(text)
        dp = [[False] * (m + 1) for _ in range(n + 1)]
        dp[n][m] = True
        for i in range(n - 1, -1, -1):
            for j in range(m, -1, -1):
                t = toks[i]
                if t[0] == "star": dp[i][j] = dp[i + 1][j] or (j < m and dp[i][j + 1])
                else: dp[i][j] = j < m and one(t, text[j]) and dp[i + 1][j + 1]
        return dp[0][0]

    @staticmethod
    def gen(r):
        cases = [[p, t] for p, t in [("", ""), ("", "a"), ("*", ""), ("?", ""), ("a*b*c", "abbbc"), ("a*b", "acb"),
                                     ("[a-]", "-"), ("[-a]", "-"), ("[!]]", "a"), ("[!]]", "]"), ("[]-]", "-"),
                                     ("[a", "a"), ("a\\", "a"), ("\\", ""), ("[\\]", "\\"), ("[*?]", "?"), ("\\?", "a"),
                                     ("é?", "éü"), ("[z-a]", "m"), ("**", "x"), ("*a", "ba"), ("[!a]", ""), ("[]", "]"),
                                     ("[!]", "!"), ("a[b-d]e", "ace"), ("a[!b-d]e", "ace"), ("[a-c-e]", "-")]]
        for _ in range(140):
            p = "".join(r.choice(["a", "b", "?", "*", "[ab]", "[!a]", "[a-c]", "\\*", "é", "[]a]", "-"])
                        for _ in range(r.randint(0, 4)))
            if r.random() < 0.5:  # a text that matches by construction, sometimes perturbed
                t = ""
                for tok in Glob.compile(p) or []:
                    if tok[0] == "lit": t += tok[1]
                    elif tok[0] == "any": t += r.choice("abz")
                    elif tok[0] == "star": t += rnd_str(r, "ab", 0, 3)
                    else: t += r.choice("abcz]")
                if r.random() < 0.3: t += r.choice("ab")
            else:
                t = rnd_str(r, "abc*é-", 0, 6)
            cases.append([p, t])
        return cases


# ---------------------------------------------------------------- 5
@task("fifo_profit", [("commands", "strs")], "ints", """
Track an inventory of identical units using FIFO lots and return `[realized_profit, units_held, rejected_count]`.

Commands are processed in order. Each is `"buy Q P"` or `"sell Q P"`: the verb, a single space, quantity Q,
a single space, unit price P; nothing else. Q and P are one or more ASCII digits (leading zeros allowed) with a
value greater than 0.
- `buy Q P` adds a new lot of Q units bought at price P each.
- `sell Q P` sells Q units at price P each, taking units from the **oldest** lots first (a lot may be partially
  consumed). Each unit sold adds `P - (price of its lot)` to the realized profit (possibly negative). If fewer than
  Q units are held, the command is rejected and nothing changes.
Any malformed command is rejected and has no effect. All numbers in the tests fit easily in 64 bits.
""")
class Fifo:
    examples = [[["buy 10 5", "buy 5 8", "sell 12 10"]], [["sell 1 1"]], [["buy 3 2", "sell 3 1", "buy 0 1"]], [[]]]

    @staticmethod
    def ref(cmds):
        lots, profit, rej = [], 0, 0
        for c in cmds:
            p = c.split(" ")
            if len(p) != 3 or p[0] not in ("buy", "sell") or not all(re.fullmatch(r"[0-9]+", x) for x in p[1:]) \
                    or int(p[1]) == 0 or int(p[2]) == 0:
                rej += 1; continue
            q, price = int(p[1]), int(p[2])
            if p[0] == "buy": lots.append([q, price]); continue
            if sum(l[0] for l in lots) < q: rej += 1; continue
            while q:
                take = min(q, lots[0][0])
                profit += take * (price - lots[0][1]); q -= take; lots[0][0] -= take
                if lots[0][0] == 0: lots.pop(0)
        return [profit, sum(l[0] for l in lots), rej]

    @staticmethod
    def gen(r):
        cases = [[[]], [["buy 1 1"]], [["sell 1 1"]], [["buy 5 10", "sell 5 3"]], [["buy 2 1", "buy 2 9", "sell 3 5"]],
                 [["buy 1 1 1"]], [["buy 01 007", "sell 1 8"]], [["buy 0 5"]], [["buy 5 0"]], [["buy  1 1"]],
                 [["Buy 1 1"]], [["buy 1 -1"]], [["buy 3 3", "sell 4 4", "sell 3 4"]]]
        for _ in range(130):
            cmds = []
            for _ in range(r.randint(0, 10)):
                c = f"{r.choice(['buy', 'buy', 'sell'])} {r.randint(1, 20)} {r.randint(1, 50)}"
                if r.random() < 0.12:
                    c = r.choice([c + " ", c.replace(" ", "  ", 1), c.upper(), c.rsplit(" ", 1)[0], c + " 1",
                                  c.replace(" ", " 0", 1), c.replace(" ", " +", 1), "hold 1 1"])
                cmds.append(c)
            cases.append([cmds])
        return cases


# ---------------------------------------------------------------- 6
_ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
          (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def _to_roman(n):
    out = ""
    for v, s in _ROMAN:
        while n >= v: out += s; n -= v
    return out


_CANON = {_to_roman(n): n for n in range(1, 4000)}


@task("roman_strict", [("s", "str")], "ints", """
Parse a Roman numeral strictly. Return `[n]` if `s` is exactly the canonical Roman numeral of some n in
1..=3999, and an empty list otherwise. Canonical numerals use I=1, V=5, X=10, L=50, C=100, D=500, M=1000 written
from largest to smallest, with the subtractive forms IV=4, IX=9, XL=40, XC=90, CD=400, CM=900 and no other
subtractive combinations; a symbol is never repeated more than three times in a row, and V, L, D never repeat.
So `XIV` is 14, while `IIII`, `VX`, `IC`, `XM`, `IIV`, `MMMM` and `xiv` (lowercase) are invalid.
""")
class RomanStrict:
    examples = [["MCMXCIV"], ["IIII"], ["IC"], [""]]

    @staticmethod
    def ref(s): return [_CANON[s]] if s in _CANON else []

    @staticmethod
    def gen(r):
        cases = [[x] for x in ["", "I", "IV", "IIII", "VX", "IC", "IL", "XM", "IIV", "VV", "LL", "DD", "MMMM", "MMMCMXCIX",
                               "CMM", "XCX", "IXI", "IXX", "XLX", "CDC", "xiv", "MCMXCIV", " I", "I ", "MMMDCCCLXXXVIII",
                               "CCCC", "XXXX", "DCD", "LXL", "VIV", "IVI", "MDM", "CMC"]]
        for _ in range(120):
            s = _to_roman(r.randint(1, 3999))
            if r.random() < 0.4:  # perturb: insert, delete or replace a symbol
                i = r.randrange(len(s) + 1)
                op = r.random()
                if op < 0.4: s = s[:i] + r.choice("IVXLCDM") + s[i:]
                elif op < 0.7 and s: s = s[:max(0, i - 1)] + s[i:]
                else: s = s[:i] + r.choice("IVXLCDM") + s[i + 1:]
            cases.append([s])
        return cases


# ---------------------------------------------------------------- 7
@task("wrap_text", [("text", "str"), ("width", "int")], "strs", """
Word-wrap `text` into lines of at most `width` characters (width >= 1; characters are code points).

Words are the maximal runs of non-space characters (only U+0020 counts as a space; runs of spaces just separate
words and are never kept). Process the words in order, building the current line:
- If the word fits on the current line (the line is empty and the word has at most `width` characters, or the line
  is non-empty and line + one space + word has at most `width` characters), append it (with one space if the line
  is non-empty).
- Otherwise, if the word has at most `width` characters, finish the current line (add it to the output) and
  start a new line containing the word.
- Otherwise (the word is longer than `width`): finish the current line if it is non-empty, then cut the word
  into pieces of exactly `width` characters, with a shorter last piece if needed. Every piece except the last is
  output as its own line; the last piece becomes the current line.
At the end, output the current line if it is non-empty. Text with no words gives an empty list.
""")
class Wrap:
    examples = [["the quick brown fox", 10], ["abcdefgh ij", 3], ["  ", 5], ["a b", 1]]

    @staticmethod
    def ref(text, width):
        out, cur = [], ""
        for w in [w for w in text.split(" ") if w]:
            if (not cur and len(w) <= width) or (cur and len(cur) + 1 + len(w) <= width):
                cur = cur + " " + w if cur else w
            elif len(w) <= width:
                out.append(cur); cur = w
            else:
                if cur: out.append(cur)
                pieces = [w[i:i + width] for i in range(0, len(w), width)]
                out += pieces[:-1]; cur = pieces[-1]
        if cur: out.append(cur)
        return out

    @staticmethod
    def gen(r):
        cases = [["", 3], [" ", 1], ["a", 1], ["ab", 1], ["abc def", 3], ["abc def", 7], ["abc def", 6], ["abcdef", 3],
                 ["abcdefg", 3], ["a bcdefg h", 3], ["é ü ö", 3], ["x  y", 3], ["aaaa bb", 2], ["ab\tcd", 3]]
        for _ in range(130):
            words = [rnd_str(r, "abcé", 1, r.choice([3, 6, 12])) for _ in range(r.randint(0, 8))]
            text = "".join(w + " " * r.choice([1, 1, 2]) for w in words)
            if r.random() < 0.3: text = " " + text
            cases.append([text, r.randint(1, 12)])
        return cases


def hidden_cases(seed=20261127):
    out = {}
    for t in TASKS:
        r = random.Random(f"{seed}-{t['name']}")
        out[t["name"]] = [{"args": a, "expected": t["ref"](*a)} for a in t["gen"](r)]
    return out
