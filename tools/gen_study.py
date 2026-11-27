#!/usr/bin/env python3
"""Generate a large synthetic legacy library + its Axon rewrite, with one planted bug in each
legacy function, to measure how the Axon toolchain scales and catches bugs at volume.

The Axon functions carry exact contracts and (domain ...) clauses so they can be *proved*; the
legacy Python has the same function with a single realistic bug. Running the toolchain over the
two (see STUDY.md) measures: how many bugs `equivtest` finds, how many functions `prove` proves,
the aggregate mutation score, and the wall time.

usage: python3 tools/gen_study.py OUTDIR [INSTANCES_PER_TEMPLATE]
"""
import os, sys


# Each template is a (name, bug_label) plus functions producing (axon_fn, legacy_fn).
def neg(i):
    return (f"(fn neg{i} (params (x Int)) (returns Int) (domain (x -20 20))\n"
            f"  (ensures (= result (- 0 x)))\n"
            f"  (body (- 0 x)))",
            f"def ref_neg{i}(x):\n    return x  # BUG: forgot the negation")


def double(i):
    return (f"(fn double{i} (params (x Int)) (returns Int) (domain (x -20 20))\n"
            f"  (ensures (= result (+ x x)))\n"
            f"  (body (+ x x)))",
            f"def ref_double{i}(x):\n    return x + 1  # BUG: off-by-one")


def absolute(i):
    return (f"(fn abs{i} (params (x Int)) (returns Int) (domain (x -20 20))\n"
            f"  (ensures (and (>= result 0) (or (= result x) (= result (- 0 x)))))\n"
            f"  (body (if (< x 0) (- 0 x) x)))",
            f"def ref_abs{i}(x):\n    return -x if x > 0 else x  # BUG: sign flipped for positives")


def is_even(i):
    return (f"(fn is-even{i} (params (x Int)) (returns Bool) (domain (x -20 20))\n"
            f"  (ensures (= result (= (mod x 2) 0)))\n"
            f"  (body (= (mod x 2) 0)))",
            f"def ref_is_even{i}(x):\n    return x % 2 == 1  # BUG: parity inverted")


def is_pos(i):
    return (f"(fn is-pos{i} (params (x Int)) (returns Bool) (domain (x -20 20))\n"
            f"  (ensures (= result (> x 0)))\n"
            f"  (body (> x 0)))",
            f"def ref_is_pos{i}(x):\n    return x >= 0  # BUG: includes zero")


def sign(i):
    return (f"(fn sign{i} (params (x Int)) (returns Int) (domain (x -20 20))\n"
            f"  (ensures (if (< x 0) (= result -1) (if (> x 0) (= result 1) (= result 0))))\n"
            f"  (body (if (< x 0) -1 (if (> x 0) 1 0))))",
            f"def ref_sign{i}(x):\n    return 0 if x < 0 else (1 if x > 0 else 0)  # BUG: negatives -> 0")


def is_div_by(i):
    k = 3 + (i % 5)
    return (f"(fn is-div-by{i} (params (x Int)) (returns Bool) (domain (x -20 20))\n"
            f"  (ensures (= result (= (mod x {k}) 0)))\n"
            f"  (body (= (mod x {k}) 0)))",
            f"def ref_is_div_by{i}(x):\n    return x % {k + 1} == 0  # BUG: wrong divisor")


def between(i):
    return (f"(fn between{i} (params (x Int) (lo Int) (hi Int)) (returns Bool) (domain (x -6 6) (lo -6 6) (hi -6 6))\n"
            f"  (requires (<= lo hi))\n"
            f"  (ensures (= result (and (>= x lo) (<= x hi))))\n"
            f"  (body (and (>= x lo) (<= x hi))))",
            f"def ref_between{i}(x, lo, hi):\n    return lo < x < hi  # BUG: exclusive bounds")


TEMPLATES = [neg, double, absolute, is_even, is_pos, sign, is_div_by, between]


def main():
    outdir = sys.argv[1]
    per = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    os.makedirs(outdir, exist_ok=True)
    ax, py = ["(module study)"], ["# Synthetic legacy library (each function has one planted bug)."]
    bugs = 0
    for t in TEMPLATES:
        for i in range(per):
            a, p = t(i)
            ax.append(a)
            py.append(p)
            bugs += 1
    open(os.path.join(outdir, "study.ax"), "w").write("\n\n".join(ax) + "\n")
    open(os.path.join(outdir, "legacy.py"), "w").write("\n\n".join(py) + "\n")
    print(f"generated {len(TEMPLATES) * per} functions ({bugs} planted bugs) into {outdir}")


if __name__ == "__main__":
    main()