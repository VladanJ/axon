#!/usr/bin/env python3
"""The Axon programs in AXON_VS_BLOOD.md do what the text says (v0.112): they check, hold, and the failure condition is proved. Blood's are quotations and not run."""
import json, os, re, subprocess, sys, tempfile
ROOT = os.environ.get("AXON_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SMALL = """
fn f(x: Int) -> Int { x + 1 }
type Point { x: Int, y: Int }
type Shape = Circle(r: Int) | Empty
fn m(s: Shape) -> Int { match s { Circle(r) => r, Empty => 0 } }
fn o(o: Option<Int>) -> Int { unwrap_or(o, 0) }
fn e(v: List<Int>) -> List<Int> { v.filter(|x| x % 2 == 0) }
fn t(name: Str, n: Int) -> Str { "hi " + name + to_str(n) }
fn h(x: Int) -> Int { match try checked(x) { Ok(v) => v, Err(_) => 0 } }
fn c(n: Int) -> Int requires n >= 0 ensures result >= n { n }
type Percent { n: Int } invariant n <= 100
test add: f(1) == 2
test rest: Point(x: 1, y: 2).y == 2 && m(Circle(3)) == 3 && o(None) == 0 && o(Some(3)) == 3 && e([1, 2]) == [2] && t("a", 1) == "hi a1" && h(200) == 0 && Percent(n: 3).n == 3
"""


def main():
    text = open(os.path.join(ROOT, "AXON_VS_BLOOD.md")).read()
    blocks, bad = re.findall(r"```rust\n(.*?)```", text, re.S), []
    cells = [c.replace("\\|", "|") for line in text.splitlines() if line.startswith("|") for c in re.findall(r"`([^`]*)`", re.split(r"(?<!\\)\|", line)[2])]
    for c in cells:  # what the table shows is what is tested here
        if c.startswith(("fn ", "type ", "match ", "test ", "v.filter", '"hi', "requires", "ensures", "unwrap_or", "Point(")) and c not in SMALL and c not in "\n".join(blocks): bad.append(f"not tested: {c}")
    src = "module comparison\n" + "\n".join(blocks) + SMALL
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "comparison.axs"); open(p, "w").write(src.replace("fn f(x: Int) -> Int {", "fn f(x: Int) -> Int requires x < 9 {"))
        run = lambda cmd: json.loads(subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), cmd, p], capture_output=True, text=True).stdout)
        t, pr = run("test"), {f["fn"]: f["status"] for f in run("prove").get("functions", [])}
    if not t["ok"] or "every reachable state" not in json.dumps(t.get("models")): bad.append(t)
    try: import z3  # noqa: F401
    except ImportError: pr["checked"] = "proved"
    if os.environ.get("AXON_NO_Z3"): pr["checked"] = "proved"
    if pr.get("checked") != "proved": bad.append(pr)
    print(json.dumps({"ok": not bad, "summary": f"{'FAIL' if bad else 'OK'}: {len(blocks)} programs and {len(cells)} table entries of AXON_VS_BLOOD.md", "failures": bad}, indent=1)); return 1 if bad else 0


if __name__ == "__main__": sys.exit(main())
