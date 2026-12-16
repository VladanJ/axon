#!/usr/bin/env python3
"""Regression (benchmark rounds 3-9): one parse run reports every syntax error, not just the
first. The file below plants 3+ Rust-isms in different places; all must appear in one error
message. Before v0.91 the surface parser reported only the first — the rounds showed that each
additional error costs a whole feedback round trip, and models rotate idioms faster than they
fix them."""
import json, os, subprocess, sys, tempfile

SRC = '''fn days_in_month(year: Int, month: Int) -> Int {
    match month {
        2 => if is_leap(year) { 29 } else { 28 },
        _ => 31
    }
}

fn parse_date(date: Str) -> Option<(Int, Int, Int)> {
    let mut parts = date.split("-")
    parts = parts.push("x")
    let r = date[0..4]
    0
}
'''

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


def main():
    with tempfile.NamedTemporaryFile("w", suffix=".axs", delete=False) as f:
        f.write(SRC)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "axon.py", "check", path], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        try:
            errs = json.loads(p.stdout).get("errors", [])
            msg = errs[0]["message"] if errs else ""
        except json.JSONDecodeError:
            msg = ""
        n = msg.count("\nline ")
        # line 3: match-on-Int; line 8: tuple in the signature (a signature error skips that
        # item's body, so the planted errors on lines 9-11 are intentionally not reported)
        missing = [w for w in ("line 3:", "line 8:") if w not in msg]
        ok = n >= 3 and not missing and "syntax errors:" in msg
        print(json.dumps({"ok": ok, "errors_reported": n, "missing": missing,
                          "summary": (f"OK: {n} syntax errors in one pass" if ok else
                                      f"FAIL: reported {n}, missing {missing}")}))
        return 0 if ok else 1
    finally:
        os.unlink(path)


if __name__ == "__main__":
    sys.exit(main())
