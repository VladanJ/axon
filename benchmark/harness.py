#!/usr/bin/env python3
"""Score benchmark solutions against hidden test cases.

Both languages are scored as compiled Rust with debug assertions and overflow checks on:
Rust solutions are included directly; Axon solutions are type-checked, transpiled with
axon_rust, and then run by the same harness (their contracts are active).

usage: harness.py score WORKSPACE_ROOT HIDDEN.json OUT.json
       harness.py hidden HIDDEN.json            (write the hidden cases)
"""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import importlib
T = importlib.import_module(os.environ.get("BENCH_TASKS", "tasks"))  # task set: tasks (round 1) or tasks2

J_PRELUDE = r'''
use std::rc::Rc;
trait J { fn j(&self) -> String; }
impl J for i64 { fn j(&self) -> String { self.to_string() } }
impl J for bool { fn j(&self) -> String { self.to_string() } }
impl J for str {
    fn j(&self) -> String {
        let mut o = String::from("\"");
        for c in self.chars() {
            match c { '"' => o.push_str("\\\""), '\\' => o.push_str("\\\\"), '\n' => o.push_str("\\n"),
                      '\r' => o.push_str("\\r"), '\t' => o.push_str("\\t"),
                      c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)), c => o.push(c) }
        }
        o.push('"'); o
    }
}
impl J for String { fn j(&self) -> String { self.as_str().j() } }
impl<T: J> J for Vec<T> { fn j(&self) -> String { format!("[{}]", self.iter().map(|x| x.j()).collect::<Vec<_>>().join(",")) } }
impl<T: J + ?Sized> J for Rc<T> { fn j(&self) -> String { (**self).j() } }
impl<T: J, E> J for Result<T, E> { fn j(&self) -> String { match self { Ok(v) => v.j(), Err(_) => "\"__AXON_FAIL__\"".into() } } }
'''

MAIN = r'''
fn main() {
    use std::io::Write;
    let start: usize = std::env::args().nth(1).map(|s| s.parse().unwrap()).unwrap_or(0);
    std::panic::set_hook(Box::new(|_| {}));
    let cases: Vec<Box<dyn Fn() -> String>> = vec![
CASES    ];
    let out = std::io::stdout();
    for (i, c) in cases.iter().enumerate().skip(start) {
        let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| c()));
        let mut o = out.lock();
        match r { Ok(s) => writeln!(o, "{} OK {}", i, s).unwrap(), Err(_) => writeln!(o, "{} PANIC", i).unwrap() }
        o.flush().unwrap();
    }
}
'''


