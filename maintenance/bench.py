#!/usr/bin/env python3
"""The maintenance benchmark: an agent changes an existing program that it did not write; hidden tests decide.

  bench.py selftest [--jobs N] [--langs axon,rust] [--tasks a,b]   check the benchmark itself (no model)
  bench.py run MODEL --out DIR [--provider openrouter|ollama|lmstudio|scripted] [--langs axon,rust] [--tools off,on]
               [--tasks a,b] [--repeat N] [--jobs N] [--turns N] [--spend]
  bench.py report DIR

Four conditions: axon or rust, with tools `off` (edit, compile and test, try commands) or `on` (also a behavioural diff
against the original program, in both languages, and for Axon `context`, `impact` and `evidence`).
--langs also takes axon-notes, axon-rules, rust-notes and rust-rules: programs that store facts under rules (rules.py), for 8 of the requests.
"""
import argparse, collections, concurrent.futures as cf, glob, json, os, random, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import reference as R  # noqa: E402
import rules as V  # noqa: E402
import tasks as T  # noqa: E402

SRC = {"axon": "", "rust": "src"}  # where the source files are in a workspace
SRC.update({v: SRC[v.split("-")[0]] for v in V.VARIANTS})
LIMIT = 8000  # characters of tool output that an agent sees
ACTIONS = 30  # actions carried out per reply: small models can repeat one endlessly


def is_axon(lang): return lang.startswith("axon")


# ------------------------------------------------------------------ running a program

def axon_worker(app):
    """In a process of its own: scripts on stdin, outputs on stdout (JSON)."""
    sys.path.insert(0, REPO)
    sys.setrecursionlimit(100000)
    import axon as A
    scripts, out = json.load(sys.stdin), []
    try: mod = A.load_file(os.path.join(app, "app.axs"))
    except A.AxError as e: return json.dump({"build": str(e.d.get("message"))}, sys.stdout)
    ck = A.Checker(mod); ck.check()
    if ck.errors: return json.dump({"build": json.dumps(ck.errors[:3])}, sys.stdout)
    for s in scripts:
        try: out.append([str(x) for x in A.Interp(mod).call("run", [s])])
        except A.AxError as e: out.append(["CRASH " + e.d["code"] + ": " + e.d["message"]])
    json.dump({"outputs": out}, sys.stdout)


def cargo_env(app): return dict(os.environ, CARGO_TARGET_DIR=os.path.join(app, "target"))


