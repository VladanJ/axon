"""Benchmark task definitions: specification, signatures, reference implementation and
hidden-test generator for each task. Contestants never see this file; they get a rendered
task.md with the specification, their language's signature and a few public examples."""
import random, re, heapq, bisect

# Language-neutral value types used in signatures.
RUST_IN = {"int": "i64", "bool": "bool", "str": "&str", "ints": "&[i64]", "strs": "&[String]", "intss": "&[Vec<i64>]"}
RUST_OUT = {"int": "i64", "bool": "bool", "str": "String", "ints": "Vec<i64>", "strs": "Vec<String>",
            "intss": "Vec<Vec<i64>>"}
AXON_T = {"int": "Int", "bool": "Bool", "str": "Str", "ints": "(List Int)", "strs": "(List Str)",
          "intss": "(List (List Int))"}

TASKS = []


def task(name, params, ret, spec):
    def deco(cls):
        TASKS.append(dict(name=name, params=params, ret=ret, spec=spec.strip(), ref=cls.ref, gen=cls.gen,
                          examples=cls.examples))
        return cls
    return deco


def rnd_str(r, alphabet, lo, hi): return "".join(r.choice(alphabet) for _ in range(r.randint(lo, hi)))


# ---------------------------------------------------------------- 1
@task("balanced", [("s", "str")], "bool", """
Return true if every bracket in `s` is balanced and properly nested, false otherwise.
Brackets are the three pairs `()`, `[]`, `{}`. Every other character (letters, digits, spaces,
anything) is ignored. The empty string is balanced.
""")
class Balanced:
    examples = [["a(b[c]{d}e)f"], ["(]"], [""], ["(()"]]

    @staticmethod
    def ref(s):
        st, pairs = [], {")": "(", "]": "[", "}": "{"}
        for ch in s:
            if ch in "([{": st.append(ch)
            elif ch in pairs:
                if not st or st.pop() != pairs[ch]: return False
        return not st

    @staticmethod
    def gen(r):
        cases = [[""], ["()"], ["(]"], [")("], ["([)]"], ["{[()]}"], ["((("], [")))"], ["x"], ["é(ü)"],
                 ["([]{}())"], ["a]"], ["[a"]]
        for _ in range(140):
            if r.random() < 0.75:  # build a balanced one, maybe corrupt it
                s = ""
                for _ in range(r.randint(1, 8)):
                    o, c = r.choice(["()", "[]", "{}"])
                    s = r.choice([o + s + c, s + o + c, o + c + s])
                if r.random() < 0.35:
                    i = r.randrange(len(s)); s = s[:i] + r.choice("()[]{}x") + s[i + 1:]
                s = "".join(ch + (r.choice("ab 1") if r.random() < 0.2 else "") for ch in s)
            else:
                s = rnd_str(r, "()[]{}ab ", 0, 14)
            cases.append([s])
        return cases


# ---------------------------------------------------------------- 2
@task("rpn_eval", [("expr", "str")], "ints", """
Evaluate an expression in Reverse Polish Notation.

- Tokens are separated by one or more space characters (U+0020). Leading and trailing spaces are allowed.
- A token is either an integer (an optional leading `-` followed by one or more ASCII digits, e.g. `42`, `-7`)
  or one of the operators `+`, `-`, `*`, `/`. Any other token makes the expression invalid.
- Each operator pops two values `b` (top) and `a` (below it) and pushes `a op b`.
- `/` is integer division **truncating toward zero** (e.g. `-7 / 2 = -3`). Division by zero makes the
  expression invalid.
- The expression is valid if every token is valid, no operator finds fewer than two values on the stack,
  and exactly one value remains at the end.

Return a list with the single result value if the expression is valid, and an empty list otherwise.
Intermediate values in the tests always fit in a signed 64-bit integer.
""")
class Rpn:
    examples = [["3 4 + 2 *"], ["-7 2 /"], ["1 +"], ["  5  "]]

    @staticmethod
    def ref(expr):
        st = []
        for t in [t for t in expr.split(" ") if t]:
            if t in ("+", "-", "*", "/"):
                if len(st) < 2: return []
                b, a = st.pop(), st.pop()
                if t == "+": st.append(a + b)
                elif t == "-": st.append(a - b)
                elif t == "*": st.append(a * b)
                else:
                    if b == 0: return []
                    q = abs(a) // abs(b)
                    st.append(-q if (a < 0) != (b < 0) else q)
            elif re.fullmatch(r"-?[0-9]+", t): st.append(int(t))
            else: return []
        return st if len(st) == 1 else []

    @staticmethod
    def gen(r):
        cases = [[""], ["   "], ["1"], ["-0"], ["1 0 /"], ["0 5 /"], ["7 -2 /"], ["-7 -2 /"], ["- 1"], ["1 2"],
                 ["1 2 3 + +"], ["+"], ["1 --2 +"], ["1 2 x"], ["1\t2 +"], ["12a"], ["--5"], ["-"], ["5 -"]]
        for _ in range(140):
            toks, depth = [], 0
            for _ in range(r.randint(1, 9)):
                if depth >= 2 and r.random() < 0.45:
                    toks.append(r.choice("+-*/")); depth -= 1
                else:
                    toks.append(str(r.randint(-20, 20))); depth += 1
            while depth > 1:  # close the expression so most cases are valid
                toks.append(r.choice("+-*/")); depth -= 1
            if r.random() < 0.2: toks.insert(r.randrange(len(toks) + 1), r.choice(["+", "*", "x", "1.5", "0", "-"]))
            sep = lambda: " " * r.choice([1, 1, 1, 2])
            cases.append([(" " if r.random() < 0.2 else "") + "".join(t + sep() for t in toks).rstrip()])
        return cases


