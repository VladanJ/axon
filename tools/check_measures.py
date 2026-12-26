#!/usr/bin/env python3
"""v0.110: the termination measure that nobody wrote.

A `while` without `decreases` gets a measure from its condition. A bad guess stops a correct program, no guess lets an endless loop run until its time is
up, so both are checked: loops that end (written the way models write them) have to give their values, and loops that never end have to stop with
E_DECREASES at once. `!` marks the loops that have no measure on purpose: W_TERMINATION_UNCHECKED.

usage: python3 tools/check_measures.py
"""
import concurrent.futures as cf, json, os, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ENDS = {
    "merge": ("(a: List<Int>, b: List<Int>) -> List<Int>", "var (i, j) = (0, 0)\n var out: List<Int> = []\n while i < a.len() && j < b.len() { if a[i] <= b[j] { out.push(a[i])\n i += 1 } else { out.push(b[j])\n j += 1 } }\n out + a[i..] + b[j..]",
              "([1, 3], [2, 4]) == [1, 2, 3, 4]"),
    "two_ends": ("(s: Str) -> Bool", "var (i, j) = (0, s.len() - 1)\n while i < j { if s[i] != s[j] { return false }\n i += 1\n j -= 1 }\n true", '("abcba") == true'),
    "search": ("(xs: List<Int>, x: Int) -> Int", "var (lo, hi) = (0, xs.len())\n while lo < hi { let m = (lo + hi) / 2\n if xs[m] < x { lo = m + 1 } else { hi = m } }\n lo", "([1, 3, 5], 5) == 2"),
    "insert": ("(xs: List<Int>, x: Int) -> Int", "var j = xs.len()\n while j > 0 && xs[j - 1] > x { j -= 1 }\n j", "([1, 3, -9223372036854775808], 2) == 3"),
    "skip": ("(n: Int) -> Int", "var (i, s) = (0, 0)\n while i < n { if i % 2 == 0 { i += 1\n continue }\n s += i\n i += 1 }\n s", "(5) == 4"),
    "nested": ("(n: Int) -> Int", "var (i, s) = (0, 0)\n while i < n { var j = i\n while j < n { s += 1\n j += 1 }\n i += 1 }\n s", "(4) == 10"),
    "digits": ("(n: Int) -> Int", "var (m, s) = (n, 0)\n while m > 0 { s += m % 10\n m = m / 10 }\n s", "(123) == 6"),
    "factors!": ("(n: Int) -> List<Int>", "var (m, d) = (n, 2)\n var out: List<Int> = []\n while m > 1 { if m % d == 0 { out.push(d)\n m = m / d } else { d += 1 } }\n out", "(12) == [2, 2, 3]"),
    "primes!": ("(n: Int) -> List<Int>", "var ps: List<Int> = []\n var c = 2\n while ps.len() < n { if ps.all(|p| c % p != 0) { ps.push(c) }\n c += 1 }\n ps", "(4) == [2, 3, 5, 7]"),
    "collatz!": ("(n: Int) -> Int", "var (m, k) = (n, 0)\n while m > 1 { if m % 2 == 0 { m = m / 2 } else { m = 3 * m + 1 }\n k += 1 }\n k", "(6) == 8"),
    "queue!": ("(n: Int) -> Int", "var q = [n]\n var seen = 0\n while q.len() > 0 { let x = q[0]\n q = q[1..]\n seen += 1\n if x > 1 { q.push(x / 2)\n q.push(x / 3) } }\n seen", "(6) == 7"),
    "reader!": ("(n: Int) -> Int", "var q = [n]\n var i = 0\n while i < q.len() { if q[i] > 1 { q.push(q[i] / 2) }\n i += 1 }\n i", "(8) == 4"),
    "newton!": ("(x: Float) -> Float", "var g = x\n while g * g - x > 0.001 { g = (g + x / g) / 2.0 }\n g", "(1.0) == 1.0"),
    "float!": ("(x: Float) -> Int", "var (y, k) = (x, 0)\n while y < 3.0 { y = y + 1.0\n k += 1 }\n k", "(0.5) == 3"),
    "text!": ("(n: Int) -> Int", "var s = \"a\"\n while s < \"aaaa\" { s = s + \"a\" }\n s.len()", "(1) == 4"),
    "unsigned!": ("(n: Int) -> U64", "var s = 1u64\n while s < 100u64 { s = s * 2u64 }\n s", "(1) == 128u64"),
    "int_and_text": ("(n: Int) -> Int", "var (i, s) = (0, \"a\")\n while s < \"aaaa\" && i < n { s = s + \"a\"\n i += 1 }\n i", "(9) == 3"),
    "int_and_float": ("(xs: List<Float>, x: Float) -> Int", "var (i, y) = (0, x)\n while y >= 0.0 && i < xs.len() { y = y - xs[i]\n i += 1 }\n i", "([1.0, 2.0, 3.0], 2.5) == 2"),
    "both_bounds": ("(n: Int) -> Int", "var i = 0\n while i < n && i >= -2 { i += 1 }\n i", "(3) == 3"),
    "both_bounds_down": ("(n: Int) -> Int", "var i = n - 1\n while i < n && i >= 0 { i -= 1 }\n i", "(3) == -1"),
    "walk!": ("(n: Int, d: Int) -> Int", "var (r, k) = (1, 0)\n while r >= 0 && r < n && k < 100 { r += d\n k += 1 }\n r", "(3, -1) == -1"),
    "flag!": ("(n: Int) -> Int", "var i = 0\n var go = true\n while go { i += 1\n go = i < n }\n i", "(3) == 3"),
}
ENDLESS = {
    "skipped_step": "while i < n { if i == 3 { continue }\n i += 1 }",
    "skipped_counting": "while i < n { if i == 3 { s += 1\n continue }\n i += 1 }",
    "wrong_way": "while i < n { i -= 1 }",
    "no_step": "while i < n { s += i }",
    "other_variable": "while i < n && s < 9 { let k = i + 1\n if k > n { s += 0 } }",
    "half": "var hi = n\n while i < hi { let m = (i + hi) / 2\n if m < n { i = m } else { hi = m } }",
    "only_one_branch": "while i < n { if i < 2 { i += 1 } else { s += 1 } }",
    "zero_step": "while i < n { i += s }",
    "inner": "while i < n { var j = 0\n while j < n { i += 1 }\n i += 1 }",
}


