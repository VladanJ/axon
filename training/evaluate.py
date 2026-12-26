#!/usr/bin/env python3
"""The same tasks for the same model in Axon, Python or Rust.

  evaluate.py generate BASE tasks.jsonl OUT.jsonl --lang axon|python|rust [--adapter DIR] [--guide AXON_FOR_LLMS.md] [--batch 16]    (GPU)
  evaluate.py score tasks.jsonl OUT.jsonl... [--jobs N]     (Linux; Rust needs rustc)

A task counts as solved if the first answer (no sampling, no second try) compiles and passes every test.
"""
import argparse, collections, concurrent.futures as cf, json, os, re, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def rust_type(t):
    if isinstance(t, str): return {"Int": "i64", "Float": "f64", "Bool": "bool", "Str": "String"}[t]
    if t[0] == "L": return f"Vec<{rust_type(t[1])}>"
    if t[0] == "O": return f"Option<{rust_type(t[1])}>"
    return "(" + ", ".join(map(rust_type, t[1:])) + ")"


def rust_value(v, t):
    if t == "Str": return json.dumps(v, ensure_ascii=False).replace("\\b", "\\u{8}").replace("\\f", "\\u{c}") + ".to_string()"
    if t == "Float": return repr(float(v))
    if t == "Bool": return str(v).lower()
    if t == "Int": return str(v)
    if t[0] == "L": return "vec![" + ", ".join(rust_value(x, t[1]) for x in v) + "]"
    if t[0] == "O": return "None" if v is None else f"Some({rust_value(v, t[1])})"
    return "(" + ", ".join(rust_value(x, u) for x, u in zip(v, t[1:])) + ")"


def head(task, lang):
    args = re.findall(r"(\w+): ", task["head"].split("(", 1)[1].rsplit(") ->", 1)[0])
    if lang == "axon": return task["head"]
    if lang == "python": return f"def {task['py_name']}({', '.join(task['args'])}):"
    return f"pub fn {task['name']}({', '.join(f'{a}: {rust_type(t)}' for a, t in zip(args, task['params']))}) -> {rust_type(task['ret'])}"


def prompt(task, lang, guide):
    import make_data as M
    text = M.ASK.format(text=M.clean(task["text"]) if lang != "python" else task["text"], head=head(task, lang)).replace("in Axon", "in " + lang.title(), 1)
    return f"Axon is a programming language. This is its complete guide:\n\n{guide}\n\n---\n\n{text}\n\nAnswer with one code block that contains the whole program." if guide else text


def generate(a):
    os.environ["USE_HUB_KERNELS"] = "0"
    import torch, time
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.cuda.set_per_process_memory_fraction(0.9)
    tok = AutoTokenizer.from_pretrained(a.base, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, attn_implementation="sdpa").to("cuda").eval()
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter).merge_and_unload()
    guide = open(a.guide, encoding="utf-8").read() if a.guide else ""
    tasks = [json.loads(l) for l in open(a.tasks, encoding="utf-8")][:a.limit or None]
    ask = {t["id"]: tok.apply_chat_template([{"role": "user", "content": prompt(t, a.lang, guide)}], tokenize=False, add_generation_prompt=True) for t in tasks}
    tasks.sort(key=lambda t: len(ask[t["id"]])); t0 = time.time()
    shared, start = None, 0
    if guide:  # every prompt starts with the same long guide: read it once, and give each batch a copy of what the model remembers of it
        import copy
        from transformers import DynamicCache
        texts = list(ask.values()); cut = len(os.path.commonprefix(texts)); cut = texts[0].rfind("\n\n---\n\n", 0, cut)
        head = tok(texts[0][:cut], return_tensors="pt", add_special_tokens=False).input_ids.to("cuda"); start = head.shape[1]
        with torch.inference_mode(): shared = model(head, past_key_values=DynamicCache(), use_cache=True, logits_to_keep=1).past_key_values
    with open(a.out[0], "w", encoding="utf-8") as f, torch.inference_mode():
        for i in range(0, len(tasks), a.batch):
            some = tasks[i:i + a.batch]
            x = tok([ask[t["id"]][cut:] if guide else ask[t["id"]] for t in some], return_tensors="pt", padding=True, pad_to_multiple_of=32, add_special_tokens=False).to("cuda")
            more = {}
            if guide:
                x = {"input_ids": torch.cat([head.expand(len(some), -1), x.input_ids], 1), "attention_mask": torch.cat([torch.ones(len(some), start, dtype=torch.long, device="cuda"), x.attention_mask], 1)}
                more["past_key_values"] = copy.deepcopy(shared); more["past_key_values"].batch_repeat_interleave(len(some))
            y = model.generate(**x, **more, max_new_tokens=a.new, do_sample=False, temperature=None, top_p=None, top_k=None, repetition_penalty=1.0, pad_token_id=tok.pad_token_id)
            for t, z in zip(some, y): f.write(json.dumps({"id": t["id"], "lang": a.lang, "answer": tok.decode(z[x["input_ids"].shape[1]:], skip_special_tokens=True)}, ensure_ascii=False) + "\n")
            f.flush(); print(f"{i + len(some)}/{len(tasks)} {time.time() - t0:.0f} s", flush=True)