def run_app(lang, app, scripts, timeout=300):
    """{"outputs": [[line]]} or {"build": why it does not compile}. A crash is an output that is never right."""
    if is_axon(lang):
        try:
            p = subprocess.run([sys.executable, os.path.abspath(__file__), "axon-worker", app], input=json.dumps(scripts),
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired: return {"outputs": [["TIMEOUT"]] * len(scripts)}
        try: return json.loads(p.stdout)
        except json.JSONDecodeError: return {"build": (p.stderr or p.stdout)[-2000:]}
    b = subprocess.run(["cargo", "build", "-q", "--offline"], cwd=app, capture_output=True, text=True, env=cargo_env(app))
    if b.returncode: return {"build": b.stderr[-3000:]}
    exe, out = next(iter(glob.glob(os.path.join(app, "target", "**", "debug", "warehouse"), recursive=True))), []  # with or without a target triple

    def go(ss):
        try: p = subprocess.run([exe], input="\n---\n".join("\n".join(s) for s in ss) + "\n", capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired: return None, "TIMEOUT"
        if p.returncode: return None, "CRASH " + p.stderr.strip()[-300:]
        return [x.split("\n") for x in p.stdout.rstrip("\n").split("\n---\n")], None
    res, why = go(scripts)
    if res is not None and len(res) == len(scripts): return {"outputs": res}
    for s in scripts:  # one of them crashes: run each on its own
        res, why = go([s]); out.append(res[0] if res else [why])
    return {"outputs": out}


def score(lang, app, task):
    cs = T.cases(task, always=V.flags(lang))
    r = run_app(lang, app, [c["script"] for c in cs])
    if "build" in r: return {"solved": False, "build": r["build"][:1500], "change": 0, "keep": 0}
    good = collections.Counter(c["kind"] for c, o in zip(cs, r["outputs"]) if o == c["expected"])
    n = collections.Counter(c["kind"] for c in cs)
    bad = next(({"kind": c["kind"], "script": c["script"], "expected": c["expected"], "got": o}
                for c, o in zip(cs, r["outputs"]) if o != c["expected"]), None)
    return {"solved": good == n, "change": good["change"], "keep": good["keep"], "of": dict(n), "first_failure": bad}


# ------------------------------------------------------------------ workspaces and tools

def files(lang, ws):
    d = os.path.join(ws, SRC[lang])
    return sorted(f for f in os.listdir(d) if f.endswith((".axs", ".rs")))


def make_workspace(lang, ws):
    shutil.copytree(os.path.join(HERE, lang.split("-")[0]), ws, ignore=shutil.ignore_patterns("target", "Cargo.lock", "*.verify.json"))
    patch(lang, ws, V.VARIANTS.get(lang, []))
    shutil.copytree(ws, ws + ".orig")


def patch(lang, ws, edits):
    for f, old, new in edits:
        p = os.path.join(ws, SRC[lang], f); s = open(p).read()
        if old not in s: raise ValueError(f"{f}: not found: {old[:80]!r}")
        open(p, "w").write(s.replace(old, new))


def shrink(lang, ws, script):
    """Drop commands while the two programs still differ."""
    cur, step = script, max(1, len(script) // 2)
    while True:
        tries = [cur[:i] + cur[i + step:] for i in range(0, len(cur), step)]
        a, b = run_app(lang, ws + ".orig", tries), run_app(lang, ws, tries)
        best = next((t for t, x, y in zip(tries, a["outputs"], b["outputs"]) if x != y), None)
        if best is not None: cur = best
        elif step == 1: return cur
        else: step = max(1, step // 2)
        if step > len(cur): step = max(1, len(cur) // 2)


def behaviour_diff(lang, ws, n=60):
    """What the edit changed, on random sessions of existing commands (not the hidden ones)."""
    rng = random.Random("visible")
    ss = [T.script(rng, "") for _ in range(n)]
    new = run_app(lang, ws, ss)
    if "build" in new: return "The program does not compile:\n" + new["build"]
    old = run_app(lang, ws + ".orig", ss)
    d = [i for i in range(n) if old["outputs"][i] != new["outputs"][i]]
    if not d: return f"No difference in {n} random sessions of existing commands."
    s = shrink(lang, ws, min((ss[i] for i in d), key=len))
    a, b = run_app(lang, ws + ".orig", [s])["outputs"][0], run_app(lang, ws, [s])["outputs"][0]
    return (f"{len(d)} of {n} random sessions of existing commands print something else than before. A small one:\n"
            + "\n".join("> " + x for x in s) + "\nbefore:\n" + "\n".join("  " + x for x in a) + "\nnow:\n" + "\n".join("  " + x for x in b))


def shell(cmd, cwd, timeout=300):
    try: p = subprocess.run(cmd, cwd=cwd, env=cargo_env(cwd), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired: return f"no result after {timeout} s"
    return p.stdout + p.stderr


def axon_test(ws):
    out = shell([sys.executable, os.path.join(REPO, "axon.py"), "test", "app.axs"], ws)
    try: d = json.JSONDecoder().raw_decode(out)[0]  # progress lines from stderr follow
    except ValueError: return out
    d.pop("warnings", None)
    return json.dumps(d, indent=1, ensure_ascii=False)


TOOLS = {"check": "compile and run all tests"}
MORE = {"both": {"diff": "compare the program with the original on random sessions of existing commands; shows a small session that differs"},
        "axon": {"context FN": "a function with the contracts of what it calls (FN is e.g. orders.place)",
                 "impact FN": "what depends on a function", "evidence": "which contracts are proved, tested or unchecked"},
        "rust": {}}


def run_tool(lang, ws, line, tools):
    w = line.split()
    if w == ["check"]: return axon_test(ws) if is_axon(lang) else shell(["cargo", "test", "-q", "--offline"], ws)
    if tools == "on":
        if w == ["diff"]: return behaviour_diff(lang, ws)
        if is_axon(lang) and (len(w) == 2 and w[0] in ("context", "impact") or w == ["evidence"]):
            return shell([sys.executable, os.path.join(REPO, "axon.py"), w[0], "app.axs", *w[1:]], ws)
    return f"unknown tool: {line}"


# ------------------------------------------------------------------ the agent loop

ACTION = re.compile(r"^@(READ|RUN|TRY|EDIT|WRITE|DONE)\b[ \t]*(.*)$", re.M)


def system_prompt(lang, tools):
    ts = dict(TOOLS, **(dict(MORE["both"], **MORE[lang.split("-")[0]]) if tools == "on" else {}))
    guide = "\n\nThe program is written in Axon. This is the complete language guide. "\
        "Here, the guide's `axon.py` commands exist only as the tools listed above; `@RUN check` does both `check` and `test`.\n\n" + \
        open(os.path.join(REPO, "AXON_FOR_LLMS.md")).read() if is_axon(lang) else ""
    return f"""You maintain an existing program, a warehouse with a text command line, written in {'Axon' if lang == 'axon' else 'Rust'}.
You get one change request. Change the program so that it does what the request says and otherwise behaves exactly as before. Hidden
tests check both. You work by writing actions. Each starts with @ at the beginning of a line; you may write several in one reply:

@READ file
@RUN tool
@TRY
commands of the program, one per line: runs them in a new, empty warehouse and shows what is printed
@EDIT file
<<<<
text to replace, copied exactly; it must occur once in the file
====
new text
>>>>
@WRITE file
the whole new content of a file
@DONE

Tools for @RUN:
""" + "\n".join(f"- {k}: {v}" for k, v in ts.items()) + "\n\nWrite @DONE alone, when you are finished and have seen the results of your last actions." + guide


GLUED = re.compile(r"(?<=[^\s`*\"'(@])@(?=(?:READ|EDIT|WRITE)[ \t]+[\w./-]+\.(?:axs|rs)\b|RUN[ \t]+[a-z]+|(?:TRY|DONE)[ \t]*$)", re.M)
NATIVE = re.compile(r"[ \t]*<tool_call>[ \t]*@?(?=(?:READ|RUN|TRY|EDIT|WRITE|DONE)\b)")


def tidy(text):
    """Every action at the start of a line. Models forget the line break ("Let me read it.@READ app.axs") or fall into the
    format of their own tools ("<tool_call>READ app.axs"); until v0.99 such an action was dropped without a word."""
    return GLUED.sub("\n@", NATIVE.sub("\n@", text.replace("</tool_call>", "\n")))


TIDY = [("Let me read it.@READ app.axs", ["READ app.axs"]), ("<tool_call>READ a.axs<tool_call>READ b.axs", ["READ a.axs", "READ b.axs"]),
        ("@READ main.rs@READ lib.rs", ["READ main.rs", "READ lib.rs"]), (">>>>@RUN check", ["RUN check"]), ("Then@TRY\nreport stock", ["TRY"]),
        ("- `@RUN check`: OK\n- **`@RUN diff`**: none\nI ran @RUN check before.", []), ("<tool_call>RUN check</tool_call>", ["RUN check"]),
        ("mail a@b.axs\n@DONE", ["DONE"])]


def do_actions(lang, ws, text, tools, log):
    marks = list(ACTION.finditer(text)); out, done, seen = [], False, set()
    if not marks: log["no action"] += 1; return "No action found. Write actions such as @READ, @EDIT, @RUN or @DONE, each at the start of a line.", False
    for i, m in enumerate(marks[:ACTIONS]):
        kind, arg = m.group(1), m.group(2).strip()
        body = text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip("\n")
        if kind == "READ" and arg in seen: log["repeated read"] += 1; continue  # shown above, and not edited since
        seen = seen | {arg} if kind == "READ" else seen - {arg}
        log[kind.lower() if kind != "RUN" else "run " + arg.split(" ")[0]] += 1
        path = os.path.join(ws, SRC[lang], os.path.basename(arg))
        if kind in ("READ", "EDIT") and (not arg or not os.path.isfile(path)): res = f"no such file: {arg}"
        elif kind == "READ": res = open(path).read()
        elif kind == "RUN": res = run_tool(lang, ws, arg, tools)[:LIMIT]
        elif kind == "TRY":
            r = run_app(lang, ws, [[l for l in body.split("\n") if not l.startswith("```")]], timeout=60)
            res = r["build"] if "build" in r else "\n".join(r["outputs"][0])
        elif kind == "EDIT":
            e = re.search(r"<<<<\n(.*?)\n====\n(.*?)\n?>>>>", body, re.S)
            s = open(path).read()
            if not e: res = "malformed @EDIT: write <<<<, the old text, ====, the new text, >>>>"
            elif s.count(e.group(1)) != 1: res = f"the old text occurs {s.count(e.group(1))} times, not once; nothing changed"
            else: open(path, "w").write(s.replace(e.group(1), e.group(2))); res = "edited"
        elif kind == "WRITE":
            if not os.path.basename(arg).endswith((".axs", ".rs")): res = f"not a source file: {arg}"
            else: open(path, "w").write(re.sub(r"\A```\w*\n|\n```\s*\Z|\n>>>>\s*\Z", "", body) + "\n"); res = "written"
        else: done = len(marks) == 1; res = "" if done else "write @DONE alone, after you have seen these results"
        out.append(f"## {kind} {arg}\n{res}")
    if len(marks) > ACTIONS: out.append(f"Only the first {ACTIONS} of your {len(marks)} actions were carried out."); log["too many actions"] += 1
    return "\n\n".join(out), done


def openrouter(model, messages, a):
    key = os.environ.get("OPENROUTER_API_KEY") or open(os.path.expanduser("~/.openrouter.key")).read().strip()
    req = {"model": model, "messages": messages, "temperature": a.temp, "max_tokens": a.max_tokens}
    for i in range(5):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(req).encode(),
                           {"Content-Type": "application/json", "Authorization": "Bearer " + key}), timeout=600).read())
            c = r["choices"][0]
            return c["message"]["content"] or "", dict(r.get("usage", {}), cut=c.get("finish_reason") == "length")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or i == 4: raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]}")
            time.sleep(10 * (i + 1))


def ollama(model, messages, a):
    req = {"model": model, "messages": messages, "stream": False, "options": {"temperature": a.temp, "num_ctx": 32768, "num_predict": a.max_tokens}}
    r = json.loads(urllib.request.urlopen(urllib.request.Request("http://localhost:11434/api/chat", json.dumps(req).encode(),
                   {"Content-Type": "application/json"}), timeout=1800).read())
    return r["message"]["content"], {"prompt_tokens": r.get("prompt_eval_count", 0), "completion_tokens": r.get("eval_count", 0),
                                     "cut": r.get("done_reason") == "length"}


def lmstudio(model, messages, a):
    """LM Studio's local server. It listens on Windows only, so from WSL the request goes through Windows' curl.exe."""
    url = a.url or "http://localhost:1234/v1/chat/completions"
    body = json.dumps({"model": model, "messages": messages, "temperature": a.temp, "max_tokens": a.max_tokens}).encode()
    curl = "/mnt/c/Windows/System32/curl.exe"
    if os.path.exists(curl):
        p = subprocess.run([curl, "-sS", "-m", "1800", "-H", "Content-Type: application/json", "--data-binary", "@-", url], input=body, capture_output=True)
        raw = p.stdout
        if p.returncode: raise RuntimeError(p.stderr.decode(errors="replace").strip()[:300])
    else: raw = urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=1800).read()
    r = json.loads(raw)
    if "choices" not in r: raise RuntimeError(json.dumps(r.get("error", r))[:300])
    c = r["choices"][0]
    return c["message"].get("content") or "", dict(r.get("usage", {}), cut=c.get("finish_reason") == "length")


