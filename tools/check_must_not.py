#!/usr/bin/env python3
"""Must-not-check suites with the expected error code in each file's header comment
(ToDo P1-4: "one small file per case, the expected error code in a header comment, and a script
that verifies the codes").

A case file starts with `// expect: E_CODE  (why)` (surface) or `; expect: E_CODE  (why)` (core).
The case passes iff loading + checking it reports exactly that code first (a load-time error
counts). A case that checks cleanly, reports another code, or crashes fails the suite.

usage: python3 tools/check_must_not.py [DIR...]   (default: examples/fn_bad examples/constraint_bad
       examples/ffi_bad)
exit 0 iff every case produced its expected code.
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402

DEFAULT = ["examples/fn_bad", "examples/constraint_bad", "examples/ffi_bad"]


def expected(path):
    with open(path) as fh:
        m = re.match(r"\s*(?://|;)\s*expect:\s*(E_[A-Z_]+)", fh.readline())
    return m.group(1) if m else None


def first_code(path):
    try:
        mod = A.load_file(path)
        ck = A.Checker(mod)
        ck.check()
        if ck.errors:
            return ck.errors[0]["code"], ck.errors[0].get("message", "")
        return None, "checked without error"
    except A.AxError as e:
        return e.d["code"], e.d.get("message", "")
    except Exception as e:  # a crash is never the expected outcome (G12)
        return "E_INTERNAL", f"{type(e).__name__}: {e}"


def main(argv):
    dirs = argv or DEFAULT
    cases, ok = [], True
    for d in dirs:
        for p in sorted(glob.glob(os.path.join(ROOT, d, "*.ax")) + glob.glob(os.path.join(ROOT, d, "*.axs"))):
            want = expected(p)
            got, msg = first_code(p)
            good = want is not None and got == want
            ok = ok and good
            cases.append({"file": os.path.relpath(p, ROOT), "expected": want, "got": got, "ok": good,
                          **({} if good else {"message": msg})})
    n_ok = sum(c["ok"] for c in cases)
    print(json.dumps({"ok": ok and bool(cases), "cases": cases,
                      "summary": f"{'OK' if ok and cases else 'FAIL'}: {n_ok}/{len(cases)} must-not cases "
                                 f"produced their expected error"}, indent=2))
    return 0 if ok and cases else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