# ---------------------------------------------------------------- 3
@task("merge_intervals", [("intervals", "intss")], "intss", """
Merge overlapping closed intervals.

Each element of `intervals` is a two-element list `[a, b]` with `a <= b`, meaning all integers from `a` to `b`
inclusive. The input may be empty and is in no particular order. Two intervals must be merged if they share at
least one integer point (so `[1, 3]` and `[3, 5]` merge into `[1, 5]`, but `[1, 2]` and `[3, 4]` do **not**
merge). Return the merged intervals sorted by their start, each as `[start, end]`.
""")
class Merge:
    examples = [[[[1, 3], [8, 10], [2, 6]]], [[[1, 2], [3, 4]]], [[[5, 5], [1, 5]]], [[]]]

    @staticmethod
    def ref(iv):
        out = []
        for a, b in sorted(iv):
            if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], b)
            else: out.append([a, b])
        return out

    @staticmethod
    def gen(r):
        cases = [[[]], [[[1, 1]]], [[[1, 2], [2, 3]]], [[[1, 2], [3, 4]]], [[[1, 10], [2, 3], [4, 5]]],
                 [[[-5, -1], [-1, 0]]], [[[3, 4], [1, 2]]], [[[1, 5], [1, 5]]]]
        for _ in range(140):
            iv = []
            for _ in range(r.randint(0, 9)):
                a = r.randint(-30, 30); iv.append([a, a + r.randint(0, 8)])
            cases.append([iv])
        return cases


