#!/usr/bin/env python3
"""Differential test of the Rust backend: run every pure function on the same inputs in the Axon
interpreter and in the compiled Rust crate, and compare **outcomes** — either a printed value, or
an error whose message must match the Rust panic text exactly (ToDo P0-2).

usage: python3 tools/difftest.py FILE.ax [CASES_PER_FN]
"""
import os, random, signal, subprocess, sys, tempfile, json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A
import axon_rust as R


def lit(v, t):
    """An Axon runtime value as a Rust expression of type rty(t)."""
    if t == "Int":
        return "i64::MIN" if v == -(2**63) else f"{v}i64"
    if t == "Float":
        if v != v: return "f64::NAN"
        if v == float("inf"): return "f64::INFINITY"
        if v == float("-inf"): return "f64::NEG_INFINITY"
        return f"{repr(v)}f64"
    if t == "U64": return f"{int(v)}u64"
    if t == "Bool": return "true" if v else "false"
    if t == "Str": return f"Rc::<str>::from({R.rstr(v)})"
    if t == "Unit": return "()"
    if t[0] == "List":
        if not v: return f"Rc::new(Vec::<{R.rty(t[1])}>::new())"
        return "Rc::new(vec![" + ", ".join(lit(x, t[1]) for x in v) + "])"
    if t[0] == "Option": return f"Some({lit(v.fields[0], t[1])})" if v.ctor == "Some" else "None"
    tn = str(t[1])
    if "." in tn:
        m, _, f = tn.partition(".")
        tn = f"{R.ident(m)}::{R.ident(f)}"
    fields = A.TYPES[t[1]][v.ctor]
    raw_fields = fields
    tps = A.TARITY.get(t[1], [])
    if tps and len(t) > 2:  # v0.66: generic type — substitute the type arguments into the field types
        sub = dict(zip(tps, t[2]))
        fields = [(n, A.subst(sub, ft)) for n, ft in fields]
    ctor_path = (tn + ("::<" + ", ".join(R.rty(a) for a in t[2]) + ">" if tps and len(t) > 2 and t[2] else "")
                 + f"::{str(v.ctor).rpartition('.')[2] or v.ctor}")  # ToDo R6: the variant's local name
    if not fields: return ctor_path
    args = [f"Rc::new({lit(x, ft)})" if R.is_boxed(rft) else lit(x, ft)
            for x, (_, ft), (_, rft) in zip(v.fields, fields, raw_fields)]
    return ctor_path + "(" + ", ".join(args) + ")"


