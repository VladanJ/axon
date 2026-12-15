#!/usr/bin/env python3
"""Run a benchmark round with a *local* model (Ollama) — no cloud API needed.

Protocol (honest and publishable): the model gets the cheat sheet (AXON_FOR_LLMS.md) and one
task specification at a time, must produce `solutions/<name>.axs`, and gets at most --feedback
passes of the checker's error JSON. It never sees the reference implementations or the hidden
cases. This is a *weaker* protocol than the agent rounds in BENCHMARK.md (which looped over the
tools themselves); the report must say so.

usage: local_runner.py MODEL [--url URL] [--workspace DIR] [--feedback N] [--temp T]
                             [--num-ctx N] [--score] [--dry-run]

Examples:
  python3 benchmark/local_runner.py qwen2.5-coder:14b-instruct-q6_K --workspace /tmp/round3
  python3 benchmark/local_runner.py codestral:22b-v0.1-q4_K_M --feedback 2 --score \
      --workspace benchmark/results/round3-local
"""
import argparse, json, os, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import setup_workspaces as SW
import tasks2 as T


def ollama(url, model, prompt, temp, num_ctx, num_predict):
    req = json.dumps({"model": model, "prompt": prompt, "stream": False,
                      "options": {"temperature": temp, "num_ctx": num_ctx,
                                  "num_predict": num_predict}}).encode()
    r = urllib.request.urlopen(urllib.request.Request(url + "/api/generate", req,
                                                      {"Content-Type": "application/json"}),
                               timeout=1800)
    return json.loads(r.read())


def openrouter_call(model, prompt, temp, num_predict, api_key, retries=3):
    """OpenAI-compatible chat completion via OpenRouter; retries on 429."""
    req = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                      "temperature": temp, "max_tokens": num_predict}).encode()
    for attempt in range(retries):
        try:
            r = urllib.request.urlopen(urllib.request.Request(
                "https://openrouter.ai/api/v1/chat/completions", req,
                {"Content-Type": "application/json",
                 "Authorization": "Bearer " + api_key}), timeout=600)
            j = json.loads(r.read())
            return {"response": j["choices"][0]["message"]["content"],
                    "eval_count": j.get("usage", {}).get("completion_tokens"),
                    "prompt_eval_count": j.get("usage", {}).get("prompt_tokens")}
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == retries - 1:
                raise
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("openrouter: too many 429s")


def extract_code(text):
    """The first fenced block if present, otherwise the whole response."""
    if "```" in text:
        parts = text.split("```")
        if len(parts) >= 3:
            code = parts[1]
            nl = code.find("\n")
            if nl >= 0 and code[:nl].strip() and not code[:nl].strip().startswith(("fn", "//", "type")):
                code = code[nl + 1:]
            return code.strip()
    return text.strip()


def check(path):
    p = subprocess.run([sys.executable, "axon.py", "check", path], cwd=REPO,
                       capture_output=True, text=True, timeout=300)
    try:
        j = json.loads(p.stdout)
        return j.get("ok", False), j.get("errors", [])
    except json.JSONDecodeError:
        return False, [{"code": "E_TOOL", "message": p.stdout[:2000] + p.stderr[:2000]}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--url", default="http://localhost:11434")
    ap.add_argument("--provider", choices=["ollama", "openrouter"], default="ollama")
    ap.add_argument("--api-key-file", default=os.environ.get("OPENROUTER_API_KEY") or
                    os.path.expanduser("~/.openrouter.key"),
                    help="OpenRouter key file (default: $OPENROUTER_API_KEY or ~/.openrouter.key)")
    ap.add_argument("--workspace", default="/tmp/axon-local-round")
    ap.add_argument("--feedback", type=int, default=1, help="extra passes with the checker's errors")
    ap.add_argument("--temp", type=float, default=0.2)
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--num-predict", type=int, default=4096)
    ap.add_argument("--example", default=None, help="path to one worked .axs example appended to every prompt")
    ap.add_argument("--score", action="store_true", help="run the harness after the round")
    ap.add_argument("--dry-run", action="store_true", help="build prompts and workspaces, no API calls")
    a = ap.parse_args()

    cheat = open(os.path.join(REPO, "AXON_FOR_LLMS.md")).read()
    example = ""
    if a.example:
        example = (f"\n\nHere is one complete, working Axon example file to imitate:\n\n"
                   f"```\n{open(os.path.abspath(a.example)).read()}\n```")
    ws = os.path.abspath(a.workspace)
    sols = os.path.join(ws, "solutions")
    os.makedirs(sols, exist_ok=True)
    attempts = open(os.path.join(ws, "attempts.jsonl"), "a")
    round_summary = {}
    started = time.time()

    for t in T.TASKS:
        name = t["name"]
        spec = SW.render(t, "axon-llm")
        prompt = (f"You are writing Axon code. Here is the complete Axon cheat sheet:\n\n{cheat}\n\n"
                  f"{spec}{example}\nRespond with ONLY the contents of the file, no explanation, no code fence.")
        os.makedirs(os.path.join(ws, "prompts"), exist_ok=True)
        open(os.path.join(ws, "prompts", name + ".txt"), "w").write(prompt)
        if a.dry_run:
            continue
        path = os.path.join(sols, name + ".axs")
        for attempt in range(a.feedback + 1):
            if a.provider == "openrouter":
                key = open(a.api_key_file).read().strip()
                r = openrouter_call(a.model, prompt, a.temp, a.num_predict, key)
            else:
                r = ollama(a.url, a.model, prompt, a.temp, a.num_ctx, a.num_predict)
            code = extract_code(r.get("response", ""))
            open(path, "w").write(code + "\n")
            ok, errors = check(path)
            attempts.write(json.dumps({"task": name, "attempt": attempt,
                                       "prompt_eval": r.get("prompt_eval_count"),
                                       "eval": r.get("eval_count"),
                                       "check_ok": ok, "n_errors": len(errors),
                                       "model": a.model, "provider": a.provider}) + "\n")
            attempts.flush()
            print(f"{name}: attempt {attempt}: check_ok={ok} errors={len(errors)}", flush=True)
            if ok:
                break
            if attempt < a.feedback:
                prompt += (f"\n\nYour previous solution failed `check` with these errors (JSON):\n"
                           f"{json.dumps(errors[:10], ensure_ascii=False)}\n"
                           f"Rewrite the ENTIRE file and output ONLY the corrected file contents.")
        round_summary[name] = {"attempts": attempt + 1, "check_ok": ok, "errors": len(errors)}

    if not a.dry_run:
        json.dump({"model": a.model, "provider": a.provider, "seconds": round(time.time() - started),
                   "tasks": round_summary},
                  open(os.path.join(ws, "round.json"), "w"), indent=2)
        print(json.dumps(round_summary, indent=2))
    if a.score:
        # the harness scores one *contestant* directory per subdirectory of the root:
        # <root>/<contestant starting with "axon">/solutions/*.axs
        cont = os.path.join(ws, "axon-local")
        os.makedirs(os.path.join(cont, "solutions"), exist_ok=True)
        for f in os.listdir(sols):
            if f.endswith(".axs"):
                shutil.copy(os.path.join(sols, f), os.path.join(cont, "solutions", f))
        hidden = os.path.join(HERE, "results", "round2", "hidden.json")
        out = os.path.join(ws, "scores.json")
        env = dict(os.environ, BENCH_TASKS="tasks2")  # round-2 task set, matching hidden.json
        subprocess.run([sys.executable, "harness.py", "score", ws, hidden, out],
                       cwd=HERE, check=True, env=env)
        print("scores written to", out)


if __name__ == "__main__":
    main()