GONE = "[This result was removed to save space. Repeat the action if you need it.]"


def fit(messages, a, log):
    """For a model with a small context window (--context): forget the oldest results first. About 3 characters are a token."""
    room = 3 * (a.context - a.max_tokens)
    for m in messages[3:-1]:
        if sum(len(x["content"]) for x in messages) <= room: return
        if m["role"] == "user" and len(m["content"]) > len(GONE): m["content"] = GONE; log["forgotten"] += 1


CALL = {"openrouter": openrouter, "ollama": ollama, "lmstudio": lmstudio}


def scripted(lang, task, tools):
    """An "agent" that knows the solution: reads, writes the patched files, uses every tool, finishes. For testing the loop."""
    edits = V.solution(lang, task)
    yield "I read first.\n" + "\n".join(f"@READ {f}" for f in sorted({e[0] for e in edits}))
    with tempfile.TemporaryDirectory() as d:
        make_workspace(lang, os.path.join(d, "w")); patch(lang, os.path.join(d, "w"), edits)
        yield "\n".join(f"@WRITE {f}\n{open(os.path.join(d, 'w', SRC[lang], f)).read()}" for f in sorted({e[0] for e in edits}))
    yield "@RUN check\n@TRY\nlocation north\nreport stock" + ("\n@RUN diff" if tools == "on" else "") + \
        ("\n@RUN context orders.place\n@RUN impact money.percent" if tools == "on" and is_axon(lang) else "")
    yield "@DONE"


