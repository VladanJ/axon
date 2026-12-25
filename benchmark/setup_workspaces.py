#!/usr/bin/env python3
"""Create the three contestant workspaces: rust, rust-tools, axon.

usage: setup_workspaces.py ROOT
Each workspace gets tasks/*.md (spec + its language's signature + public examples), solution
stubs, and a ./check wrapper that runs the language's tools and logs every attempt to
attempts.jsonl (so iterations are measured, not self-reported).
"""
import json, os, shutil, stat, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import importlib
T = importlib.import_module(os.environ.get("BENCH_TASKS", "tasks"))  # task set: tasks (round 1) or tasks2


def rust_sig(t):
    return f"pub fn {t['name']}(" + ", ".join(f"{p}: {T.RUST_IN[ty]}" for p, ty in t["params"]) + \
        f") -> {T.RUST_OUT[t['ret']]}"


def axon_sig(t):
    return f"(fn {t['name'].replace('_', '-')}\n  (params " + " ".join(f"({p} {T.AXON_T[ty]})" for p, ty in t["params"]) + \
        f")\n  (returns {T.AXON_T[t['ret']]})\n  ...)"


SURF_T = {"int": "Int", "bool": "Bool", "str": "Str", "ints": "List<Int>", "strs": "List<Str>", "intss": "List<List<Int>>"}


def surface_sig(t):
    return f"fn {t['name']}(" + ", ".join(f"{p}: {SURF_T[ty]}" for p, ty in t["params"]) + f") -> {SURF_T[t['ret']]}"


def render(t, lang):
    sig = {"axon": axon_sig, "axon-s": surface_sig, "axon-llm": surface_sig}.get(lang, rust_sig)(t)
    fence = "lisp" if lang == "axon" else "rust"
    where = {"axon": f"`solutions/{t['name']}.ax` (one module; the function name must be exactly as below)",
             "axon-s": f"`solutions/{t['name']}.axs` (the function name and types must be exactly as below)",
             "axon-llm": f"`solutions/{t['name']}.axs` (the function name and types must be exactly as below)"}.get(
        lang, f"`solutions/{t['name']}/src/lib.rs` (keep the exact signature)")
    fname = t["name"].replace("_", "-") if lang == "axon" else t["name"]
    ex = "\n".join(f"- `{fname}({', '.join(json.dumps(a, ensure_ascii=False) for a in args)})` → "
                   f"`{json.dumps(t['ref'](*args), ensure_ascii=False)}`" for args in t["examples"])
    return (f"# Task: {t['name']}\n\n{t['spec']}\n\n## Signature\n\nImplement in {where}:\n\n```{fence}\n{sig}\n```\n\n"
            f"## Examples (inputs/outputs shown as JSON)\n\n{ex}\n\nThe solution is graded on many hidden test cases.\n")


CHECK = r'''#!/usr/bin/env python3
"""./check TASK [KIND] -- run the tools for one task; every call is logged to attempts.jsonl."""
import json, os, subprocess, sys, time
WS = os.path.dirname(os.path.abspath(__file__))
LANG = "{lang}"
EXT = "{ext}"
KINDS = {kinds}
if len(sys.argv) < 2 or (len(sys.argv) > 2 and sys.argv[2] not in KINDS):
    print("usage: ./check TASK [" + "|".join(KINDS) + "]"); sys.exit(2)
task, kind = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else KINDS[0])
env = dict(os.environ, CARGO_TARGET_DIR=os.path.join(WS, "target"))
if LANG == "axon":
    cmd = [sys.executable, os.path.join(WS, "axon", "axon.py"), kind, os.path.join(WS, "solutions", task + EXT)]
    cwd = WS
else:
    cwd = os.path.join(WS, "solutions", task)
    cmd = {{"test": ["cargo", "test", "-q"],
           "clippy": ["cargo", "clippy", "-q", "--all-targets", "--", "-W", "clippy::wildcard_enum_match_arm"],
           "mutants": ["cargo", "mutants", "--dir", ".", "--no-shuffle", "-j", "2"]}}[kind]
    if kind == "mutants": env.pop("CARGO_TARGET_DIR")
t0 = time.time()
p = subprocess.run(cmd, cwd=cwd, env=env)
with open(os.path.join(WS, "attempts.jsonl"), "a") as f:
    f.write(json.dumps({{"ts": t0, "secs": round(time.time() - t0, 2), "task": task, "kind": kind,
                        "ok": p.returncode == 0}}) + "\n")
sys.exit(p.returncode)
'''

