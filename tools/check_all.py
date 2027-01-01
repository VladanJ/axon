#!/usr/bin/env python3
"""The Axon regression gate (ToDo Task 0, ground rule G3).

Runs every check in one place and summarizes as JSON. Exit code 0 iff everything that should pass
does. Files named `*buggy*` and `prove_soundness.axs` are *expected* to fail `test` (planted bugs /
wrong contracts); anything else failing is a regression.

Steps (full mode):
  1. `test`   every example (normalized JSON; output scanned for E_INTERNAL/Traceback)
  2. `prove`  every example (summary per file)
     `no_internal`: `check`/`render`/`rust` on every example — never E_INTERNAL (G12, R7)
     `no_generated_names`: no `name__N` in `test`/`prove`/`check`/`render` output or generated Rust (P3-7)
     `api_transpile`: `axon_rust.transpile(axon.load(src))` emits every function (R.2 F20)
  3. `hash`   every example
  4. `tools/adversarial.py`  (no violations)
  5. `tools/pyoracle.py`     (0 mismatches); prove_mutants, replay_refutations, prove_fuzz --quick;
     `tools/check_hang.py` (full mode, ToDo R13: a hung solver fails the gate by name)
  6. `tools/difftest.py`     (interpreter vs Rust) on every transpilable example
  7. `cargo test`            on every transpilable crate

usage: python3 tools/check_all.py [--quick] [--difftest-cases N] [--skip-cargo] [--baseline REV] [--json]
                                  [--update-r10] [--r10-only]

ToDo R11: run `--quick` (skips the difftest and cargo steps, ~3 minutes) before every commit, and
the full run (no --quick) before every version tag. The JSON output (and check_all.baseline.json)
records the environment (python/z3/rustc/cargo versions + commit); with `cargo` absent from PATH
the Rust steps are skipped with a message, not a failure.

ToDo R13: every command has a timeout of about 5x its normal duration (AXON_GATE_TIMEOUT_SCALE
multiplies all of them); a command that exceeds it is killed with its process group and fails the
gate as `timeout: <command> did not finish within Ns`. Without z3 the completeness threshold on
prove_complete.axs is skipped (nothing can be proved without the SMT backend).
"""
import argparse, glob, json, os, re, shutil, signal, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

EXPECTED_FAIL = ("buggy", "prove_soundness", "wrong_fails")


def examples():
    # stdlib/main.axs is the P1-3 multi-module example (imports stdlib/{lists,strings,numbers}.axs);
    # modules_types/ holds the R6 imported-type examples (a module graph with two `Circle`s);
    # examples/modules_bad/ is the negative suite (checked by tools/check_modules_bad.py, not here).
    top = sorted(glob.glob("examples/*.ax") + glob.glob("examples/*.axs"))
    sub = sorted(glob.glob("examples/stdlib/*.axs")) + sorted(glob.glob("examples/modules_types/*.axs"))
    return top + sub


def key(p):
    """Report key of an example: its path below examples/ (`stdlib/main.axs` and
    `modules_types/main.axs` must not collide, as their basenames would)."""
    return os.path.relpath(p, "examples")


API_TRANSPILE = r"""
import json, re, sys, tempfile, axon as A, axon_rust as R
missing, n = [], 0
for p in sys.argv[1:]:
    try: mod = A.load(open(p).read(), surface=p.endswith(".axs"))
    except A.AxError: continue
    ck = A.Checker(mod); ck.check()
    if ck.errors: continue
    with tempfile.TemporaryDirectory() as d:
        R.transpile(mod, d); rs = open(d + "/src/lib.rs").read()
    paths = R.rust_paths(mod)  # v0.90: functions keep their written names in Rust
    for f in mod.fns:
        n += 1
        if not re.search(r"\bfn " + re.escape(paths[f].split("::")[-1]) + r"\b", rs): missing.append(p + ":" + f)
print(json.dumps({"ok": not missing, "functions": n, "missing": missing[:10]}))
"""


def transpilable():
    return [p for p in examples() if os.path.basename(p) != "buggy.ax"]


# ffi.ax calls a Rust-only extern (the interpreter cannot run it). toolkit.axs was excluded as
# "hanging"; it completes (3,050 cases, ~2.5 minutes), so it is difftested again since v0.82.
DIFFTEST_EXCLUDE = ("ffi.ax",)


def difftest_list():
    return [p for p in transpilable() if os.path.basename(p) not in DIFFTEST_EXCLUDE]


