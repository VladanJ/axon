#!/usr/bin/env python3
"""The agent-loop harness: the model sees its own file and the full tool output every iteration.

Round 2d (7/7) used an agent loop; rounds 3-9 showed one-shot + appended-errors is the weak
protocol. This harness gives any model (Ollama or OpenRouter) the same loop: the workspace file
is shown in the prompt together with the full check/test output, the model returns the corrected
file, until green or the iteration budget runs out. The model never drives the tools itself
(the honest difference from round 2d); the harness drives, the model edits.

usage: agent_runner.py MODEL --provider openrouter --workspace DIR [--iterations N]
"""
import argparse, json, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import local_runner as LR
import setup_workspaces as SW
import tasks2 as T


def tool(path, cmd):
    p = subprocess.run([sys.executable, "axon.py", cmd, path], cwd=REPO,
                       capture_output=True, text=True, timeout=300)
    try:
        j = json.loads(p.stdout)
        return j.get("ok", False), j
    except json.JSONDecodeError:
        return False, {"errors": [{"code": "E_TOOL", "message": p.stdout[:2000] + p.stderr[:2000]}]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--provider", choices=["ollama", "openrouter"], default="ollama")
    ap.add_argument("--url", default="http://localhost:11434")
    ap.add_argument("--api-key-file", default=os.environ.get("OPENROUTER_API_KEY") or
                    os.path.expanduser("~/.openrouter.key"))
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--iterations", type=int, default=6, help="model edits per task (incl. the first write)")
    ap.add_argument("--example", default=None)
    ap.add_argument("--temp", type=float, default=0.2)
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--num-predict", type=int, default=2048)
    ap.add_argument("--score", action="store_true")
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
    summary, started = {}, time.time()

    for t in T.TASKS:
        name = t["name"]
        spec = SW.render(t, "axon-llm")
        base = (f"You are writing Axon code. Here is the complete Axon cheat sheet:\n\n{cheat}\n\n"
                f"{spec}{example}\n")
        path = os.path.join(sols, name + ".axs")
        open(path, "w").write("// TODO: implement\n")  # the model starts from a stub it can see
        green = False
        for it in range(a.iterations):
            cur = open(path).read()
            prompt = base
            if it > 0:
                prompt += ("\n\n## Current file (edit it)\n\n```\n" + cur + "\n```\n\n"
                           "## Latest tool output (fix everything it reports)\n\n```\n"
                           + json.dumps(last_out, ensure_ascii=False)[:6000] + "\n```")
            prompt += ("\nRespond with ONLY the complete corrected file contents, no explanation, "
                       "no code fence.")
            if a.provider == "openrouter":
                r = LR.openrouter_call(a.model, prompt, a.temp, a.num_predict,
                                       open(a.api_key_file).read().strip())
            else:
                r = LR.ollama(a.url, a.model, prompt, a.temp, a.num_ctx, a.num_predict)
            open(path, "w").write(LR.extract_code(r.get("response", "")) + "\n")
            ok, out = tool(path, "check")
            last_out = out
            attempts.write(json.dumps({"task": name, "iteration": it, "provider": a.provider,
                                       "model": a.model, "eval": r.get("eval_count"),
                                       "check_ok": ok}) + "\n")
            attempts.flush()
            print(f"{name}: iteration {it}: check_ok={ok}", flush=True)
            if ok:
                green = True
                break
        # the full loop: a file that checks is also property-tested; feed failures back once
        if green:
            ok, out = tool(path, "test")
            if not ok:
                prompt = (base + "\n\n## Current file (edit it)\n\n```\n" + open(path).read() +
                          "\n```\n\n## Latest tool output (fix everything it reports)\n\n```\n" +
                          json.dumps(out, ensure_ascii=False)[:6000] + "\n```" +
                          "\nRespond with ONLY the complete corrected file contents.")
                if a.provider == "openrouter":
                    r = LR.openrouter_call(a.model, prompt, a.temp, a.num_predict,
                                           open(a.api_key_file).read().strip())
                else:
                    r = LR.ollama(a.url, a.model, prompt, a.temp, a.num_ctx, a.num_predict)
                open(path, "w").write(LR.extract_code(r.get("response", "")) + "\n")
        summary[name] = {"check_ok": green, "iterations": it + 1}

    json.dump({"model": a.model, "provider": a.provider, "seconds": round(time.time() - started),
               "tasks": summary}, open(os.path.join(ws, "round.json"), "w"), indent=2)
    print(json.dumps(summary, indent=2))
    if a.score:
        cont = os.path.join(ws, "axon-local")
        os.makedirs(os.path.join(cont, "solutions"), exist_ok=True)
        for f in os.listdir(sols):
            if f.endswith(".axs"):
                shutil.copy(os.path.join(sols, f), os.path.join(cont, "solutions", f))
        hidden = os.path.join(HERE, "results", "round2", "hidden.json")
        out = os.path.join(ws, "scores.json")
        subprocess.run([sys.executable, "harness.py", "score", ws, hidden, out], cwd=HERE,
                       check=True, env=dict(os.environ, BENCH_TASKS="tasks2"))
        print("scores written to", out)


if __name__ == "__main__":
    main()