CARGO = """[package]
name = "{name}"
version = "0.1.0"
edition = "2021"

[dependencies]
{dev}"""


def make(root):
    for lang in os.environ.get("BENCH_LANGS", "rust,rust-tools,axon").split(","):
        ws = os.path.join(root, lang)
        os.makedirs(os.path.join(ws, "tasks"), exist_ok=True)
        os.makedirs(os.path.join(ws, "solutions"), exist_ok=True)
        for t in T.TASKS:
            open(os.path.join(ws, "tasks", t["name"] + ".md"), "w").write(render(t, lang if lang.startswith("axon") else "rust"))
            if lang.startswith("axon"): continue
            d = os.path.join(ws, "solutions", t["name"])
            os.makedirs(os.path.join(d, "src"), exist_ok=True)
            dev = '\n[dev-dependencies]\nproptest = "1"\n' if lang == "rust-tools" else ""
            open(os.path.join(d, "Cargo.toml"), "w").write(CARGO.format(name=t["name"], dev=dev))
            open(os.path.join(d, "src", "lib.rs"), "w").write(rust_sig(t) + " {\n    todo!()\n}\n")
        kinds = {"rust": ["test"], "rust-tools": ["test", "clippy", "mutants"],
                 "axon": ["test", "check", "mutate", "context", "render"],
                 "axon-s": ["test", "check", "mutate", "render"],
                 "axon-llm": ["test", "check", "prove", "render"]}[lang]
        p = os.path.join(ws, "check")
        open(p, "w").write(CHECK.format(lang="axon" if lang.startswith("axon") else "rust", kinds=json.dumps(kinds),
                                        ext=".axs" if lang in ("axon-s", "axon-llm") else ".ax"))
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        open(os.path.join(ws, "attempts.jsonl"), "w").close()
        if lang == "axon-s":  # surface syntax: implementation, guide and surface examples only
            a = os.path.join(ws, "axon")
            os.makedirs(os.path.join(a, "examples"), exist_ok=True)
            for f in ("axon.py", "axon_surface.py", "SURFACE.md"): shutil.copy(os.path.join(REPO, f), a)
            for f in ("surface.axs", "surface_more.axs"):
                shutil.copy(os.path.join(REPO, "examples", f), os.path.join(a, "examples"))
        if lang == "axon-llm":  # ToDo P3-7 (v0.83): the implementation and AXON_FOR_LLMS.md only
            a = os.path.join(ws, "axon")
            os.makedirs(a, exist_ok=True)
            for f in ("axon.py", "axon_surface.py", "axon_smt.py", "axon_diff.py", "axon_evidence.py", "axon_world.py", "AXON_FOR_LLMS.md"):
                shutil.copy(os.path.join(REPO, f), a)
        if lang == "axon":  # the language: implementation, reference, examples (no benchmark files)
            a = os.path.join(ws, "axon")
            os.makedirs(os.path.join(a, "examples"), exist_ok=True)
            for f in ("axon.py", "SPEC.md"): shutil.copy(os.path.join(REPO, f), a)
            for f in ("basics.ax", "binsearch.ax", "strings.ax", "buggy.ax", "v06.ax"):
                shutil.copy(os.path.join(REPO, "examples", f), os.path.join(a, "examples"))
    print(json.dumps({"ok": True, "root": root, "tasks": len(T.TASKS)}))


if __name__ == "__main__":
    make(sys.argv[1])