def attempt(job, a):
    lang, tools, task, rep = job
    name = f"{lang}-{tools}-{task}-{rep}"
    ws, t0 = os.path.join(a.out, "work", name), time.time()
    shutil.rmtree(ws, ignore_errors=True); shutil.rmtree(ws + ".orig", ignore_errors=True)
    make_workspace(lang, ws)
    names = "\n".join(f"- {f}: {len(open(os.path.join(ws, SRC[lang], f)).readlines())} lines" for f in files(lang, ws))
    messages = [{"role": "system", "content": system_prompt(lang, tools)},
                {"role": "user", "content": f"The change request:\n\n{T.TASKS[task]}\n\nThe files:\n{names}"}]
    log, usage, done, err = collections.Counter(), collections.Counter(), False, None
    play = scripted(lang, task, tools) if a.provider == "scripted" else None
    for turn in range(a.turns):
        try:
            if a.context: fit(messages, a, log)
            text, u = (next(play), {}) if play else CALL[a.provider](a.model, messages, a)
        except Exception as e:  # noqa: BLE001 — recorded as such, not as a failed attempt
            err = f"{type(e).__name__}: {e}"; break
        for k in ("prompt_tokens", "completion_tokens"): usage[k] += u.get(k) or 0
        text = tidy(text)
        if u.get("cut"):  # the token limit ended the reply: its last action may be incomplete, so it is not carried out
            log["cut off"] += 1; marks = list(ACTION.finditer(text)); text = text[:marks[-1].start()] if marks else ""
        res, done = do_actions(lang, ws, text, tools, log) if text.strip() or not u.get("cut") else ("", False)
        if u.get("cut"): res += f"\n\nYour reply was cut off at {a.max_tokens} tokens, thinking included; its last action was not carried out. Act in smaller steps."
        marks = list(ACTION.finditer(text))
        if len(marks) > ACTIONS: text = text[:marks[ACTIONS].start()]  # the rest was not carried out, and could fill a small context window
        messages += [{"role": "assistant", "content": text}, {"role": "user", "content": res}]
        if done: break
    r = {"lang": lang, "tools": tools, "task": task, "repeat": rep, "model": a.model, "provider": a.provider, "turns": turn + 1, "done": done,
         "actions": dict(log), "tokens": dict(usage), "secs": round(time.time() - t0, 1)}
    r.update({"error": err} if err else score(lang, ws, task))
    json.dump(messages, open(os.path.join(a.out, "transcripts", name + ".json"), "w"), indent=1, ensure_ascii=False)
    shutil.rmtree(os.path.join(ws, "target"), ignore_errors=True); shutil.rmtree(ws + ".orig", ignore_errors=True)
    return r