def main():
    path, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50
    mod = A.load_file(path)
    ck = A.Checker(mod); good = ck.check()
    if ck.errors: print(json.dumps({"ok": False, "errors": ck.errors})); return 1
    old_alarm = signal.signal(signal.SIGALRM, A._alarm)
    try:
        rnd, cases, slow_fns = random.Random(1), [], []
        for fn in mod.fns.values():
            # pure functions, and (ToDo P2-6) functions whose only effect is ffi through C externs
            if (fn.effects - {"ffi"}) or fn.name not in good: continue
            if "ffi" in fn.effects and not A.ffi_runnable(mod, fn): continue
            # a generic function is exercised at Int (comparable, so every Comparable constraint holds)
            inst = {tp: "Int" for tp in getattr(fn, "type_params", [])}
            ptypes = [A.subst(inst, t) for _, t in fn.params]
            if any(A.has_fn(t) for t in ptypes + [fn.ret]):
                continue  # ToDo P1-4 part 2: no generator and no printed form for function values
            tries = ok_cases = slow = 0
            while ok_cases < n and tries < n * 50:
                tries += 1
                args = [A.gen(t, rnd) for t in ptypes]
                it = A.Interp(mod)
                env = {p: v for (p, _), v in zip(fn.params, args)}
                try:
                    ok_req = all(it.ev(r, env, "") for r in fn.requires)
                except (A.AxError, A.AxFail):
                    continue  # a requires that itself overflows rejects the input, like the property tester
                if not ok_req: continue
                try:
                    A.arm(2.0)  # a pathological case must not hang the sweep
                    out = ("ok", A.vshow(it.call(fn.name, args)))
                    ok_cases += 1
                except A._Slow:
                    # R.2 F22: since v0.81 a non-terminating self tail call loops instead of failing
                    # fast with E_DEPTH; like the property tester (W_SLOW), stop trying this function
                    # after 10 slow cases (<= 20 s) instead of spending 2 s on each of n * 50 tries
                    slow += 1
                    if slow >= 10:
                        slow_fns.append(fn.name)
                        break
                    continue
                except A.AxFail:
                    continue  # a declared fail is a valid outcome, not an error to compare
                except A.AxError as e:
                    # Only errors that must coincide in both backends are compared (P0-2): E_OVERFLOW
                    # and builtin preconditions raised inside a function *body*. Contract evaluation
                    # (requires/ensures/invariant/decreases) is interpreter-only — the compiled crate
                    # checks contracts in debug builds only — so those errors are skipped like before.
                    if "/body" in e.d.get("path", "") and (e.d.get("code") == "E_OVERFLOW"
                                                           or e.d["message"].startswith("precondition of builtin")):
                        out = ("err", e.d["message"])
                    else:
                        continue
                finally:
                    A.disarm()
                cases.append((fn.name, args, out, ptypes))
    finally:
        A.disarm()
        signal.signal(signal.SIGALRM, old_alarm)
    with tempfile.TemporaryDirectory() as d:
        info = R.transpile(mod, d)
        os.makedirs(os.path.join(d, "src", "bin"))
        # The harness binary compiles hundreds of monomorphized case closures; at opt-level 3 that
        # takes minutes for large crates (sha256 timed out). The comparison needs no optimization.
        os.makedirs(os.path.join(d, ".cargo"), exist_ok=True)
        with open(os.path.join(d, ".cargo", "config.toml"), "a") as f:
            f.write("\n[profile.release]\nopt-level = 0\n")
        # Each call is isolated: a panic prints a marker line instead of ending the run.
        lines = [f"use {info['crate']}::*;", "use std::rc::Rc;",
                 "fn ax_diff_case(f: impl FnOnce() -> String + std::panic::UnwindSafe) {",
                 "    match std::panic::catch_unwind(f) {",
                 "        Ok(s) => println!(\"{}\", s),",
                 "        Err(e) => println!(\"<panic: {}>\", e.downcast_ref::<String>().cloned()",
                 "            .or_else(|| e.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default().replace('\\n', \" \")),",
                 "    }",
                 "}",
                 # the cases run in a thread with a 1 GiB stack: the interpreter allows 100,000 nested
                 # calls (ToDo P2-5), far deeper than the main thread's 8 MiB at opt-level 0
                 "fn main() {", "    std::panic::set_hook(std::boxed::Box::new(|_| {}));",
                 "    std::thread::Builder::new().stack_size(1 << 30).spawn(ax_diff_cases).unwrap().join().unwrap();",
                 "}", "fn ax_diff_cases() {"]
        for name, args, _, ptypes in cases:
            rust = str(name)
            if "." in rust:
                m, _, f = rust.partition(".")
                rust = f"{R.ident(m)}::{R.ident(f)}"
            else:
                rust = R.ident(rust)
            tps = [tp for tp in getattr(mod.fns[name], "type_params", [])]
            rust += "::<" + ", ".join(R.rty("Int") for _ in tps) + ">" if tps else ""
            call = f"{rust}(" + ", ".join(lit(a, t) for a, t in zip(args, ptypes)) + ")"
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
    # One semantics (P0-2): a value must equal a value, and an error message must equal the panic
    # message exactly — including overflow ("attempt to ... with overflow") and builtin preconditions.
    mism, errs = [], 0
    for c, g in zip(cases, got):
        kind, v = c[2]
        if kind == "err":
            errs += 1
            if g != f"<panic: {v}>":
                mism.append({"fn": c[0], "args": [A.vshow(a) for a in c[1]], "axon": f"<error: {v}>", "rust": g})
        elif g.startswith("<panic: ") or g != v:
            mism.append({"fn": c[0], "args": [A.vshow(a) for a in c[1]], "axon": v, "rust": g})
    per_fn = {}
    for c in cases: per_fn[c[0]] = per_fn.get(c[0], 0) + 1
    print(json.dumps({"ok": not mism and len(got) == len(cases), "cases": len(cases),
                      "per_function": per_fn, "error_outcomes": errs, "mismatches": mism[:10],
                      "slow_functions": slow_fns}, indent=2))
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
