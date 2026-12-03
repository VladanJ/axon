#!/usr/bin/env python3
"""The negative suite for modules and imports (ToDo P1-3, v0.65).

Each case in examples/modules_bad/ must fail to load with exactly the expected error code.
Run: python3 tools/check_modules_bad.py   (exit 0 = every case produced its expected error)
"""
import sys, os, json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import axon as A  # noqa: E402

CASES = [  # (file relative to examples/modules_bad, expected error code)
    ("cycle_a.axs", "E_IMPORT_CYCLE"),
    ("missing.axs", "E_IMPORT"),
    ("clash.axs", "E_DUPLICATE"),
    ("private.axs", "E_PRIVATE"),
    # ToDo R6 (v0.71): imported types — qualified constructors, exhaustive matches, and the
    # unqualified forms that must stay unknown outside the declaring module
    ("unknown_imported_type.axs", "E_TYPE_SYNTAX"),
    ("unqualified_ctor.axs", "E_UNBOUND"),
    ("nonexhaustive_imported.axs", "E_NONEXHAUSTIVE"),
    ("unqualified_pattern.axs", "E_TYPE"),
]


def main():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "modules_bad")
    results, ok = [], True
    for fname, code in CASES:
        try:
            m = A.load_file(os.path.join(root, fname))
            ck = A.Checker(m)
            ck.check()  # most cases fail at load; the R6 type cases fail in the checker
            if ck.errors:
                e = ck.errors[0]
                good = e["code"] == code
                ok = ok and good
                results.append({"file": fname, "expected": code, "ok": good,
                                "got": e["code"], "message": e["message"]})
            else:
                results.append({"file": fname, "expected": code, "ok": False,
                                "got": "loaded and checked successfully (no error)"})
                ok = False
        except A.AxError as e:
            got = e.d["code"]
            good = got == code
            ok = ok and good
            results.append({"file": fname, "expected": code, "ok": good, "got": got,
                            "message": e.d["message"]})
        except Exception as e:  # internal errors also fail the case
            results.append({"file": fname, "expected": code, "ok": False,
                            "got": f"internal: {e}"})
            ok = False
    print(json.dumps({"summary": ("OK" if ok else "FAIL") + f": {sum(r['ok'] for r in results)}/{len(CASES)}"
                      " negative module cases produced their expected error",
                      "ok": ok, "cases": results}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