def code(answer):
    m = re.search(r"```[\w]*\n(.*?)(?:\n```|\Z)", answer, re.S)
    return (m[1] if m else answer).strip() + "\n"


def confined(cmd, d, seconds):
    """Code that a model wrote: no network, no more than 2 GB, an empty folder, a time limit."""
    import resource
    def limit(): resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30)); resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 20, 1 << 20)); resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
    try: p = subprocess.run(["unshare", "-rn", *cmd], cwd=d, capture_output=True, text=True, timeout=seconds + 5, preexec_fn=limit, env={"PATH": "/usr/bin:/bin"})
    except subprocess.TimeoutExpired: return False, "timeout"
    return p.returncode == 0, p.stderr[-300:]


SAME = '''
def same(a, b):
    if isinstance(a, bool) != isinstance(b, bool): return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)): return abs(a - b) <= 1e-6 * max(1, abs(a), abs(b))
    if isinstance(a, (list, tuple)): return isinstance(b, (list, tuple)) and len(a) == len(b) and all(map(same, a, b))
    return type(a) is type(b) and a == b
'''
RUST_SAME = '''
trait Same { fn same(&self, o: &Self) -> bool; }
impl Same for i64 { fn same(&self, o: &Self) -> bool { self == o } }
impl Same for bool { fn same(&self, o: &Self) -> bool { self == o } }
impl Same for String { fn same(&self, o: &Self) -> bool { self == o } }
impl Same for f64 { fn same(&self, o: &Self) -> bool { (self - o).abs() <= 1e-6 * 1f64.max(self.abs()).max(o.abs()) } }
impl<T: Same> Same for Vec<T> { fn same(&self, o: &Self) -> bool { self.len() == o.len() && self.iter().zip(o).all(|(a, b)| a.same(b)) } }
impl<T: Same> Same for Option<T> { fn same(&self, o: &Self) -> bool { match (self, o) { (Some(a), Some(b)) => a.same(b), (None, None) => true, _ => false } } }
impl<A: Same, B: Same> Same for (A, B) { fn same(&self, o: &Self) -> bool { self.0.same(&o.0) && self.1.same(&o.1) } }
impl<A: Same, B: Same, C: Same> Same for (A, B, C) { fn same(&self, o: &Self) -> bool { self.0.same(&o.0) && self.1.same(&o.1) && self.2.same(&o.2) } }
impl<A: Same, B: Same, C: Same, D: Same> Same for (A, B, C, D) { fn same(&self, o: &Self) -> bool { self.0.same(&o.0) && self.1.same(&o.1) && self.2.same(&o.2) && self.3.same(&o.3) } }
impl<A: Same, B: Same, C: Same, D: Same, E: Same> Same for (A, B, C, D, E) { fn same(&self, o: &Self) -> bool { self.0.same(&o.0) && self.1.same(&o.1) && self.2.same(&o.2) && self.3.same(&o.3) && self.4.same(&o.4) } }
impl<A: Same, B: Same, C: Same, D: Same, E: Same, F: Same> Same for (A, B, C, D, E, F) { fn same(&self, o: &Self) -> bool { self.0.same(&o.0) && self.1.same(&o.1) && self.2.same(&o.2) && self.3.same(&o.3) && self.4.same(&o.4) && self.5.same(&o.5) } }
'''


