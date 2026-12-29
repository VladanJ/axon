"""One question to Axon about one program, and its answer in few words. Used in the browser and by tools/tour_page.py,
so that a recorded answer and a live one are made in the same way."""
import contextlib, io, json, os, re, shutil, sys, tempfile
import axon

NOT_INPUTS = {"fn", "status", "smt", "obligation", "fix", "_fix", "error", "path", "line", "reason", "cases", "hint", "secs"}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err): axon.main(list(argv))
    return json.loads(out.getvalue())


def value(text):
    """`(Concert 10 1)` as it is written in a program: `Concert(10, 1)`."""
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+', text)
    def one(i):
        if tokens[i] != "(": return tokens[i], i + 1
        parts, i = [], i + 1
        while tokens[i] != ")": x, i = one(i); parts.append(x)
        head, rest = (parts[0], parts[1:]) if parts else ("", [])
        if head in ("list", "nil"): return "[" + ", ".join(x for x in rest if head == "list") + "]", i + 1
        if head[:1].isupper(): return head + ("(" + ", ".join(rest) + ")" if rest else ""), i + 1
        return "(" + " ".join(parts) + ")", i + 1
    try: x, end = one(0)
    except IndexError: return text
    return x if end == len(tokens) else text


def call(fn, inputs): return f"{fn}({', '.join(f'{k}: {value(v)}' for k, v in inputs.items())})"


def why(code, message, error):
    rule = message.split(": ", 1)[-1]
    if code == "E_OVERFLOW": return "The result of this step does not fit in an Int (64 bits)."
    if code == "E_REQUIRES":
        who = re.search(r"precondition of (?:builtin )?'([^']+)'", message)
        return f"It breaks a rule of {who.group(1)}: {rule}" if who else f"It breaks a rule of {message.split(':')[0]}."
    if code == "E_ENSURES": return f"The promise is broken: {rule}"
    if code == "E_TYPE_INVARIANT":
        made = ", ".join(f"{k}: {value(v)}" for k, v in error.get("args", {}).items())
        return f"It would make a value that is not allowed{f' ({made})' if made else ''}. The rule: {rule}"
    if code == "E_FAILS": return "It fails, although no `fails if` condition holds." if "failed, although" in message or "it fails" in message else "It does not fail, although a `fails if` condition holds."
    return message[:1].upper() + message[1:]


def ask(path, before=None):
    said = []
    def tool(name, *files):
        d = run(name, *files); said.append([name, d]); return d
    def answer(kind, **more): return {"kind": kind, **more, "said": said}
    d = tool("check", path)
    if d.get("errors"):
        e = d["errors"][0]
        return answer("error", line=e.get("line"), why=e["message"], fix=e.get("fix"))
    if before:
        d = tool("diff", before, path)
        changed = [f for f in d["functions"] if f["status"] == "changed"]
        if changed:
            f = changed[0]
            return answer("changed", line=None, call=call(f["fn"], f["input"]), why=f"It was {value(f['old'])}, and now it is {value(f['new'])}.", others=len(changed) - 1)
    t = tool("test", path)
    for f in t.get("failed_tests", []):
        if "trace" in f:
            steps = [s.split(": ", 1) for s in f["trace"]]
            return answer("order", line=f.get("line"), why=f["why"], states=f["model"]["states"], trace=[[who, value(state)] for who, state in steps])
        return answer("test", line=f.get("line"), call=f["test"], why=f"It gives {value(f['got'])}, and {value(f['expected'])} was expected." if "got" in f else (f.get("error") or {}).get("message", "It does not hold."))
    found = [(call(c["fn"], c["input"]), c["error"].get("line"), why(c["error"]["code"], c["error"]["message"], c["error"])) for c in t.get("counterexamples", [])]
    p = tool("prove", path)
    for f in p.get("functions", []):
        if f["status"] == "refuted": found.append((call(f["fn"], {k: v for k, v in f.items() if k not in NOT_INPUTS}), f.get("line"), why(f.get("error"), f.get("obligation") or "", {})))
    if found:
        c, line, text = min(found, key=lambda x: len(x[0]))
        return answer("input", line=line, call=c, why=text)
    if t.get("incomplete"):
        h = next(w for w in t["warnings"] if w["code"] == "W_HOLE")
        return answer("hole", line=h["line"], why=h["message"], scope=h["in_scope"])
    models = [m["searched"] for m in t.get("models", [])]
    status = {f["fn"]: f for f in p.get("functions", [])}
    proved = [n for n, f in status.items() if f["status"] == "proved"]
    open_ = [[n, f.get("reason") or ""] for n, f in status.items() if f["status"] == "unbounded"]
    same = bool(before) and [f["fn"] for f in said[1][1]["functions"] if f["status"] != "changed"]
    kind = "every order" if models else "tested" if open_ or not proved else "same" if before else "proved"
    return answer(kind, line=None, proved=proved, open=open_, models=models, same=same or [])


def indented(code):
    """Generated Rust has no indentation inside a loop; make it readable."""
    out, depth = [], 0
    for line in code.split("\n"):
        line = line.strip(); bare = re.sub(r'"(?:\\.|[^"\\])*"', "", line)
        first = len(bare) - len(bare.lstrip("}) "))
        out.append("    " * max(0, depth - bare[:first].count("}")) + line)
        depth += bare.count("{") - bare.count("}")
    return "\n".join(out)


def rust(path):
    """The part of the Rust crate that comes from the program itself, without Axon's small runtime library."""
    d = run("check", path)
    if d.get("errors"): return "// Rust is only written for a program that passes `check`."
    folder = tempfile.mkdtemp()
    try:
        d = run("rust", path, folder)
        if not d.get("ok"): return "// " + d["errors"][0]["message"]
        return indented(open(os.path.join(folder, "src/lib.rs")).read().split("use std::result::Result as AxResult;", 1)[-1].split("\n", 1)[-1].strip())
    finally: shutil.rmtree(folder)
