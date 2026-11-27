#!/usr/bin/env python3
"""Differential test: the Axon JSON validator (examples/rewrite_json.ax) vs the real cJSON,
compiled as an oracle. Reports agreement and the (expected) divergences — mostly cJSON's lenient
number parsing via strtod (it accepts `01`, `1.`, etc.) versus strict RFC 8259.

Prerequisite: compile the oracle first:
    cd /tmp/cjson && gcc -O2 -o oracle oracle.c cJSON.c -lm

usage: python3 tools/json_diff.py [CASES]
"""
import os, sys, json as pyjson, random, subprocess

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A

ORACLE = os.environ.get("JSON_ORACLE", "/tmp/cjson/oracle")


def cjson_valid(s):
    try:
        r = subprocess.run([ORACLE, s], capture_output=True, text=True, timeout=5)
        return r.stdout.strip().startswith("1")
    except Exception:
        return None


def gen_corpus(n):
    rnd = random.Random(7)
    corpus = set()

    def val(depth=0):
        if depth > 3:
            return rnd.choice([rnd.randint(-99, 99), "x", None, True, False])
        k = rnd.choice(["int", "str", "bool", "null", "list", "dict"])
        if k == "int": return rnd.randint(-10**6, 10**6)
        if k == "str": return "".join(rnd.choice("abc\\\"\n\t\\/é€中012") for _ in range(rnd.randint(0, 6)))
        if k == "bool": return rnd.choice([True, False])
        if k == "null": return None
        if k == "list": return [val(depth + 1) for _ in range(rnd.randint(0, 4))]
        return {f"k{rnd.randint(0, 9)}": val(depth + 1) for _ in range(rnd.randint(0, 4))}

    for _ in range(n):
        corpus.add(pyjson.dumps(val(), ensure_ascii=False))

    # malformed: mutate the valid ones
    malformed = set()
    for s in list(corpus):
        for _ in range(2):
            m = list(s)
            if not m: continue
            op = rnd.choice(["del", "ins", "swap"])
            p = rnd.randrange(len(m))
            if op == "del": del m[p]
            elif op == "ins": m.insert(p, rnd.choice('{[]}:,"x'))
            else: m[p] = rnd.choice('{[]}:,"\'')
            malformed.add("".join(m))

    # targeted edge cases
    edges = ["", " ", "01", "+1", "-0", "1.", ".5", "1e", "1e+", "1e5", "1E-5", "-0.0", "tru",
             "truex", "[1,]", "{,}", "{\"a\"}", "{\"a\":}", "[1 2]", "\"\\uD800\"", "\"\\uDC00\"",
             "\"\\uD800\\uDC00\"", "\"\\u0041\"", "\"a\\qb\"", "\"\\x41\"", "nul", "NaN",
             "Infinity", "{\"a\":1,}", "[1,2,3]", "{}", "[]", "\"\"", "false", "null"]
    corpus |= malformed | set(edges)
    return corpus


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "examples", "rewrite_json.ax")
    mod = A.load(open(path).read(), surface=path.endswith(".axs"))
    ck = A.Checker(mod); ck.check()
    it = A.Interp(mod)
    fn_name = "json_valid" if path.endswith(".axs") else "json-valid"
    corpus = gen_corpus(n)
    agree = disagree = 0
    diffs = []
    for s in sorted(corpus):
        ax = it.call(fn_name, [s])
        cj = cjson_valid(s)
        if cj is None:
            continue
        if ax == cj:
            agree += 1
        else:
            disagree += 1
            diffs.append({"input": s, "axon": ax, "cJSON": cj})
    print(pyjson.dumps({
        "total": agree + disagree, "agree": agree, "disagree": disagree,
        "agreement": round(agree / (agree + disagree), 4) if agree + disagree else 1.0,
        "divergences": diffs[:30]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()