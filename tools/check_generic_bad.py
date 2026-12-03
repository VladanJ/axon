#!/usr/bin/env python3
"""The must-not suite for generic sum types (ToDo P1-4 part 1, v0.66) plus the hash-stability
check: renaming a type parameter of a generic sum type must not change any function's hash.

Run: python3 tools/check_generic_bad.py   (exit 0 = every case produced its expected error,
and the type-parameter rename left every hash unchanged)
"""
import sys, os, re, json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import axon as A  # noqa: E402

CASES = [  # (file relative to examples/generic_bad, expected error code)
    ("gb01_bare_generic.axs", "E_TYPE_SYNTAX"),
    ("gb02_wrong_arity.axs", "E_TYPE_SYNTAX"),
    ("gb03_wrong_arg.axs", "E_TYPE"),
    ("gb04_bad_field_type.axs", "E_TYPE"),
    ("gb05_nonexhaustive.axs", "E_NONEXHAUSTIVE"),
    ("gb06_ctor_arity.axs", "E_ARITY"),
    ("gb07_wrong_ctor.axs", "E_TYPE"),
    ("gb08_rigid_param.axs", "E_TYPE"),
    ("gb09_rigid_arg.axs", "E_TYPE"),
    ("gb10_missing_field.axs", "E_UNBOUND"),
    ("gb11_field_on_sum.axs", "E_TYPE"),
    ("gb12_dup_param.axs", "E_FORM"),
    ("gb13_param_clash.axs", "E_FORM"),
    ("gb14_non_type_arg.axs", "E_SYNTAX"),
    ("gb15_record_field_type.axs", "E_TYPE"),
    ("gb16_nested_mismatch.axs", "E_TYPE"),
    # ToDo R7 (v0.72): the same `?`-typed payload used as Int in one match and as a list in the
    # next — the flexible inference variable must conflict, not silently act as a wildcard
    ("gb17_infer_conflict.axs", "E_TYPE"),
    # ToDo R16 (v0.78): the conflict message names the type fixed by the first use and both lines
    ("gb18_infer_conflict_method.axs", "E_TYPE",
     r"used as Int at line 9 .* and as a list .* at line 10"),
]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def first_error_code(mod):
    ck = A.Checker(mod)
    try:
        ck.check()
    except Exception as e:
        return f"internal: {e}"
    return (ck.errors[0]["code"], ck.errors[0].get("message", "")) if ck.errors else (None, "")


def main():
    bad_dir = os.path.join(ROOT, "examples", "generic_bad")
    results, ok = [], True
    for fname, code, *msg_re in CASES:
        try:
            mod = A.load_file(os.path.join(bad_dir, fname))
            got, msg = first_error_code(mod)
        except A.AxError as e:  # a load-time error counts if it is the expected code
            got, msg = e.d["code"], e.d.get("message", "")
        good = got == code and all(re.search(r, msg) for r in msg_re)
        ok = ok and good
        r = {"file": fname, "expected": code, "ok": good, "got": got}
        if msg_re:
            r["message"] = msg
        results.append(r)
    # hash stability: renaming type parameters must not change any hash (v0.58-style)
    src = open(os.path.join(ROOT, "examples", "generic_types.axs")).read()
    renamed = re.sub(r"\bT\b", "X", re.sub(r"\bE\b", "Y", src))
    mA = A.load(src, surface=True)
    mB = A.load(renamed, surface=True)
    hA, hB = A.Hasher(mA), A.Hasher(mB)
    changed = [n for n in mA.fns if hA.h(n) != hB.h(n)]
    ok = ok and not changed
    rename_case = {"ok": not changed, "changed": changed,
                   "compared": len(mA.fns),
                   "note": "renaming every type parameter of the generic types (T->X, E->Y) "
                           "must leave all function hashes unchanged"}
    print(json.dumps({
        "summary": ("OK" if ok else "FAIL") + f": {sum(r['ok'] for r in results)}/{len(CASES)}"
                   " must-not cases produced their expected error, and the type-parameter rename "
                   f"changed {len(changed) if changed else 'no'} hashes",
        "ok": ok, "cases": results, "rename": rename_case}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