def run(job):
    kind, name, src = job
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.axs"); open(p, "w").write(src)
        t0 = time.time()
        r = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), "test", p], capture_output=True, text=True, timeout=100)
        rep = json.loads(r.stdout)
    if "summary" not in rep: return kind, name, "refused: " + r.stdout[:300]
    codes, secs = json.dumps(rep), time.time() - t0
    free = "W_TERMINATION_UNCHECKED" in codes
    if kind == "ends":
        if "1/1 unit tests passed" not in rep["summary"]: return kind, name, "a loop that ends is stopped: " + rep["summary"]
        if free != name.endswith("!"): return kind, name, "has no measure" if free else "has a measure, which the table does not expect"
    elif "E_DECREASES" not in codes: return kind, name, "an endless loop is not noticed: " + rep["summary"]
    elif secs > 5: return kind, name, f"noticed only after {secs:.1f} s"
    return kind, name, None


def hashes():
    """The number of a guess must not get into a hash: the same function has one hash, whatever stands before it, whether or not a command checks first, and also
    if it has an error."""
    sys.path.insert(0, ROOT)
    import axon as A
    loops = [f"fn {n.strip('!')}{sig} {{\n {body}\n}}\n" for n, (sig, body, _) in ENDS.items()] + ["fn broken(x: Float) -> Int {\n var y = x\n while y < 3.0 { y = nothing(y) }\n 0\n}\n"]
    out = []
    with tempfile.TemporaryDirectory() as d:
        for order in (loops, loops[::-1]):
            for first in (True, False):
                p = os.path.join(d, "h.axs"); open(p, "w").write("module h\n" + "".join(order)); m = A.load_file(p)
                if first: A.Checker(m).check()
                out.append({n: A.Hasher(m).h(n) for n in m.fns})
        m = A.load_file(p); assert A.Interp(m).call("newton", [1.0]) == 1.0 and A.Interp(m).call("merge", [[1], [0, 2]]) == [0, 1, 2]  # also without a check
    return sorted(n for n in out[0] if len({o[n] for o in out}) > 1)


def main():
    jobs = [("ends", n, f"fn f{sig} {{\n {body}\n}}\ntest t: f{t}\n") for n, (sig, body, t) in ENDS.items()]
    jobs += [("endless", n, f"fn f(n: Int) -> Int {{\n var i = 0\n var s = 0\n {body}\n i + s\n}}\ntest t: f(6) == 6\n") for n, body in ENDLESS.items()]
    with cf.ThreadPoolExecutor(4) as ex: bad = [f"{k} {n}: {why}" for k, n, why in ex.map(run, jobs) if why]
    bad += [f"hash of {n}: depends on what else was read" for n in hashes()]
    print(json.dumps({"ok": not bad, "failures": bad, "summary": f"{'OK' if not bad else 'FAIL'}: {len(ENDS)} loops that end and {len(ENDLESS)} that do not, {len(bad)} judged wrongly"}, indent=2))
    return bool(bad)


if __name__ == "__main__": sys.exit(main())
