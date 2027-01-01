#!/usr/bin/env python3
"""A call reads the same in every message, however its arguments are written (v0.117, reported by Velibor).

`g(a: 1, true, 2)` mixes named and positional arguments. Such a call used to end in an internal error, or in a wrong text, wherever Axon had to print it:
in a test that fails, in a broken `requires` or `ensures`, in `render` and `mutate`, and in `prove`, which then said "not decided" instead of "refuted".

Checked here: the calls of the report, and every way to write a call of three parameters (34), of a function and of a constructor; each in a test, in an `ensures`,
in a `requires`, with `render` and with `prove`. The expected text is put together from the arguments as they are written, not by Axon.

usage: python3 tools/check_calls.py      exit 0 iff everything holds;  AXON_ROOT=DIR tests another checkout"""
import concurrent.futures as cf, itertools, json, os, subprocess, sys, tempfile

ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon_smt  # noqa: E402

HEAD = ("module calls\ntype R { a: Int, b: Str, c: Int }\nfn g(a: Int, b: Bool, c: Int) -> Bool { b && a > c }\nfn s(a: Int, b: Str, c: Int) -> Bool { b == \"\" && a > c }\n"
        "fn of(r: R) -> Bool { r.a > r.c }\n")
REPORTED = [("g", "1, true, 2"), ("g", "a: 1, b: true, c: 2"), ("g", "a: 1, true, 2"), ("g", "1, b: true, c: 2"), ("g", "a: 1, b: true, 2"), ("s", 'a: 1, "xyz", 2'), ("s", 'a: 1, "xyz", c: 2')]


def ways(values):
    """Every way to write the call: which parameters are named, and in which order the arguments stand. The positional ones keep their order."""
    names = list(values); seen = []
    for k in range(len(names) + 1):
        for named in itertools.combinations(names, k):
            for order in itertools.permutations(names):
                rest = [n for n in order if n not in named]
                if rest == [n for n in names if n not in named]: seen.append(", ".join(f"{n}: {values[n]}" if n in named else values[n] for n in order))
    return seen


def run(command, d, name, src):
    p = os.path.join(d, name + ".axs")
    with open(p, "w") as f: f.write(HEAD + src)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), command, p], capture_output=True, text=True, timeout=300)
    try: return json.loads(r.stdout)
    except ValueError: return {"text": r.stdout + r.stderr}  # a crash, or the text of `render`


def main():
    calls = list(REPORTED)
    calls += [("g", w) for w in ways({"a": "1", "b": "true", "c": "2"})] + [("s", w) for w in ways({"a": "1", "b": '"xyz"', "c": "2"})] + [("R", w) for w in ways({"a": "1", "b": '"x, y: z"', "c": "2"})]
    calls = list(dict.fromkeys(calls)); bad = []
    source = [f"of({f}({w}))" if f == "R" else f"{f}({w})" for f, w in calls]
    shown = [s.replace("a: ", "a=").replace("b: ", "b=").replace("c: ", "c=") for s in source]  # how Axon prints a named argument; no value above contains one of these
    n = len(calls)
    programs = {
        "test": ("test", "".join(f"test t{i}: {s}\n" for i, s in enumerate(source))),
        "ensures": ("test", "".join(f"fn e{i}(x: Int) -> Int\n  ensures {s}\n{{ x }}\ntest t{i}: e{i}(1) == 1\n" for i, s in enumerate(source))),
        "requires": ("test", "".join(f"fn e{i}(x: Int) -> Int\n  requires {s}\n{{ x }}\ntest t{i}: e{i}(1) == 1\n" for i, s in enumerate(source))),
        "prove": ("prove", "".join(f"fn e{i}(x: Int) -> Int\n  ensures {s}\n{{ x }}\n" for i, s in enumerate(source))),
        "render": ("render", "".join(f"test t{i}: {s}\n" for i, s in enumerate(source))),
        "mutate": ("mutate", "fn m(x: Int) -> Bool { g(a: x + 1, true, 2) }\ntest t: m(5)\n"),
    }
    with tempfile.TemporaryDirectory(prefix="axon-calls-") as d, cf.ThreadPoolExecutor(4) as ex:
        got = dict(zip(programs, ex.map(lambda k: run(programs[k][0], d, k, programs[k][1]), programs)))
    def differ(what, k, want, have):
        if have != want: bad.append({"where": what, "call": source[k], "expected": want, "got": str(have)[:300]})
    for what in ("test", "ensures", "requires"):
        tests = {t["test"]: t for t in got[what].get("failed_tests", [])}
        for i, text in enumerate(shown):
            t = tests.get(f"t{i}", got[what])
            if what == "test": differ(what, i, text, t.get("failing", t))
            else: differ(what, i, f"{'post' if what == 'ensures' else 'pre'}condition of 'e{i}' violated: {text}", t.get("error", {}).get("message", t))
    if "mutants" not in got["mutate"]: bad.append({"where": "mutate", "got": str(got["mutate"])[:300]})
    lines = got["render"].get("text", "").splitlines()
    for i, text in enumerate(shown):
        if f"test t{i}: {text}" not in lines: bad.append({"where": "render", "call": source[i], "expected": text, "got": str(got["render"])[-300:] if not lines else "another text"})
    z3 = axon_smt.z3 is not None
    if z3:
        functions = {f["fn"]: f for f in got["prove"].get("functions", [])}
        for i in range(n): differ("prove", i, "refuted", functions.get(f"e{i}", got["prove"]).get("status", "crash"))
    what = f"{n} calls, each in a test, an ensures, a requires" + (" and with prove" if z3 else " (prove: skipped, no z3)")
    print(json.dumps({"ok": not bad, "summary": ("OK: " if not bad else f"FAIL ({len(bad)}): ") + what, "failures": bad[:20]}, indent=1, ensure_ascii=False))
    return 0 if not bad else 1


if __name__ == "__main__": sys.exit(main())