def judge(job):
    t, r = job; c, lang = code(r["answer"]), r["lang"]
    if lang == "axon":
        import py2axon as X
        X.same.__globals__["TOLERANCE"] = 1e-6
        try: errors, ok, _ = X.run_axon(c, t["name"], t["tests"], [X_type(p) for p in t["params"]], seconds=20)
        except Exception as e: return r["id"], False, "scoring: " + type(e).__name__  # noqa: BLE001 — a failure, shown in the summary
        return r["id"], not errors and ok == len(t["tests"]), errors[0]["code"] if errors else "" if ok == len(t["tests"]) else "wrong result"
    with tempfile.TemporaryDirectory(prefix="eval-") as d:
        if lang == "python":
            open(os.path.join(d, "a.py"), "w").write(c + SAME + f"\nT = {t['tests']!r}\nassert all(same({t['py_name']}(*a), w) for a, w in T)\n")
            ok, err = confined([sys.executable, "-I", "a.py"], d, 20); return r["id"], ok, "" if ok else "wrong result" if "AssertionError" in err else "error"
        main = "".join(f"    assert!({t['name']}({', '.join(rust_value(v, p) for v, p in zip(a, t['params']))}).same(&{rust_value(w, t['ret'])}));\n" for a, w in t["tests"])
        c = re.sub(r"(?s)(#\[cfg\(test\)\].*|fn main\(\).*)\Z", "", c)
        open(os.path.join(d, "a.rs"), "w").write("#![allow(warnings)]\n" + c + RUST_SAME + "fn main() {\n" + main + "}\n")
        p = subprocess.run(["rustc", "--edition", "2021", "-o", "a", "a.rs"], cwd=d, capture_output=True, text=True, timeout=120)
        if p.returncode: return r["id"], False, "does not compile"
        ok, err = confined(["./a"], d, 20); return r["id"], ok, "" if ok else "wrong result"


def X_type(p): return tuple(X_type(x) if isinstance(x, list) else x for x in p) if isinstance(p, list) else p


def score(a):
    tasks = {}
    for l in open(a.tasks, encoding="utf-8"): t = json.loads(l); t["params"], t["ret"] = [X_type(p) for p in t["params"]], X_type(t["ret"]); tasks[t["id"]] = t
    for path in a.out:
        rows = [json.loads(l) for l in open(path, encoding="utf-8")]
        with cf.ProcessPoolExecutor(a.jobs) as ex: res = list(ex.map(judge, [(tasks[r["id"]], r) for r in rows], chunksize=4))
        json.dump({i: [ok, why] for i, ok, why in res}, open(path + ".score", "w"))
        part = lambda p: (sum(ok for i, ok, _ in res if i.startswith(p)), sum(i.startswith(p) for i, _, _ in res))
        n = part(""); why = collections.Counter(w for _, ok, w in res if not ok)
        print(f"{os.path.basename(path):28} {rows[0]['lang']:7} solved {n[0]}/{n[1]} = {n[0] / n[1]:.1%}   HumanEval {'%d/%d' % part('HumanEval')}  MBPP {'%d/%d' % part('MBPP')}   {dict(why.most_common(8))}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    g, s = sub.add_parser("generate"), sub.add_parser("score")
    g.add_argument("base"); g.add_argument("tasks"); g.add_argument("out", nargs=1); g.add_argument("--lang", default="axon"); g.add_argument("--adapter"); g.add_argument("--guide")
    g.add_argument("--batch", type=int, default=16); g.add_argument("--new", type=int, default=700); g.add_argument("--limit", type=int, default=0)
    s.add_argument("tasks"); s.add_argument("out", nargs="+"); s.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args(); (generate if a.cmd == "generate" else score)(a)
