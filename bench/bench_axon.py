#!/usr/bin/env python3
"""Same workload as bench.c / main.rs, run in the Axon interpreter (contracts always on)."""
import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import axon as A

n, m = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (500, 2000)
mod = A.load(open(os.path.join(os.path.dirname(__file__), "..", "examples", "binsearch.ax")).read())
xs = [(i * 7919) % 10007 for i in range(n)]
t0 = time.perf_counter()
s = A.Interp(mod).call("sort", [xs])
t1 = time.perf_counter()
hits = sum(1 for k in range(m) if A.Interp(mod).call("bsearch", [s, (k * 31) % 10007]).ctor == "At")
t2 = time.perf_counter()
print(json.dumps({"impl": "axon interpreter (contracts ON)", "n": n, "m": m,
                  "sort_s": round(t1 - t0, 4), "search_s": round(t2 - t1, 4), "hits": hits}))
