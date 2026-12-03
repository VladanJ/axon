#!/usr/bin/env python3
"""Differential oracles: Axon examples vs Python's standard library, on random inputs.

Each oracle runs an example through the Axon interpreter and compares it with an independent Python
reference. These back the "0 mismatches" claims made for the ports:

  math_stats  sqrt / mean / variance / stddev vs math.sqrt and statistics.fmean / pvariance / pstdev.
              Floating point: a mismatch is a relative error above 1e-9 (the Axon versions use naive
              summation, the statistics module exact arithmetic); the max error seen is reported.
  huffman     huffman_codes / total_bits vs a heapq reference: optimal total length, every symbol
              coded exactly once, prefix-free codes.
  regex       regex_match vs re.fullmatch, on random patterns from the supported subset (literals,
              '.', classes with ranges/negation, * + ? quantifiers, ^ and $ anchors).
  checksum    crc32 / adler32 vs zlib, fnv1a (U64) vs a reference FNV-1a 64 over random byte strings.

usage: python3 tools/pyoracle.py [--cases N] [--seed S] [ORACLE...]   (default: all oracles)
"""
import sys, os, math, statistics, heapq, re, random, json, argparse, zlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import axon as A


def load(name):
    mod = A.load_file(os.path.join(ROOT, "examples", name)) if name.endswith(".axs") else \
        A.load(open(os.path.join(ROOT, "examples", name)).read(), surface=False)
    ck = A.Checker(mod)
    ck.check()
    if ck.errors:
        raise SystemExit(f"{name} does not type-check: {ck.errors[0]}")
    return mod


def oracle_math_stats(rnd, cases):
    mod = load("math_stats.axs")
    call = lambda f, *a: A.Interp(mod).call(f, list(a))
    mism, worst = [], 0.0

    def cmp(fn, arg, got, want):
        nonlocal worst
        err = abs(got - want) / max(abs(want), 1e-300) if got != want else 0.0
        worst = max(worst, err)
        if err > 1e-9:
            mism.append({"fn": fn, "input": arg, "axon": got, "python": want})

    for _ in range(cases):
        a = rnd.choice([0.0, float(rnd.randint(0, 10_000)), 10 ** rnd.uniform(-10, 12)])
        cmp("sqrt", a, call("sqrt", a), math.sqrt(a))
        xs = [rnd.uniform(-1000, 1000) for _ in range(rnd.randint(1, 30))]
        cmp("mean", xs, call("mean", xs), statistics.fmean(xs))
        cmp("variance", xs, call("variance", xs), statistics.pvariance(xs))
        cmp("stddev", xs, call("stddev", xs), statistics.pstdev(xs))
    return {"cases": 4 * cases, "mismatches": mism, "max_relative_error": worst}


def _huffman_cost(counts):
    if len(counts) < 2: return 0
    h = list(counts); heapq.heapify(h); cost = 0
    while len(h) > 1:
        m = heapq.heappop(h) + heapq.heappop(h)
        cost += m; heapq.heappush(h, m)
    return cost


def oracle_huffman(rnd, cases):
    mod = load("huffman.axs")
    mism = []
    for _ in range(cases):
        syms = rnd.sample(range(256), rnd.randint(1, 12))
        table = {s: rnd.randint(1, 50) for s in syms}
        freqs = [A.Con(next(c for c in A.CTORS if c.endswith(".Freq")), [s, c]) for s, c in table.items()]
        codes = A.Interp(mod).call("huffman_codes", [freqs])
        pairs = [(c.fields[0], str(c.fields[1])) for c in codes]
        bits = dict(pairs)
        want = _huffman_cost(list(table.values()))
        problems = []
        if sorted(s for s, _ in pairs) != sorted(syms): problems.append("symbols not covered exactly once")
        if any(set(b) - {"0", "1"} for b in bits.values()): problems.append("non-binary code")
        cs = list(bits.values())
        if any(i != j and cs[j].startswith(cs[i]) for i in range(len(cs)) for j in range(len(cs))):
            problems.append("not prefix-free")
        got = sum(table[s] * len(b) for s, b in bits.items())
        if got != want: problems.append(f"total length {got}, optimal {want}")
        total = A.Interp(mod).call("total_bits", [freqs])
        if total != want: problems.append(f"total_bits {total}, optimal {want}")
        if problems:
            mism.append({"freqs": table, "codes": bits, "problems": problems})
    return {"cases": cases, "mismatches": mism}


def _rand_regex(rnd):
    def atom():
        r = rnd.random()
        if r < 0.5: return rnd.choice("abc")
        if r < 0.65: return "."
        return rnd.choice(["[ab]", "[^a]", "[a-b]", "[b-c]", "[^bc]", "[ac]"])
    p = "^" if rnd.random() < 0.2 else ""
    for _ in range(rnd.randint(0, 5)):
        p += atom() + rnd.choice(["", "", "*", "+", "?"])
    return p + ("$" if rnd.random() < 0.2 else "")


def oracle_regex(rnd, cases):
    mod = load("regex.axs")
    mism = []
    for _ in range(cases):
        p = _rand_regex(rnd)
        s = "".join(rnd.choice("abcd") for _ in range(rnd.randint(0, 6)))
        got = A.Interp(mod).call("regex_match", [p, s])
        want = re.fullmatch(p, s) is not None
        if got != want:
            mism.append({"pattern": p, "text": s, "axon": got, "python": want})
    return {"cases": cases, "mismatches": mism}


def _fnv1a64(data):
    h = 0xcbf29ce484222325
    for b in data: h = ((h ^ b) * 0x100000001b3) % 2**64
    return h


def oracle_checksum(rnd, cases):
    mod = load("checksum.axs")
    mism = []
    for _ in range(cases):
        data = bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 64)))
        xs = list(data)
        for fn, want in (("crc32", zlib.crc32(data)), ("adler32", zlib.adler32(data)), ("fnv1a", _fnv1a64(data))):
            got = A.Interp(mod).call(fn, [xs])
            if got != want:
                mism.append({"fn": fn, "input": data.hex(), "axon": int(got), "python": want})
    return {"cases": 3 * cases, "mismatches": mism}


ORACLES = {"math_stats": oracle_math_stats, "huffman": oracle_huffman, "regex": oracle_regex,
           "checksum": oracle_checksum}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("oracles", nargs="*", help=f"any of {', '.join(ORACLES)} (default: all)")
    a = ap.parse_args(argv)
    unknown = [n for n in a.oracles if n not in ORACLES]
    if unknown: ap.error(f"unknown oracle(s): {', '.join(unknown)}")
    out = {}
    for name in a.oracles or list(ORACLES):
        r = ORACLES[name](random.Random(a.seed), a.cases)
        r["mismatch_count"] = len(r["mismatches"])
        r["mismatches"] = r["mismatches"][:10]
        out[name] = r
    bad = [n for n, r in out.items() if r["mismatch_count"]]
    print(json.dumps({"ok": not bad, "oracles": out,
                      "summary": f"FAIL: mismatches in {', '.join(bad)}" if bad else
                                 "OK: " + ", ".join(f"{n} {r['cases']} cases" for n, r in out.items()) + ", 0 mismatches"},
                     indent=2, default=str))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
