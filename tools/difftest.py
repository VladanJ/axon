#!/usr/bin/env python3
"""Differential test of the Rust backend: run every pure function on the same random inputs
in the Axon interpreter and in the compiled Rust crate, and compare the printed results.

usage: python3 tools/difftest.py FILE.ax [CASES_PER_FN]
"""
import os, random, subprocess, sys, tempfile, json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A
import axon_rust as R


def lit(v, t):
    """An Axon runtime value as a Rust expression of type rty(t)."""
    if t == "Int": return f"{v}i64"
    if t == "Float": return f"{repr(v)}f64"
    if t == "Bool": return "true" if v else "false"
    if t == "Str": return f"Rc::<str>::from({R.rstr(v)})"
    if t == "Unit": return "()"
    if t[0] == "List":
        if not v: return f"Rc::new(Vec::<{R.rty(t[1])}>::new())"
        return "Rc::new(vec![" + ", ".join(lit(x, t[1]) for x in v) + "])"
    if t[0] == "Option": return f"Some({lit(v.fields[0], t[1])})" if v.ctor == "Some" else "None"
    fields = A.TYPES[t[1]][v.ctor]
    if not fields: return f"{t[1]}::{v.ctor}"
    args = [f"Rc::new({lit(x, ft)})" if R.is_adt(ft) else lit(x, ft) for x, (_, ft) in zip(v.fields, fields)]
    return f"{t[1]}::{v.ctor}(" + ", ".join(args) + ")"


def main():
    path, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50
    mod = A.load(open(path).read(), surface=path.endswith(".axs"))
    ck = A.Checker(mod); good = ck.check()
    if ck.errors: print(json.dumps({"ok": False, "errors": ck.errors})); return 1
    rnd, cases = random.Random(1), []
    for fn in mod.fns.values():
        if fn.effects or fn.name not in good: continue  # pure functions only
        tries = 0
        while sum(1 for c in cases if c[0] == fn.name) < n and tries < n * 50:
            tries += 1
            args = [A.gen(t, rnd) for _, t in fn.params]
            it = A.Interp(mod)
            env = {p: v for (p, _), v in zip(fn.params, args)}
            try:
                if not all(it.ev(r, env, "") for r in fn.requires): continue
                expected = A.vshow(it.call(fn.name, args))
            except (A.AxError, A.AxFail):
                continue
            cases.append((fn.name, args, expected))
    with tempfile.TemporaryDirectory() as d:
        info = R.transpile(mod, d)
        os.makedirs(os.path.join(d, "src", "bin"))
        lines = [f"use {info['crate']}::*;", "use std::rc::Rc;", "fn main() {"]
        for name, args, _ in cases:
            fn = mod.fns[name]
            call = f"{R.ident(name)}(" + ", ".join(lit(a, t) for a, (_, t) in zip(args, fn.params)) + ")"
            lines.append(f'    println!("{{}}", {call}.show_v());')
        lines.append("}")
        with open(os.path.join(d, "src", "bin", "axon_diff.rs"), "w") as f: f.write("\n".join(lines))
        run = subprocess.run(["cargo", "run", "-q", "--release", "--bin", "axon_diff"], cwd=d,
                             capture_output=True, text=True)
        if run.returncode != 0:
            print(json.dumps({"ok": False, "stage": "cargo", "stderr": run.stderr[-3000:]})); return 1
        got = run.stdout.splitlines()
    mism = [{"fn": c[0], "args": [A.vshow(a) for a in c[1]], "axon": c[2], "rust": g}
            for c, g in zip(cases, got) if c[2] != g]
    per_fn = {}
    for c in cases: per_fn[c[0]] = per_fn.get(c[0], 0) + 1
    print(json.dumps({"ok": not mism and len(got) == len(cases), "cases": len(cases),
                      "per_function": per_fn, "mismatches": mism[:10]}, indent=2))
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
