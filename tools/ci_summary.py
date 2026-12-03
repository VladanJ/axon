#!/usr/bin/env python3
"""Render a gate or fuzzer JSON report as Markdown for the GitHub Actions job summary.

usage: python3 tools/ci_summary.py REPORT.json TITLE >> "$GITHUB_STEP_SUMMARY"

Never fails: a missing or unparsable report (the run crashed or timed out) is itself reported.
"""
import json, sys


def main(path, title):
    print(f"### {title}\n")
    try:
        with open(path) as fh:
            d = json.load(fh)
    except Exception as e:
        print(f"**no report** ({type(e).__name__}: {e}) — see the step log\n")
        return
    print(f"**{d.get('summary', '?')}**\n")
    env = d.get("environment")
    if env:
        print("environment: " + ", ".join(f"{k}={v}" for k, v in env.items()) + "\n")
    failures = d.get("failures") or []
    if failures:
        print("failures:\n")
        for f in failures[:50]:
            print(f"- {str(f)[:500]}")
        print()
    viol = d.get("violations") or []
    for v in viol[:10]:
        print(f"- violation: input {v.get('input')} body `{str(v.get('body'))[:300]}`")
    steps = d.get("steps") or {}
    rows = []
    for name, s in sorted(steps.items()):
        if isinstance(s, dict) and "summary" in s:
            rows.append((name, s["summary"]))
    t = steps.get("test")
    if isinstance(t, dict):
        rows.insert(0, ("test", f"{t.get('passed')}/{t.get('total')} passed; expected failures: "
                                f"{', '.join(t.get('expected_failures', [])) or 'none'}"))
    dt = steps.get("difftest")
    if isinstance(dt, dict) and dt.get("per_file"):
        rows.append(("difftest", f"{len(dt['per_file'])} files, {dt.get('cases')} cases, "
                                 f"{dt.get('mismatch_count')} mismatches"))
    if rows:
        print("| step | result |\n|---|---|")
        for name, s in rows:
            print(f"| {name} | {str(s).replace('|', '/')} |")
        print()


if __name__ == "__main__":
    main(sys.argv[1], " ".join(sys.argv[2:]) or sys.argv[1])