def is_expected_fail(path):
    b = os.path.basename(path)
    return any(s in b for s in EXPECTED_FAIL)


TIMEOUTS = []  # ToDo R13: every command that exceeded its timeout; each one fails the gate


def step_timeout(cmd, timeout=None):
    """ToDo R13: about 5x the command's normal duration on the reference machine (one `axon.py`
    command takes at most ~2 minutes, a `tools/` script at most ~6), scaled by
    AXON_GATE_TIMEOUT_SCALE (CI on a slow runner may raise it; tools/check_hang.py lowers it)."""
    scale = float(os.environ.get("AXON_GATE_TIMEOUT_SCALE", "1"))
    if timeout is None:
        tool = cmd[1] if len(cmd) > 1 else ""
        timeout = 1800 if tool.startswith("tools/") else 600
    return timeout * scale


CACHE = {}  # --jobs: results of commands that ran ahead of the step that reports them


def cache_key(cmd, cwd, env):
    return tuple(cmd), cwd, (env or os.environ).get("AXON_NO_Z3")


def prefetch(cmds, jobs):
    """--jobs N: run independent commands (cmd, env, timeout) N at a time and keep their results for
    the steps below, which stay sequential and unchanged. N should stay well below the number of
    cores: the prover's time limits are wall-clock."""
    if jobs <= 1: return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(jobs) as pool:
        for (cmd, env, _), res in zip(cmds, pool.map(lambda c: sh(c[0], env=c[1], timeout=c[2]), cmds)):
            CACHE[cache_key(cmd, None, env)] = res


def sh(cmd, cwd=None, timeout=None, env=None):
    if cache_key(cmd, cwd, env) in CACHE: return CACHE[cache_key(cmd, cwd, env)]
    timeout = step_timeout(cmd, timeout)
    # own process group: on a timeout the whole tree dies (a hung solver, cargo under difftest),
    # and nothing keeps the pipes open
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         env=env, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err
    except BaseException as e:  # a timeout, Ctrl-C, or SIGTERM (see main): never orphan the group
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.communicate()
        if not isinstance(e, subprocess.TimeoutExpired):
            raise
        TIMEOUTS.append(f"{' '.join(cmd)}" + (f" (in {cwd})" if cwd else "") + f" did not finish within {timeout:.0f}s")
        return -1, "", f"TIMEOUT after {timeout:.0f}s"


def last_json(stdout):
    lines = stdout.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].lstrip().startswith("{"):
            try:
                return json.loads("\n".join(lines[i:]))
            except json.JSONDecodeError:
                continue
    return None


def run(cmd, cwd=None, timeout=None, env=None):
    rc, out, err = sh(cmd, cwd=cwd, timeout=timeout, env=env)
    return rc, last_json(out) or last_json(err) or {}


def r10_z3_version():
    """The z3 version `prove` runs with ("none: <reason>" when the SMT backend is unavailable)."""
    rc, out, err = sh(["python3", "-c", "import axon_smt as s; print(s.z3.get_version_string() "
                       "if s.z3 is not None else 'none: ' + str(s.Z3_REASON))"])
    return out.strip() or "unknown"


def r10_step(a, report, failures):
    # ToDo R10: the LLM report format is pinned by a committed snapshot of prove_soundness.axs.
    # Solver outcomes legitimately differ between z3 versions, so the snapshot holds one entry per
    # z3 version: it is compared exactly when the running version has one; the report *format*
    # (every refuted result names its obligation and line, every unbounded one its reason) is
    # checked always. `--update-r10` records the running version's entry.
    rc, j = run(["python3", "axon.py", "prove", "examples/prove_soundness.axs"])
    live = {f["fn"]: {"status": f["status"], "obligation": f.get("obligation"),
                      "line": f.get("line"), "hint": f.get("hint"), "reason": f.get("reason")}
            for f in j.get("functions", []) if f.get("status") != "proved"}
    snap_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "r10_snapshot.json")
    with open(snap_path) as fh:
        snap = json.load(fh)
    zver = r10_z3_version()
    fmt_bad = [k for k, v in live.items()
               if (v["status"] == "refuted" and (not v["obligation"] or not isinstance(v["line"], int)))
               or (v["status"] == "unbounded" and not v["reason"])]
    if fmt_bad:
        failures.append(f"r10: results without obligation/line (refuted) or reason (unbounded): {fmt_bad}")
    if a.update_r10:
        snap.setdefault("by_z3", {})[zver] = live
        with open(snap_path, "w") as fh:
            json.dump(snap, fh, indent=1, sort_keys=True)
            fh.write("\n")
    pinned = snap.get("by_z3", {}).get(zver)
    report["steps"]["r10_snapshot"] = {"z3": zver, "pinned_versions": sorted(snap.get("by_z3", {})),
                                       "exact": pinned is not None, "format_failures": fmt_bad}
    if pinned is not None:
        # A result that depends on solver *time* (a timeout, or a counterexample search that ran out
        # of attempts) may flip between unknown and refuted under machine load; it may never flip
        # to "proved" (a proved non-helper fails the hard assertion above), so it is not drift.
        def volatile(v):
            return bool(v) and v.get("status") == "unbounded" and any(
                t in (v.get("reason") or "") for t in ("timeout", "no replayable counterexample"))
        drift = {k: (pinned.get(k), live.get(k)) for k in set(pinned) | set(live)
                 if pinned.get(k) != live.get(k)
                 and not ((volatile(pinned.get(k)) or volatile(live.get(k)))
                          and pinned.get(k) and live.get(k))}
        if drift:
            failures.append(f"r10_snapshot.json[{zver}] drifted from the live prove report: {drift}")
    return zver