def rs_str(s):
    out = []
    for ch in s:
        out.append({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r"}.get(ch, ch)
                   if ord(ch) >= 0x20 or ch in "\n\t\r" else f"\\u{{{ord(ch):x}}}")
    return '"' + "".join(out) + '"'


def lit_rust(v, t):
    """Literal for a plain-Rust signature (&str, &[i64], &[Vec<i64>], &[String])."""
    if t == "int": return f"{v}i64"
    if t == "bool": return "true" if v else "false"
    if t == "str": return rs_str(v)
    if t == "ints": return "&[" + ", ".join(f"{x}i64" for x in v) + "][..]" if v else "&Vec::<i64>::new()[..]"
    if t == "strs": return "&vec![" + ", ".join(f"String::from({rs_str(x)})" for x in v) + "][..]" if v \
        else "&Vec::<String>::new()[..]"
    if t == "intss":
        rows = ["vec![" + ", ".join(f"{x}i64" for x in row) + "]" if row else "Vec::<i64>::new()" for row in v]
        return "&vec![" + ", ".join(rows) + "][..]" if v else "&Vec::<Vec<i64>>::new()[..]"
    raise ValueError(t)


def lit_axon(v, t):
    """Literal for the Rust signature generated from Axon (Rc<str>, Rc<Vec<..>>)."""
    if t == "int": return f"{v}i64"
    if t == "bool": return "true" if v else "false"
    if t == "str": return f"Rc::<str>::from({rs_str(v)})"
    if t == "ints": return "Rc::new(vec![" + ", ".join(f"{x}i64" for x in v) + "])" if v else "Rc::new(Vec::<i64>::new())"
    if t == "strs":
        return "Rc::new(vec![" + ", ".join(f"Rc::<str>::from({rs_str(x)})" for x in v) + "])" if v \
            else "Rc::new(Vec::<Rc<str>>::new())"
    if t == "intss":
        return "Rc::new(vec![" + ", ".join(lit_axon(row, "ints") for row in v) + "])" if v \
            else "Rc::new(Vec::<Rc<Vec<i64>>>::new())"
    raise ValueError(t)


CARGO = """[package]
name = "harness"
version = "0.1.0"
edition = "2021"
{deps}
[profile.release]
opt-level = 2
debug-assertions = true
overflow-checks = true
"""


def run_cases(crate_dir, n, timeout=10):
    """Run the harness binary, restarting after a hang; returns {index: 'OK json' | 'PANIC' | 'TIMEOUT'}."""
    exe, res, start = os.path.join(crate_dir, "target", "release", "harness"), {}, 0
    while start < n:
        try:
            p = subprocess.run([exe, str(start)], capture_output=True, text=True, timeout=timeout)
            out, done = p.stdout, True
        except subprocess.TimeoutExpired as e:
            out, done = (e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout or ""), False
        last = start - 1
        for line in out.splitlines():
            m = re.match(r"(\d+) (OK|PANIC) ?(.*)", line)
            if m:
                i = int(m.group(1)); res[i] = m.group(3) if m.group(2) == "OK" else "PANIC"; last = i
        if done and last < n - 1:  # process died (abort / stack overflow) at case last+1
            res[last + 1] = "CRASH"; start = last + 2
        elif not done:
            res[last + 1] = "TIMEOUT"; start = last + 2
        else:
            break
    return res


def build_and_run(work, deps, prelude, calls, n):
    os.makedirs(os.path.join(work, "src"), exist_ok=True)
    open(os.path.join(work, "Cargo.toml"), "w").write(CARGO.format(deps=deps))
    open(os.path.join(work, "src", "main.rs"), "w").write(prelude + MAIN.replace("CASES", calls))
    b = subprocess.run(["cargo", "build", "-q", "--release"], cwd=work, capture_output=True, text=True)
    if b.returncode != 0: return None, b.stderr[-4000:]
    return run_cases(work, n), None


def score_task(lang, ws, t, cases, work):
    name = t["name"]
    if lang == "axon":
        src = os.path.join(ws, "solutions", f"{name}.ax")
        surface = os.path.exists(src + "s")
        if surface: src += "s"
        if not os.path.exists(src): return {"status": "missing"}
        import axon as A, axon_rust as R
        try:
            mod = A.load(open(src).read(), surface=surface)
        except A.AxError as e:
            return {"status": "compile_error", "detail": e.d}
        ck = A.Checker(mod); ck.check()
        if ck.errors: return {"status": "compile_error", "detail": ck.errors[:3]}
        axname = name if surface else name.replace("_", "-")
        fn = mod.fns.get(axname)
        want = [A.parse_type(A.parse(T.AXON_T[pt])[0], "") for _, pt in t["params"]]
        if fn is None or [pt for _, pt in fn.params] != want:
            return {"status": "signature_mismatch"}
        info = R.transpile(mod, os.path.join(work, "sol"))
        deps = f'[dependencies]\nsol = {{ path = "sol", package = "{info["crate"]}" }}\n'
        prelude, call = J_PRELUDE + "use sol::*;\n", R.rust_paths(mod)[axname]
        lit = lit_axon
    else:
        src = os.path.join(ws, "solutions", name, "src", "lib.rs")
        if not os.path.exists(src): return {"status": "missing"}
        deps, prelude, call, lit = "", J_PRELUDE + f'#[path = "{src}"]\n#[allow(dead_code)]\nmod sol;\nuse sol::*;\n', name, lit_rust
    calls = "".join(f"        Box::new(|| {call}({', '.join(lit(a, pt) for a, (_, pt) in zip(c['args'], t['params']))}).j()),\n"
                    for c in cases)
    res, err = build_and_run(work, deps, prelude, calls, len(cases))
    if res is None: return {"status": "compile_error", "detail": err}
    passed, fails = 0, []
    for i, c in enumerate(cases):
        got = res.get(i, "MISSING")
        ok = False
        if got not in ("PANIC", "TIMEOUT", "CRASH", "MISSING"):
            try: ok = json.loads(got) == c["expected"] and type(json.loads(got)) == type(c["expected"])
            except json.JSONDecodeError: ok = False
        if ok: passed += 1
        elif len(fails) < 5: fails.append({"args": c["args"], "expected": c["expected"], "got": got})
    return {"status": "ok", "passed": passed, "total": len(cases), "failures": fails}


def main():
    if sys.argv[1] == "hidden":
        json.dump(T.hidden_cases(), open(sys.argv[2], "w"), ensure_ascii=False); return
    root, hidden, out = sys.argv[2], json.load(open(sys.argv[3])), sys.argv[4]
    results = {}
    for lang_ws in sorted(os.listdir(root)):
        ws = os.path.join(root, lang_ws)
        if not os.path.isdir(os.path.join(ws, "solutions")): continue
        lang = "axon" if lang_ws.startswith("axon") else "rust"
        results[lang_ws] = {}
        for t in T.TASKS:
            with tempfile.TemporaryDirectory() as work:
                r = score_task(lang, ws, t, hidden[t["name"]], work)
            results[lang_ws][t["name"]] = r
            print(lang_ws, t["name"], r.get("status"), r.get("passed"), "/", r.get("total"), flush=True)
    json.dump(results, open(out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
