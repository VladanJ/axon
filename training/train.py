#!/usr/bin/env python3
"""Fine-tune a small open model (LoRA) on the answers of make_data.py: train.py BASE train.jsonl OUT [--epochs 2] [--lr 2e-4] [--tokens 6000]"""
import argparse, json, math, os, random, time
os.environ["USE_HUB_KERNELS"] = "0"  # otherwise transformers may download code and run it
import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

ap = argparse.ArgumentParser(); ap.add_argument("base"); ap.add_argument("data"); ap.add_argument("out")
ap.add_argument("--epochs", type=float, default=2); ap.add_argument("--lr", type=float, default=2e-4); ap.add_argument("--tokens", type=int, default=6000)
ap.add_argument("--rank", type=int, default=32); ap.add_argument("--limit", type=int, default=0); ap.add_argument("--longest", type=int, default=1400); ap.add_argument("--checkpoint", action="store_true"); ap.add_argument("--fence", default="axon"); ap.add_argument("--minutes", type=float, default=0)
a = ap.parse_args(); random.seed(1); torch.manual_seed(1)
torch.cuda.set_per_process_memory_fraction(0.9)  # an error is better than spilling into the main memory, which can freeze the computer
tok = AutoTokenizer.from_pretrained(a.base)
rows = [json.loads(l) for l in open(a.data, encoding="utf-8")][:a.limit or None]


def encode(r):
    p = tok.apply_chat_template([{"role": "user", "content": r["prompt"]}], tokenize=False, add_generation_prompt=True)
    p, q = tok(p, add_special_tokens=False).input_ids, tok(f"```{a.fence}\n" + r["answer"] + "\n```" + tok.eos_token, add_special_tokens=False).input_ids
    return p, q


data = [x for x in map(encode, rows) if len(x[0]) + len(x[1]) <= a.longest]
print(len(rows), "rows,", len(data), "short enough,", sum(len(p) + len(q) for p, q in data), "tokens,", sum(len(q) for _, q in data), "of answers", flush=True)
model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, attn_implementation="sdpa").to("cuda")
model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"], task_type="CAUSAL_LM"))
for p in model.parameters():
    if p.requires_grad: p.data = p.data.float()
model.print_trainable_parameters()


def batches():
    order = sorted(range(len(data)), key=lambda i: len(data[i][0]) + len(data[i][1]) + random.randint(0, 40)); out, cur, longest = [], [], 0
    for i in order:
        n = -(-(len(data[i][0]) + len(data[i][1])) // 64) * 64
        if cur and max(longest, n) * (len(cur) + 1) > a.tokens: out.append(cur); cur, longest = [], 0
        cur.append(i); longest = max(longest, n)
    out.append(cur); random.shuffle(out); return out


steps = [b for _ in range(math.ceil(a.epochs)) for b in batches()]; steps = steps[:int(len(steps) * a.epochs / math.ceil(a.epochs))]
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0, betas=(0.9, 0.99))
core = model.base_model.model  # the model with its LoRA layers
if a.checkpoint: core.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
model.train(); t0, seen, mean = time.time(), 0, None
for i, b in enumerate(steps):
    part = i / len(steps) if not a.minutes else min(1, max(i / len(steps), (time.time() - t0) / 60 / a.minutes))
    if part >= 1: break
    for g in opt.param_groups: g["lr"] = a.lr * min(1, (i + 1) / 60) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * part)))
    n = -(-max(len(data[j][0]) + len(data[j][1]) for j in b) // 64) * 64  # few shapes: the GPU driver caches per shape
    ids = torch.full((len(b), n), tok.pad_token_id); lab = torch.full((len(b), n), -100); mask = torch.zeros((len(b), n), dtype=torch.long)
    for k, j in enumerate(b):
        p, q = data[j]; ids[k, :len(p) + len(q)] = torch.tensor(p + q); lab[k, len(p):len(p) + len(q)] = torch.tensor(q); mask[k, :len(p) + len(q)] = 1
    with torch.autocast("cuda", dtype=torch.bfloat16):  # the vocabulary is large: score only the positions before a token of the answer
        h = core.model(input_ids=ids.cuda(), attention_mask=mask.cuda(), use_cache=False).last_hidden_state[:, :-1]; want = lab[:, 1:].cuda(); at = want != -100
        loss = torch.nn.functional.cross_entropy(core.lm_head(h[at]).float(), want[at])
    if not torch.isfinite(loss): print("step", i, "loss is not finite: skipped", flush=True); opt.zero_grad(); continue
    loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); opt.zero_grad(set_to_none=True)
    seen += ids.numel(); l = loss.item(); mean = l if mean is None else 0.98 * mean + 0.02 * l
    if i % (5 if i < 20 else 50) == 0 or i == len(steps) - 1:
        s = time.time() - t0; print(f"step {i}/{len(steps)} loss {mean:.3f} {seen / s:.0f} tokens/s {s / 60:.1f} min, {torch.cuda.max_memory_allocated() / 2**30:.1f} GB", flush=True)
    if i and i % 1000 == 0: model.save_pretrained(a.out)
model.save_pretrained(a.out); tok.save_pretrained(a.out); print("saved", a.out, f"{(time.time() - t0) / 60:.1f} min")
