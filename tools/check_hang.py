#!/usr/bin/env python3
"""ToDo R13: the gate must not hang when the solver hangs.

Installs a fake z3 whose `Solver.check`/`Optimize.check` never return (a sitecustomize on
PYTHONPATH, so every `python3` the gate starts gets it), runs the gate's R10 step (one
`axon.py prove`) with timeouts scaled to 5% (600 s -> 30 s), and checks that the gate
  - exits non-zero within 3 minutes, and
  - reports a timeout failure that names the hung command.
Without z3 there is nothing to hang: reported as skipped (exit 0).

usage: python3 tools/check_hang.py
"""
import json, os, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FAKE = '''
import time
try:
    import z3
except ImportError:
    z3 = None
if z3 is not None:
    def _hang(self, *a, **k):
        time.sleep(10 ** 6)
    z3.Solver.check = _hang
    z3.Optimize.check = _hang
'''


def main():
    probe = subprocess.run([sys.executable, "-c", "import axon_smt as s; print(s.z3 is not None)"],
                           cwd=ROOT, capture_output=True, text=True)
    if probe.stdout.strip() != "True":
        print(json.dumps({"ok": True, "summary": "skipped: no usable z3, nothing can hang"}))
        return 0
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "sitecustomize.py"), "w") as fh:
            fh.write(FAKE)
        env = dict(os.environ, AXON_GATE_TIMEOUT_SCALE="0.05",
                   PYTHONPATH=d + os.pathsep + os.environ.get("PYTHONPATH", ""))
        t0 = time.time()
        r = subprocess.run([sys.executable, "tools/check_all.py", "--r10-only"], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=600)
        secs = round(time.time() - t0, 1)
    try:
        rep = json.loads(r.stdout)
    except json.JSONDecodeError:
        rep = {}
    named = [f for f in rep.get("failures", []) if f.startswith("timeout:")
             and "axon.py prove examples/prove_soundness.axs" in f]
    ok = r.returncode != 0 and bool(named) and secs < 180
    print(json.dumps({"ok": ok, "seconds": secs, "gate_exit": r.returncode, "timeout_failures": named,
                      "summary": (f"OK: the hung solver failed the gate in {secs}s, naming the command"
                                  if ok else f"FAIL: gate exit {r.returncode} after {secs}s, "
                                  f"failures {rep.get('failures')}")}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