def norm(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--difftest-cases", type=int, default=50)
    ap.add_argument("--skip-cargo", action="store_true")
    ap.add_argument("--baseline", metavar="REV")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--update-r10", action="store_true",
                    help="record the prove_soundness report for the running z3 version in tools/r10_snapshot.json")
    ap.add_argument("--r10-only", action="store_true",
                    help="run only the R10 snapshot step (with --update-r10: re-record one z3 version)")
    ap.add_argument("--jobs", type=int, default=1, help="run independent commands N at a time")
    a = ap.parse_args(argv)
    # SIGTERM becomes an exception, so `sh` kills the running command's process group on the way out
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    t0 = time.time()
    report, failures = {"steps": {}}, []
    if a.r10_only:
        r10_step(a, report, failures)
        failures += [f"timeout: {t}" for t in TIMEOUTS]
        report.update(ok=not failures, failures=failures,
                      summary="FAIL: " + "; ".join(failures) if failures else "OK: r10 snapshot step green")
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
        return 1 if failures else 0

    no_z3 = dict(os.environ, AXON_NO_Z3="1")
    ahead = [(["python3", "axon.py", c, p], None, None) for c in ("prove", "test", "check", "render", "hash")
             for p in examples()]
    ahead += [(["python3", "axon.py", "prove", p], no_z3, None) for p in examples()]
    ahead += [(["python3", f"tools/{t}.py"], None, None) for t in (
        "prove_mutants", "adversarial", "pyoracle", "replay_refutations", "check_modules_bad", "check_generic_bad",
        "check_must_not")]
    ahead.append((["python3", "tools/prove_fuzz.py", "--quick", "--seed", "42"], None, 600))
    if not a.quick and shutil.which("cargo"):
        ahead += [(["python3", "tools/difftest.py", p, str(a.difftest_cases)], None, 1500) for p in difftest_list()]
    prefetch(ahead, a.jobs)

    # 1. test
    tests = {}
    internal = []  # G12: E_INTERNAL anywhere (see the no_internal step below)
    generated = []  # ToDo P3-7: a translator-generated `name__N` in user-facing output

    def run_scan(cmd, what):
        rc, out, err = sh(cmd)
        if "E_INTERNAL" in out or "E_INTERNAL" in err or "Traceback" in err:
            internal.append(what)
        if cmd[2] in ("test", "prove", "check", "render"):
            hits = sorted(set(re.findall(r"\w+__\d+\b", out + err)))
            if hits:
                generated.append(f"{what}: {', '.join(hits[:5])}")
        return rc, last_json(out) or last_json(err) or {}
    for p in examples():
        rc, j = run_scan(["python3", "axon.py", "test", p], f"test {key(p)}")
        tests[key(p)] = {"ok": j.get("ok", False), "summary": j.get("summary", "parse error")}
    unexpected = sorted(b for b, t in tests.items() if not t["ok"] and not is_expected_fail(b))
    expected = sorted(b for b, t in tests.items() if not t["ok"] and is_expected_fail(b))
    report["steps"]["test"] = {
        "total": len(tests), "passed": sum(t["ok"] for t in tests.values()),
        "expected_failures": expected, "unexpected_failures": unexpected,
        "per_file": {b: norm(t) for b, t in tests.items()},
    }
    failures += [f"test failed: {b}" for b in unexpected]

    # 2. prove
    prove = {}
    internal_reasons = []  # ToDo R1: any `internal:` reason is a prover bug and fails the gate
    for p in examples():
        rc, j = run_scan(["python3", "axon.py", "prove", p], f"prove {key(p)}")
        prove[key(p)] = j.get("summary", "parse error")
        if isinstance(j, dict):
            for f in j.get("functions", []):
                if isinstance(f.get("reason"), str) and f["reason"].startswith("internal:"):
                    internal_reasons.append(f"{key(p)}:{f['fn']}: {f['reason']}")
    report["steps"]["prove"] = {"per_file": prove, "internal_reasons": internal_reasons}
    failures += [f"prove internal: {r}" for r in internal_reasons]
    # ToDo R3: with z3 disabled (or missing), `prove` must not crash and the hand-written provers
    # must not be the reason for "proved" — only the bounded (domain ...) prover may (R4).
    no_z3_internal = []
    for p in examples():
        env = dict(os.environ, AXON_NO_Z3="1")
        rc, j = run(["python3", "axon.py", "prove", p], env=env)
        if isinstance(j, dict):
            for f in j.get("functions", []):
                if isinstance(f.get("reason"), str) and f["reason"].startswith("internal:"):
                    no_z3_internal.append(f"{key(p)}:{f['fn']}: {f['reason']}")
                if f.get("status") == "proved" and any(f.get(k) for k in ("smt", "symbolic", "inductive", "ordered")):
                    how = next(k for k in ("smt", "symbolic", "inductive", "ordered") if f.get(k))
                    no_z3_internal.append(f"{key(p)}:{f['fn']}: proved by '{how}' with z3 disabled "
                                          "(only the bounded (domain ...) prover may prove without z3)")
    report["steps"]["prove_no_z3"] = {"internal": no_z3_internal}
    failures += [f"prove_no_z3: {r}" for r in no_z3_internal]
    # P0-1 hard assertions: the must-not-prove and completeness suites. prove_soundness may declare
    # "proved helpers" (correct callees for the R5 modular-call cases); anything else must not prove.
    if "0 proved" not in prove.get("prove_soundness.axs", ""):
        ps_src = open("examples/prove_soundness.axs").read()
        m = re.search(r"// proved helpers[^:]*: (.*)", ps_src)
        helpers = set(m.group(1).split()) if m else set()
        rc, j = run(["python3", "axon.py", "prove", "examples/prove_soundness.axs"])
        bad = [f["fn"] for f in j.get("functions", []) if f.get("status") == "proved"
               and f["fn"] not in helpers]
        if bad:
            failures.append(f"prove_soundness.axs: proved non-helper {bad}")

    # ToDo R8: the wrong expected code must fail the test with a clear message, never pass
    rc, j = run(["python3", "axon.py", "test", "examples/wrong_fails.axs"])
    bad_t = [t for t in j.get("failed_tests", [])]
    ok_wf = (rc != 0 and len(bad_t) == 1 and bad_t[0].get("expected") == "E_ENSURES"
             and bad_t[0].get("got") == "a value (no error)" and bad_t[0].get("status") == "failed")
    if not ok_wf:
        failures.append(f"wrong_fails.axs: expected a clear wrong-code failure, got {j}")

    zver = r10_step(a, report, failures)
    # G13 / ToDo R1: the construct->case coverage table must exist and every named case must
    # be present in prove_soundness.axs and not proved.
    cov = {"constructs": {}}
    n_before = len(failures)
    try:
        cov = json.load(open("tools/smt_coverage.json"))
        rc, j = run(["python3", "axon.py", "prove", cov["file"]])
        statuses = {f["fn"]: f["status"] for f in j.get("functions", [])} if isinstance(j, dict) else {}
        for construct, case in cov["constructs"].items():
            if case not in statuses:
                failures.append(f"smt_coverage: case '{case}' ({construct}) missing from {cov['file']}")
            elif statuses[case] == "proved":
                failures.append(f"smt_coverage: case '{case}' ({construct}) was proved — the SMT is unsound")
    except (OSError, ValueError, KeyError) as e:
        failures.append(f"smt_coverage: {e}")
    report["steps"]["smt_coverage"] = {"constructs": len(cov["constructs"]),
                                       "failures": failures[n_before:]}
    # The completeness suite needs the SMT backend; without z3 nothing in it can be proved
    # (only the bounded (domain ...) prover may say "proved"), which is the documented fallback.
    m = re.search(r"(\d+) proved", prove.get("prove_complete.axs", ""))
    if zver.startswith("none"):
        report["steps"]["prove_complete"] = {"skipped": zver}
    elif m and int(m.group(1)) < 20:
        failures.append(f"prove_complete.axs: {prove.get('prove_complete.axs')}")

    # P1-3 hard assertion: the modules/imports negative suite must produce its expected errors.
    rc, j = run(["python3", "tools/check_modules_bad.py"])
    report["steps"]["modules_bad"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append("modules_bad: negative module cases did not produce their expected errors")

    # P1-4 part 1 hard assertion: the generic-sum-type must-not suite and the type-rename hash test.
    rc, j = run(["python3", "tools/check_generic_bad.py"])
    report["steps"]["generic_bad"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append("generic_bad: must-not cases or the type-rename hash test failed")
    # benchmark rounds 3-9 (v0.91): the surface parser reports every syntax error in one pass —
    # the feedback loop gets one round trip per iteration, not one per error.
    rc, j = run(["python3", "tools/check_multi_syntax.py"])
    report["steps"]["multi_syntax"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append("multi_syntax: one-pass syntax-error reporting failed")
    # v0.92: behavioural diff (planted edits, no false alarms, recall) and `mutate` on a module with tests
    rc, j = run(["python3", "tools/check_diff.py"] + (["--quick"] if a.quick else []))
    report["steps"]["diff"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"diff: {j.get('summary') if isinstance(j, dict) else j}")
    # v0.93: verify/prove/evidence never claim more than they checked
    rc, j = run(["python3", "tools/check_trust.py"])
    report["steps"]["trust"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"trust: {j.get('summary') if isinstance(j, dict) else j}")
    # v0.94: holes, assumptions, unchecked loops, accepted habits; nothing unknown is ever proved
    rc, j = run(["python3", "tools/check_unknowns.py"])
    report["steps"]["unknowns"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"unknowns: {j.get('summary') if isinstance(j, dict) else j}")
    # v0.95: every effect once and in order: random imperative programs against Python (full gate: also compiled)
    for name, extra in [("effects", [])] + ([] if a.quick else [("effects_rust", ["--rust"])]):
        rc, j = run(["python3", "tools/check_effects.py", *extra], timeout=600)
        report["steps"][name] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
        if not (isinstance(j, dict) and j.get("ok")):
            failures.append(f"{name}: {j.get('summary') if isinstance(j, dict) else j}")
    # v0.96: clock, random, fs, net: declared, simulated in tests, recorded and replayed, never proved
    rc, j = run(["python3", "tools/check_world.py"])
    report["steps"]["world"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"world: {j.get('summary') if isinstance(j, dict) else j}")
    # v0.97: lines and files of diagnostics across modules; the maintenance benchmark (its programs, tests and solutions)
    for name, cmd in [("lines", ["tools/check_lines.py"]),
                      ("gen", ["tools/check_gen.py"]),  # v0.100: random values of recursive types end
                      # v0.101: cutting a program into modules changes nothing
                      ("hash_exact", ["tools/check_hash.py"]),  # v0.103: hashes change exactly when they should
                      ("names", ["tools/check_names.py"] + (["--rounds", "2", "--cargo", "2"] if a.quick else ["--cargo", "12"])),  # v0.104
                      ("split", ["tools/check_split.py"] + (["--rounds", "2", "--cargo", "4", "--random", "20"] if a.quick else ["--rounds", "6", "--cargo", "40", "--random", "60"])),
                      ("programs", ["tools/check_programs.py"] + ([] if a.quick else ["--n", "4000"])),  # v0.105: a program computes what it says
                      ("mistakes", ["tools/check_mistakes.py"] + ([] if a.quick else ["--n", "60"])),  # v0.106: a mistake gets one answer that helps
                      ("calls", ["tools/check_calls.py"]),  # v0.117: a call reads the same in every message
                      ("programs_rust", ["tools/check_programs.py", "--rust", "--n", "15" if a.quick else "60"]),
                      # v0.108: what the prover says about tuples, records, sum types and Option, against runs on concrete inputs
                      ("measures", ["tools/check_measures.py"]),  # v0.110: the inferred measures of loops
                      ("invariants", ["tools/check_invariants.py"] + ([] if a.quick else ["--cargo"])),  # v0.109: invariants of types
                      ("failures", ["tools/check_failures.py"] + ([] if a.quick else ["--cargo"])),  # v0.111: `try` and `fails if`
                      ("models", ["tools/check_models.py"] + (["--n", "10"] if a.quick else ["--cargo"])),  # v0.112: every state of a model
                      ("docs_blood", ["tools/check_docs_blood.py"]),
                      ("prove_fail_fuzz", ["tools/prove_fail_fuzz.py", "--count", "1500" if a.quick else "10000"]),
                      ("prove_data_fuzz", ["tools/prove_data_fuzz.py", "--count", "3000" if a.quick else "15000"]),
                      # v0.113: a second solver for every proof; without cvc5 it says that it was skipped
                      ("recheck_cvc5", ["tools/recheck_cvc5.py", "--random", "500" if a.quick else "6000"]),
                      # v0.114: a second prover with a translation of its own
                      ("second_prover", ["tools/second_prover.py", "--random", "500" if a.quick else "10000"]),
                      # v0.115: the showcase says nothing that the program does not do any more
                      ("station", ["tools/station_page.py", "--check"]),
                      ("tour", ["tools/tour_page.py", "--check"]),
                      ("maintenance", ["maintenance/bench.py", "selftest"] + (["--tasks", "pay,refund,transfer,net-sales,rename,split"] if a.quick else []))]:
        rc, j = run(["python3", *cmd], timeout=600)
        report["steps"][name] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
        if not (isinstance(j, dict) and j.get("ok")):
            failures.append(f"{name}: {j.get('summary') if isinstance(j, dict) else j}")
    # ToDo P1-4 parts 2-3: function-value and constraint must-not suites (expected code per file)
    rc, j = run(["python3", "tools/check_must_not.py"])
    report["steps"]["must_not"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"must_not: {j.get('summary') if isinstance(j, dict) else j}")

    # R2 (P0): the prover fuzzer — 0 violations (proved + property-test counterexample) at a
    # fixed seed. Its negative control (≥ 4 of the 6 R1 classes on v0.66) is documented in the
    # CHANGELOG; it runs with AXON_ROOT pointed at a v0.66 worktree.
    rc, j = run(["python3", "tools/prove_fuzz.py", "--quick", "--seed", "42"], timeout=600)
    report["steps"]["prove_fuzz"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append("prove_fuzz: " + (j.get("summary") if isinstance(j, dict) else "failed"))

    # G12 / ToDo R7: no command may answer E_INTERNAL on any example. The `test`/`prove` outputs of
    # steps 1-2 were scanned (an E_INTERNAL inside an expected-failure file would otherwise hide);
    # here `check`, `render` and `rust` (transpile only, no cargo — so it runs in --quick too) must
    # succeed or name a documented error code.
    for p in examples():
        for cmd in (["check", p], ["render", p]):
            run_scan(["python3", "axon.py", *cmd], f"{cmd[0]} {key(p)}")
        with tempfile.TemporaryDirectory() as d:
            run_scan(["python3", "axon.py", "rust", p, d], f"rust {key(p)}")
            lib = os.path.join(d, "src", "lib.rs")
            if os.path.exists(lib):  # ToDo P3-7 (v0.90): no translator names in the generated Rust
                code = re.sub(r'"(?:\\.|[^"\\])*"', '""', open(lib).read())  # string literals are data
                hits = sorted(set(re.findall(r"\b[A-Za-z_]\w*?__\d+\b", code)))
                if hits:
                    generated.append(f"rust {key(p)}: {', '.join(hits[:5])}")
    report["steps"]["no_internal"] = {"commands": 5 * len(examples()), "internal": internal}
    failures += [f"E_INTERNAL: {x}" for x in internal]
    report["steps"]["no_generated_names"] = {"commands": 5 * len(examples()), "found": generated}
    failures += [f"generated name in output: {x}" for x in generated]
    # R.2 F20: `axon_rust.transpile` on a module from the Python API (`axon.load`, no module graph,
    # as benchmark/harness.py uses it) must emit every function, not only the tests.
    rc, j = run(["python3", "-c", API_TRANSPILE, *[p for p in transpilable() if "\nimport " not in
                                                   "\n" + open(p).read()]])
    report["steps"]["api_transpile"] = j if isinstance(j, dict) else {"ok": False, "summary": str(j)}
    if not (isinstance(j, dict) and j.get("ok")):
        failures.append(f"api_transpile: {j.get('missing') if isinstance(j, dict) else j}")

    # 3. hash
    hsh = {}
    for p in examples():
        rc, j = run(["python3", "axon.py", "hash", p])
        hsh[key(p)] = j.get("hashes", {})
    report["steps"]["hash"] = {"per_file": hsh}

    # 4. adversarial
    rc, adv = run(["python3", "tools/adversarial.py"])
    report["steps"]["adversarial"] = {"summary": adv.get("summary"), "violations": len(adv.get("violations", []))}
    if not adv.get("ok", False):
        failures.append(f"adversarial: {adv.get('summary')}")

    # 5. pyoracle
    rc, pyo = run(["python3", "tools/pyoracle.py"])
    report["steps"]["pyoracle"] = {"summary": pyo.get("summary"), "ok": pyo.get("ok", False)}
    if not pyo.get("ok", False):
        failures.append(f"pyoracle: {pyo.get('summary')}")

    # 5b. contract-mutation audit (P0-1)
    rc, pm = run(["python3", "tools/prove_mutants.py"])
    report["steps"]["prove_mutants"] = {"summary": pm.get("summary"), "mutants": pm.get("mutants", 0),
                                        "violations": pm.get("violations", 0)}
    if pm.get("violations"):
        failures.append(f"prove_mutants: {pm.get('summary')}")

    # 5c. counterexample replay (P0-1)
    rc, rp = run(["python3", "tools/replay_refutations.py"])
    report["steps"]["replay_refutations"] = {"summary": rp.get("summary"), "ok": rp.get("ok", False)}
    if not rp.get("ok", False):
        failures.append(f"replay_refutations: {rp.get('summary')}")

    # 5d. ToDo R13: a solver that never returns must fail the gate by name, not hang it (full
    # mode only: it waits for one scaled timeout, ~30 s)
    if not a.quick:
        rc, hg = run(["python3", "tools/check_hang.py"])
        report["steps"]["hang_guard"] = {"summary": hg.get("summary"), "ok": hg.get("ok", False)}
        if not hg.get("ok", False):
            failures.append(f"hang_guard: {hg.get('summary')}")

    # 6+7. difftest + cargo test
    report["steps"]["difftest"] = {"per_file": {}, "mismatch_count": 0, "cases": 0}
    report["steps"]["cargo_test"] = {"per_file": {}, "failures": []}
    if not a.quick:
        have_cargo = shutil.which("cargo") is not None  # ToDo R11: both Rust steps need cargo
        report["steps"]["difftest"]["cargo_available"] = have_cargo
        if not have_cargo:
            report["steps"]["difftest"]["skipped"] = "cargo is not in PATH"
        for p in difftest_list():
            b = key(p)
            if not have_cargo:
                report["steps"]["difftest"]["per_file"][b] = {"ok": True, "skipped": "no cargo"}
                continue
            rc, j = run(["python3", "tools/difftest.py", p, str(a.difftest_cases)], timeout=1500)
            mism = len(j.get("mismatches", []))
            report["steps"]["difftest"]["per_file"][b] = {"ok": j.get("ok", False), "cases": j.get("cases", 0), "mismatches": mism, "timeout": rc == -1,
                                                          "slow_functions": j.get("slow_functions", [])}
            report["steps"]["difftest"]["mismatch_count"] += mism
            report["steps"]["difftest"]["cases"] += j.get("cases", 0)
            if rc == -1:
                failures.append(f"difftest: {b} timed out")
            elif not j.get("ok", False):
                failures.append(f"difftest: {b}")
        if not a.skip_cargo:  # nested in `not quick` by design: --quick skips difftest AND cargo
            have_cargo = shutil.which("cargo") is not None
            report["steps"]["cargo_test"]["cargo_available"] = have_cargo
            if not have_cargo:  # ToDo R11: skip only the Rust steps, with a message — never a failure
                report["steps"]["cargo_test"]["skipped"] = "cargo is not in PATH"
            def cargo_test(p):
                if not have_cargo:
                    return {"ok": True, "skipped": "no cargo"}
                with tempfile.TemporaryDirectory() as d:
                    rc, _ = run(["python3", "axon.py", "rust", p, d], timeout=300)
                    if rc == 0:
                        rc2, _ = run(["cargo", "test", "-q"], cwd=d, timeout=300)
                        return {"ok": rc2 == 0}
                return {"ok": False}
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max(1, a.jobs)) as pool:
                results = list(pool.map(cargo_test, transpilable()))
            for p, res in zip(transpilable(), results):
                b, ok = key(p), res["ok"]
                report["steps"]["cargo_test"]["per_file"][b] = res
                if not ok and not is_expected_fail(b):
                    failures.append(f"cargo test: {b}")

    # 8. baseline diff
    if a.baseline:
        base = run_baseline(a.baseline)
        report["baseline"] = a.baseline
        report["baseline_diff"] = diff_summaries(report, base)

    failures += [f"timeout: {t}" for t in TIMEOUTS]  # ToDo R13: a hang names its command
    report["timeouts"] = list(TIMEOUTS)
    report["elapsed_seconds"] = round(time.time() - t0, 1)
    report["ok"] = not failures
    report["failures"] = failures
    report["summary"] = (f"FAIL ({len(failures)}): {'; '.join(failures[:5])}" if failures else
                         f"OK: all steps green in {report['elapsed_seconds']}s")
    # ToDo R11/R3: record the environment the gate ran in (python, z3, cargo, commit). Missing
    # optional tools are recorded as None, not as an exception.
    try:
        sys.path.insert(0, ROOT)
        import axon_smt as _smt
        def which(cmd):
            if shutil.which(cmd) is None:
                return None
            return subprocess.run([cmd, "--version"], capture_output=True, text=True).stdout.strip()
        commit = None
        if shutil.which("git") is not None:
            commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                    text=True).stdout.strip()
        report["environment"] = {
            "python": sys.version.split()[0],
            "z3": getattr(_smt, "Z3_VERSION", None),
            "z3_disabled": getattr(_smt, "Z3_REASON", None),
            "commit": commit,
            "rustc": which("rustc"),
            "cargo": which("cargo"),
        }
    except Exception as e:
        report["environment"] = {"error": str(e)}

    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(report["summary"])
        s = report["steps"]["test"]
        print(f"  test:        {s['passed']}/{s['total']} passed"
              + (f", expected fail: {', '.join(s['expected_failures'])}" if s["expected_failures"] else "")
              + (f", UNEXPECTED: {', '.join(s['unexpected_failures'])}" if s["unexpected_failures"] else ""))
        print(f"  adversarial: {report['steps']['adversarial']['summary']}")
        print(f"  pyoracle:    {report['steps']['pyoracle']['summary']}")
        print(f"  prove_mutants: {report['steps']['prove_mutants']['summary']}")
        print(f"  replay:      {report['steps']['replay_refutations']['summary']}")
        d = report["steps"]["difftest"]
        if d["per_file"]:
            print(f"  difftest:    {len(d['per_file'])} files, {d['cases']} cases, {d['mismatch_count']} mismatches")
        c = report["steps"]["cargo_test"]
        if c["per_file"]:
            fails = [b for b, v in c["per_file"].items() if not v["ok"]]
            print(f"  cargo test:  {len(c['per_file'])} crates" + (f", FAIL: {', '.join(fails)}" if fails else ", all pass"))
    return 1 if failures else 0


def run_baseline(rev):
    """Run test/prove/hash in a git worktree of `rev`; return {'test','prove','hash'}."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["git", "worktree", "add", "-q", "--detach", d, rev], check=True, capture_output=True)
        tests, prove, hsh = {}, {}, {}
        for p in examples():
            rc, j = run(["python3", "axon.py", "test", p], cwd=d)
            tests[key(p)] = {"ok": j.get("ok", False)}
            rc, j = run(["python3", "axon.py", "prove", p], cwd=d)
            prove[key(p)] = j.get("summary", "parse error")
            rc, j = run(["python3", "axon.py", "hash", p], cwd=d)
            hsh[key(p)] = j.get("hashes", {})
        subprocess.run(["git", "worktree", "remove", "--force", d], capture_output=True)
    return {"test": tests, "prove": prove, "hash": hsh}


def diff_summaries(cur, base):
    out = {"hash_changes": [], "test_changes": [], "prove_changes": []}
    for f in cur["steps"]["hash"]["per_file"]:
        if f in base["hash"] and base["hash"][f] != cur["steps"]["hash"]["per_file"][f]:
            out["hash_changes"].append(f)
    for f in cur["steps"]["test"]["per_file"]:
        cur_ok = json.loads(cur["steps"]["test"]["per_file"][f])["ok"]
        if f in base["test"] and base["test"][f]["ok"] != cur_ok:
            out["test_changes"].append(f)
    for f in cur["steps"]["prove"]["per_file"]:
        if f in base["prove"] and base["prove"][f] != cur["steps"]["prove"]["per_file"][f]:
            out["prove_changes"].append(f)
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