# ---------------------------------------------------------------- 4
@task("int_to_roman", [("n", "int")], "str", """
Convert `n` (1 <= n <= 3999) to a Roman numeral using the standard subtractive notation:
I=1, V=5, X=10, L=50, C=100, D=500, M=1000, with IV=4, IX=9, XL=40, XC=90, CD=400, CM=900.
For example 1994 is `MCMXCIV` and 3999 is `MMMCMXCIX`.
""")
class Roman:
    examples = [[3], [58], [1994], [3999]]

    @staticmethod
    def ref(n):
        vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
                (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
        out = ""
        for v, s in vals:
            while n >= v: out += s; n -= v
        return out

    @staticmethod
    def gen(r):
        return [[n] for n in [1, 4, 5, 9, 10, 14, 40, 44, 49, 90, 99, 400, 444, 900, 999, 1000, 3888, 3999]] + \
               [[r.randint(1, 3999)] for _ in range(130)]


# ---------------------------------------------------------------- 5
@task("lis_length", [("xs", "ints")], "int", """
Return the length of the longest **strictly** increasing subsequence of `xs` (not necessarily contiguous).
The empty list has length 0. Lists in the tests have at most 2000 elements; an O(n^2) algorithm is fast enough.
""")
class Lis:
    examples = [[[10, 9, 2, 5, 3, 7, 101, 18]], [[7, 7, 7]], [[]], [[1, 2, 3]]]

    @staticmethod
    def ref(xs):
        tails = []
        for x in xs:
            i = bisect.bisect_left(tails, x)
            if i == len(tails): tails.append(x)
            else: tails[i] = x
        return len(tails)

    @staticmethod
    def gen(r):
        cases = [[[]], [[5]], [[2, 2]], [[3, 2, 1]], [[1, 3, 2, 4]], [list(range(50))], [list(range(50, 0, -1))]]
        for _ in range(130):
            cases.append([[r.randint(-15, 15) for _ in range(r.randint(0, 25))]])
        cases.append([[r.randint(-10**6, 10**6) for _ in range(2000)]])
        return cases


# ---------------------------------------------------------------- 6
@task("edit_distance", [("a", "str"), ("b", "str")], "int", """
Return the Levenshtein distance between `a` and `b`: the minimum number of single-character insertions,
deletions and substitutions needed to turn `a` into `b`. Characters are Unicode code points (so `"é"` is one
character). Strings in the tests have at most 60 characters.
""")
class Edit:
    examples = [["kitten", "sitting"], ["", "abc"], ["héllo", "hello"], ["same", "same"]]

    @staticmethod
    def ref(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]

    @staticmethod
    def gen(r):
        cases = [["", ""], ["a", ""], ["", "a"], ["ab", "ba"], ["é", "e"], ["ü€", "€ü"], ["abc", "abc"]]
        for _ in range(130):
            a = rnd_str(r, "abcé", 0, 12)
            b = list(a)
            for _ in range(r.randint(0, 4)):
                op = r.random()
                if op < 0.33 and b: b.pop(r.randrange(len(b)))
                elif op < 0.66: b.insert(r.randint(0, len(b)), r.choice("abcdé"))
                elif b: b[r.randrange(len(b))] = r.choice("abcdé")
            cases.append([a, "".join(b)])
        cases.append([rnd_str(r, "ab", 60, 60), rnd_str(r, "ab", 60, 60)])
        return cases


# ---------------------------------------------------------------- 7
@task("rle_encode", [("s", "str")], "str", """
Run-length encode `s`: replace every maximal run of the same character by the character followed by the run
length in decimal. For example `"aaabcc"` becomes `"a3b1c2"`. Characters are Unicode code points; digits in the
input are ordinary characters (`"11"` becomes `"12"`). The empty string encodes to the empty string.
""")
class Rle:
    examples = [["aaabcc"], ["11"], [""], ["éé"]]

    @staticmethod
    def ref(s):
        out, i = "", 0
        while i < len(s):
            j = i
            while j < len(s) and s[j] == s[i]: j += 1
            out += s[i] + str(j - i); i = j
        return out

    @staticmethod
    def gen(r):
        cases = [[""], ["a"], ["ab"], ["a" * 12], ["1"], ["111222"], ["é"], [" "], ["aab\"\"\\"]]
        for _ in range(130):
            cases.append(["".join(r.choice("ab1é ") * r.randint(1, 4) for _ in range(r.randint(1, 6)))])
        return cases


# ---------------------------------------------------------------- 8
@task("next_permutation", [("xs", "ints")], "ints", """
Return the next permutation of `xs` in lexicographic order. If `xs` is already the last permutation (its
elements are in non-increasing order), return the first one (the elements sorted in non-decreasing order).
Elements may repeat; the next permutation is the smallest arrangement that is strictly greater, so
`[1, 1, 2]` -> `[1, 2, 1]`. The empty list and one-element lists are returned unchanged.
""")
class NextPerm:
    examples = [[[1, 2, 3]], [[3, 2, 1]], [[1, 1, 5]], [[]]]

    @staticmethod
    def ref(xs):
        a = list(xs)
        i = len(a) - 2
        while i >= 0 and a[i] >= a[i + 1]: i -= 1
        if i < 0: return sorted(a)
        j = len(a) - 1
        while a[j] <= a[i]: j -= 1
        a[i], a[j] = a[j], a[i]
        a[i + 1:] = reversed(a[i + 1:])
        return a

    @staticmethod
    def gen(r):
        cases = [[[]], [[1]], [[1, 2]], [[2, 1]], [[1, 1]], [[1, 3, 2]], [[2, 2, 1, 1]], [[1, 5, 1]]]
        for _ in range(130):
            cases.append([[r.randint(0, 4) for _ in range(r.randint(1, 7))]])
        return cases


# ---------------------------------------------------------------- 9
@task("spiral_order", [("matrix", "intss")], "ints", """
Return the elements of a rectangular matrix in clockwise spiral order, starting at the top-left corner and
moving right first. `matrix` is a list of rows; all rows have the same length. The matrix may have zero rows,
or rows of length zero; in both cases the result is empty.
""")
class Spiral:
    examples = [[[[1, 2, 3], [4, 5, 6], [7, 8, 9]]], [[[1, 2, 3, 4], [5, 6, 7, 8]]], [[]], [[[1], [2], [3]]]]

    @staticmethod
    def ref(m):
        out = []
        if not m or not m[0]: return out
        top, bot, left, right = 0, len(m) - 1, 0, len(m[0]) - 1
        while top <= bot and left <= right:
            for c in range(left, right + 1): out.append(m[top][c])
            for rr in range(top + 1, bot + 1): out.append(m[rr][right])
            if top < bot:
                for c in range(right - 1, left - 1, -1): out.append(m[bot][c])
            if left < right:
                for rr in range(bot - 1, top, -1): out.append(m[rr][left])
            top, bot, left, right = top + 1, bot - 1, left + 1, right - 1
        return out

    @staticmethod
    def gen(r):
        cases = [[[]], [[[]]], [[[], []]], [[[7]]], [[[1, 2]]], [[[1], [2]]]]
        for _ in range(120):
            rows, cols = r.randint(1, 7), r.randint(1, 7)
            cases.append([[[r.randint(-9, 99) for _ in range(cols)] for _ in range(rows)]])
        return cases


# ---------------------------------------------------------------- 10
@task("parse_int_strict", [("s", "str")], "ints", """
Parse a decimal integer under strict rules. Return `[value]` if `s` is valid and an empty list otherwise.

A valid input consists of, in order:
1. zero or more leading space characters (U+0020; no other whitespace is allowed anywhere),
2. an optional single sign, `+` or `-`,
3. one or more ASCII digits, where single underscores may separate digits (`1_000` is valid; `_1`, `1_`,
   `1__0` and `+_1` are not),
4. zero or more trailing space characters.

The value must fit in a signed 64-bit integer (-9223372036854775808 ..= 9223372036854775807); otherwise the
input is invalid. Leading zeros are allowed (`007` is 7).
""")
class ParseInt:
    examples = [["  -1_234 "], ["+7"], ["1__0"], ["9223372036854775808"]]

    @staticmethod
    def ref(s):
        t = s.strip(" ")
        if t[:1] in ("+", "-"): sign, t = (-1 if t[0] == "-" else 1), t[1:]
        else: sign = 1
        if not re.fullmatch(r"[0-9]+(_[0-9]+)*", t): return []
        n = sign * int(t.replace("_", ""))
        return [n] if -2**63 <= n < 2**63 else []

    @staticmethod
    def gen(r):
        cases = [[x] for x in ["", " ", "0", "-0", "+0", "007", "1_000", "_1", "1_", "1__0", "+_1", "-_1", "+-1",
                               "--1", "++1", " 12 ", "1 2", "\t1", "1\n", "١٢", "9223372036854775807",
                               "9223372036854775808", "-9223372036854775808", "-9223372036854775809",
                               "9_223_372_036_854_775_807", "00000000000000000000000001", "+", "-", "1e3", "0x10"]]
        for _ in range(120):
            core = rnd_str(r, "0123456789", 1, 6)
            if r.random() < 0.3: core = "_".join(core[i:i + r.randint(1, 3)] for i in range(0, len(core), 2))
            s = " " * r.randint(0, 2) + r.choice(["", "", "+", "-"]) + core + " " * r.randint(0, 2)
            if r.random() < 0.25:
                i = r.randint(0, len(s)); s = s[:i] + r.choice(["_", " ", "a", "-", "+", "\t", "__"]) + s[i:]
            cases.append([s])
        return cases


# ---------------------------------------------------------------- 11
@task("topo_order", [("n", "int"), ("edges", "intss")], "ints", """
The graph has nodes `0 .. n-1` (n >= 0). Each element of `edges` is a pair `[u, v]` (both in range) meaning
"u must come before v". Return the **lexicographically smallest** ordering of all `n` nodes that respects every
edge (at each step, among the nodes whose predecessors have all been placed, take the smallest). If no valid
ordering exists (the graph has a cycle, including a self-loop `[u, u]`), return an empty list. Edges may repeat.
""")
class Topo:
    examples = [[4, [[1, 0], [2, 0], [3, 1]]], [3, []], [2, [[0, 1], [1, 0]]], [0, []]]

    @staticmethod
    def ref(n, edges):
        indeg, adj = [0] * n, [[] for _ in range(n)]
        for u, v in edges: adj[u].append(v); indeg[v] += 1
        h = [i for i in range(n) if indeg[i] == 0]
        heapq.heapify(h)
        out = []
        while h:
            u = heapq.heappop(h); out.append(u)
            for v in adj[u]:
                indeg[v] -= 1
                if indeg[v] == 0: heapq.heappush(h, v)
        return out if len(out) == n else []

    @staticmethod
    def gen(r):
        cases = [[0, []], [1, []], [1, [[0, 0]]], [2, [[0, 1], [0, 1]]], [3, [[2, 1], [1, 0]]], [3, [[0, 1], [1, 2], [2, 0]]]]
        for _ in range(120):
            n = r.randint(1, 9)
            perm = list(range(n)); r.shuffle(perm)
            edges = []
            for _ in range(r.randint(0, 12)):
                i, j = sorted(r.sample(range(n), 2)) if n > 1 else (0, 0)
                if n > 1: edges.append([perm[i], perm[j]])
            if r.random() < 0.25 and n > 1: edges.append([r.randrange(n), r.randrange(n)])  # may create a cycle
            cases.append([n, edges])
        return cases


# ---------------------------------------------------------------- 12
@task("ledger", [("commands", "strs")], "ints", """
Process bank account commands in order, starting from balance 0, and return `[final_balance, rejected_count]`.

Each command is a string `"<verb> <amount>"` with exactly one space between the two parts and nothing else.
`<amount>` is one or more ASCII digits (leading zeros allowed) with a value greater than 0.
- `deposit X`: add X to the balance.
- `withdraw X`: subtract X if the balance is at least X; otherwise the command is rejected (balance unchanged).
- `fee X`: subtract X unconditionally (the balance may become negative).
Any malformed command (unknown verb, wrong spacing, missing/extra parts, non-digit or zero amount, sign
characters, ...) is rejected and has no effect. Amounts and balances in the tests fit easily in 64 bits.
""")
class Ledger:
    examples = [[["deposit 100", "withdraw 30", "fee 5"]], [["withdraw 1", "deposit 0", "deposit -5"]],
                [["deposit 10", "withdraw  5", "fee 20"]], [[]]]

    @staticmethod
    def ref(cmds):
        bal = rej = 0
        for c in cmds:
            p = c.split(" ")
            if len(p) != 2 or p[0] not in ("deposit", "withdraw", "fee") or not re.fullmatch(r"[0-9]+", p[1]) \
                    or int(p[1]) == 0:
                rej += 1; continue
            x = int(p[1])
            if p[0] == "deposit": bal += x
            elif p[0] == "withdraw":
                if bal >= x: bal -= x
                else: rej += 1
            else: bal -= x
        return [bal, rej]

    @staticmethod
    def gen(r):
        cases = [[[]], [["deposit 007"]], [["deposit 5", "withdraw 5"]], [["withdraw 5"]], [["fee 1"]],
                 [["deposit"]], [["deposit 1 2"]], [[" deposit 1"]], [["deposit 1 "]], [["Deposit 1"]],
                 [["deposit +1"]], [["deposit 1.5"]], [["deposit 0"]], [["deposit 000"]], [["fee 3", "withdraw 1"]]]
        verbs = ["deposit", "withdraw", "fee"]
        for _ in range(120):
            cmds = []
            for _ in range(r.randint(0, 10)):
                c = f"{r.choice(verbs)} {r.randint(1, 200)}"
                if r.random() < 0.15:
                    c = r.choice([c.replace(" ", "  "), c + " ", c.upper(), c.replace(" ", " -"), "noop 5",
                                  c.split(" ")[0], c + "x", c.replace(" ", " 0")])
                cmds.append(c)
            cases.append([cmds])
        return cases


def hidden_cases(seed=20261126):
    """{task: [{"args": [...], "expected": ...}]} with fixed seed (deterministic)."""
    out = {}
    for t in TASKS:
        r = random.Random(f"{seed}-{t['name']}")
        out[t["name"]] = [{"args": a, "expected": t["ref"](*a)} for a in t["gen"](r)]
    return out