def cmd_run(a):
    jobs = [(l, t, k, r) for r in range(a.repeat) for k in a.tasks.split(",") for l in a.langs.split(",")
            for t in a.tools.split(",") if l not in V.VARIANTS or k in V.TASKS]
    if a.provider == "openrouter" and not a.spend:
        print(f"{len(jobs)} attempts of up to {a.turns} calls each to {a.model}, paid from your OpenRouter account. Add --spend to start."); return 2
    for d in ("work", "transcripts"): os.makedirs(os.path.join(a.out, d), exist_ok=True)
    with cf.ThreadPoolExecutor(a.jobs) as ex, open(os.path.join(a.out, "attempts.jsonl"), "a") as f:
        for r in ex.map(lambda j: attempt(j, a), jobs):
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
            print(f"{r['lang']:10} tools {r['tools']:3} {r['task']:14} #{r['repeat']} "
                  + (f"ERROR {r['error'][:100]}" if "error" in r else f"{'solved' if r['solved'] else 'FAILED'} in {r['turns']} turns"), flush=True)
    return cmd_report(a)


def wilson(k, n, z=1.96):
    if not n: return 0, 1
    p, d = k / n, 1 + z * z / n
    c, h = p + z * z / (2 * n), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** .5
    return (c - h) / d, (c + h) / d


