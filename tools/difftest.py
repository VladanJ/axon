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
    if t == "U64": return f"{int(v)}u64"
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
        # a generic function is exercised at Int (comparable, so every Comparable constraint holds)
        inst = {tp: "Int" for tp in getattr(fn, "type_params", [])}
        ptypes = [A.subst(inst, t) for _, t in fn.params]
        tries = 0
        while sum(1 for c in cases if c[0] == fn.name) < n and tries < n * 50:
            tries += 1
            args = [A.gen(t, rnd) for t in ptypes]
            it = A.Interp(mod)
            env = {p: v for (p, _), v in zip(fn.params, args)}
            try:
                if not all(it.ev(r, env, "") for r in fn.requires): continue
                expected = A.vshow(it.call(fn.name, args))
            except (A.AxError, A.AxFail):
                continue
            cases.append((fn.name, args, expected, ptypes))
    with tempfile.TemporaryDirectory() as d:
        info = R.transpile(mod, d)
        os.makedirs(os.path.join(d, "src", "bin"))
        # Each call is isolated: a panic prints a marker line instead of ending the run.
        lines = [f"use {info['crate']}::*;", "use std::rc::Rc;",
                 "fn ax_diff_case(f: impl FnOnce() -> String + std::panic::UnwindSafe) {",
                 "    match std::panic::catch_unwind(f) {",
                 "        Ok(s) => println!(\"{}\", s),",
                 "        Err(e) => println!(\"<panic: {}>\", e.downcast_ref::<String>().cloned()",
                 "            .or_else(|| e.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default().replace('\\n', \" \")),",
                 "    }",
                 "}",
                 "fn main() {", "    std::panic::set_hook(Box::new(|_| {}));"]
        for name, args, _, ptypes in cases:
            call = f"{R.ident(name)}(" + ", ".join(lit(a, t) for a, t in zip(args, ptypes)) + ")"
            lines.append(f'    ax_diff_case(|| {call}.show_v());')
        lines.append("}")
        with open(os.path.join(d, "src", "bin", "axon_diff.rs"), "w") as f: f.write("\n".join(lines))
        run = subprocess.run(["cargo", "run", "-q", "--release", "--bin", "axon_diff"], cwd=d,
                             capture_output=True)
        if run.returncode != 0:
            print(json.dumps({"ok": False, "stage": "cargo", "stderr": run.stderr.decode(errors="replace")[-3000:]}))
            return 1
        # One value per line: `show` escapes \n, but splitlines() and text mode's universal newlines
        # also break on \r, \x1c-\x1e, \x85, \u2028..., which can appear raw inside a shown string.
        got = run.stdout.decode("utf-8").split("\n")[:-1]
    # The interpreter's Int is unbounded while compiled code uses i64 and panics on overflow (the
    # documented limit), so those cases are counted separately; any other difference is a mismatch.
    overflow = [c[0] for c, g in zip(cases, got) if g.startswith("<panic: attempt to") and "overflow" in g]
    mism = [{"fn": c[0], "args": [A.vshow(a) for a in c[1]], "axon": c[2], "rust": g}
            for c, g in zip(cases, got) if c[2] != g and not (g.startswith("<panic: attempt to") and "overflow" in g)]
    per_fn = {}
    for c in cases: per_fn[c[0]] = per_fn.get(c[0], 0) + 1
    print(json.dumps({"ok": not mism and len(got) == len(cases), "cases": len(cases),
                      "per_function": per_fn, "i64_overflow": len(overflow), "mismatches": mism[:10]}, indent=2))
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