def cmd_report(a):
    rows = [json.loads(l) for l in open(os.path.join(a.out, "attempts.jsonl"))]
    print("\n| Model | Language | Tools | Solved | 95% interval | Broke old behaviour | Mean turns | Input tokens | Output tokens | Cut-off replies | Errors |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for key in sorted({(r["model"], r["lang"], r["tools"]) for r in rows}):
        mine = [r for r in rows if (r["model"], r["lang"], r["tools"]) == key]
        ok = [r for r in mine if "error" not in r]; k = sum(r["solved"] for r in ok); lo, hi = wilson(k, len(ok))
        broke = sum("build" not in r and r["keep"] < r["of"].get("keep", 0) for r in ok)
        mean = lambda f: round(sum(map(f, ok)) / max(1, len(ok)), 1)
        print("| " + " | ".join(map(str, [*key, f"{k}/{len(ok)}", f"{lo:.0%} to {hi:.0%}", broke, mean(lambda r: r["turns"]),
                                          round(mean(lambda r: r["tokens"].get("prompt_tokens", 0))), round(mean(lambda r: r["tokens"].get("completion_tokens", 0))),
                                          sum(r["actions"].get("cut off", 0) for r in ok), len(mine) - len(ok)])) + " |")
    return 0


# ------------------------------------------------------------------ the benchmark checks itself

def self_job(job):
    lang, task = job; bad = []
    with tempfile.TemporaryDirectory() as d:
        ws = os.path.join(d, "w"); make_workspace(lang, ws)
        cs = T.cases(task, always=V.flags(lang))
        r = run_app(lang, ws, [c["script"] for c in cs])
        if "build" in r: return [f"{lang}: the program does not build: {r['build'][:500]}"]
        for c, o in zip(cs, r["outputs"]):
            if o != R.run(c["script"], V.flags(lang)): bad.append(f"{lang} {task}: the unchanged program differs from the reference: {c['script']} {o}"); break
            if (o == c["expected"]) != (c["kind"] == "keep"): bad.append(f"{lang} {task}: a `{c['kind']}` case does not test that"); break
        try: patch(lang, ws, V.solution(lang, task))
        except ValueError as e: return bad + [f"{lang} {task}: gold patch: {e}"]
        s = score(lang, ws, task)
        if not s["solved"]: bad.append(f"{lang} {task}: the gold patch fails: " + json.dumps(s, ensure_ascii=False)[:2500])
        if task in V.FORGETFUL.get(lang, {}):  # a solution that forgets the rules must compile and fail
            ws = os.path.join(d, "f"); make_workspace(lang, ws); patch(lang, ws, V.FORGETFUL[lang][task])
            s = score(lang, ws, task)
            if s["solved"] or "build" in s: bad.append(f"{lang} {task}: a solution that ignores the rules: " + json.dumps(s, ensure_ascii=False)[:1500])
            elif lang.endswith("-rules") and "invariant" not in str(s) and "CRASH" not in str(s): bad.append(f"{lang} {task}: the broken rule is not reported: " + str(s)[:1500])
    return bad


def cmd_selftest(a):
    if not shutil.which("cargo"): a.langs = ",".join(l for l in a.langs.split(",") if is_axon(l))  # said in the summary
    jobs = [(l, t) for t in a.tasks.split(",") for l in a.langs.split(",") if l not in V.VARIANTS or t in V.TASKS]
    with cf.ProcessPoolExecutor(a.jobs) as ex: bad = [b for r in ex.map(self_job, jobs) for b in r]
    for text, want in TIDY:
        got = [" ".join(x for x in m.groups() if x) for m in ACTION.finditer(tidy(text))]
        if got != want: bad.append(f"actions in {text!r}: {got}")
    print(json.dumps({"summary": f"FAIL: {len(bad)} problems" if bad else
                      f"OK: {len(jobs)} pairs ({a.langs}) of program and request: the unchanged program matches the reference and fails the request, the gold patch passes",
                      "ok": not bad, "problems": bad}, indent=1, ensure_ascii=False))
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["axon-worker"]: axon_worker(sys.argv[2]); sys.exit(0)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("selftest", "run", "report"):
        p = sub.add_parser(c)
        if c == "run": p.add_argument("model")
        if c == "report": p.add_argument("out")
        if c == "run": p.add_argument("--out", required=True)
        p.add_argument("--langs", default="axon,rust" + ("," + ",".join(V.VARIANTS) if c == "selftest" else "")); p.add_argument("--tools", default="off,on")
        p.add_argument("--tasks", default=",".join(T.TASKS)); p.add_argument("--jobs", type=int, default=6)
        p.add_argument("--repeat", type=int, default=1); p.add_argument("--turns", type=int, default=25)
        p.add_argument("--temp", type=float, default=0.2); p.add_argument("--max-tokens", type=int, default=32000)  # thinking counts: 8000 left some models no room to answer
        p.add_argument("--provider", choices=[*CALL, "scripted"], default="openrouter")
        p.add_argument("--spend", action="store_true"); p.add_argument("--url", help="lmstudio: another address")
        p.add_argument("--context", type=int, default=0, help="the context window in tokens, if it is small")
    a = ap.parse_args()
    if getattr(a, "out", None): a.out = os.path.abspath(a.out)
    sys.exit({"selftest": cmd_selftest, "run": cmd_run, "report": cmd_report}[a.cmd](a))
