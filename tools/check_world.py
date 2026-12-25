#!/usr/bin/env python3
"""The outside world is under control (v0.96).

- the clock, randomness, files and the network need a declared effect, and `run` needs `--allow` for the last two;
- tests never touch the real world, are deterministic, and meet failing reads and writes;
- a recording replays to the same result, and any difference in the calls is E_REPLAY;
- nothing that depends on the outside is ever proved, not even over a domain.

usage: python3 tools/check_world.py      exit 0 iff everything holds
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402
import axon_world as W  # noqa: E402

BAD, N = [], [0]
COUNT = """fn next(path: Str) -> Int effects fs fail {
  let n = match read_file(path) { Some(t) => match parse_int(t) { Some(n) => n, None => fail("not a number") }, None => 0 }
  if write_file(path, show(n + 1)) { n + 1 } else { fail("cannot write") }
}
fn log(path: Str) -> Int effects fs clock random fail {
  let t = now_ms()
  let r = random_int(1, 1000000)
  next(path) * 0 + t + r
}
"""


def expect(what, cond, got=None):
    N[0] += 1
    if not cond: BAD.append({"case": what, "got": str(got)[:700]})


def load(src, surface=True):
    m = A.load(src, surface); ck = A.Checker(m); ck.check()
    return m, ck


def code(src):
    try: return next((e["code"] for e in load(src)[1].errors), None)
    except A.AxError as e: return e.d["code"]


def unit():
    for op, eff in (("now_ms() > 0", "clock"), ("random_int(0, 1) > 0", "random"), ('is_some(read_file("a"))', "fs"),
                    ('write_file("a", "b")', "fs"), ('is_some(http_get("http://x"))', "net")):
        expect(f"undeclared {eff}", code(f"fn f() -> Bool {{ {op} }}") == "E_EFFECT")
        expect(f"declared {eff}", code(f"fn f() -> Bool effects {eff} {{ {op} }}") is None)
        expect(f"{eff} in a contract", code(f"fn f() -> Int\nensures {op}\n{{ 1 }}") == "E_IMPURE_CONTRACT")
        m, ck = load(f"fn f(x: Int) -> Bool\nensures result == result\ndomain x in 0..2\neffects {eff}\n{{ {op} }}")
        r = A.prove(m, ["f"])
        expect(f"{eff} is never proved", not ck.errors and r["functions"][0]["status"] == "skipped", r)
    expect("wrong argument type", code('fn f() -> Int effects random { random_int("a", 2) }') == "E_TYPE")
    m, ck = load("fn read_file(p: Str) -> Int { p.len() }\nfn f() -> Int { read_file(\"abc\") }")
    expect("a function of the module takes precedence", not ck.errors and A.Interp(m).call("f", []) == 3, ck.errors)
    m, ck = load("(fn f (params) (returns Int) (effects random) (body (random_int 2 1)))", False)
    try: A.Interp(m).call("f", []); expect("an empty range", False)
    except A.AxError as e: expect("an empty range", e.d["code"] == "E_REQUIRES", e.d)

    # simulated worlds: the same answers again, and independent kinds of calls
    asks = [("now_ms", []), ("random_int", [0, 9]), ("read_file", ["a"]), ("write_file", ["b", "x"]), ("read_file", ["b"]),
            ("http_get", ["http://x"]), ("random_int", [A.I64_MIN, A.I64_MAX]), ("now_ms", [])]
    tell = lambda w, xs: [A.vshow(w.call(o, a, "")) for o, a in xs]
    for make in (W.Calm, lambda: W.Seeded("s")): expect("a simulated world repeats itself", tell(make(), asks) == tell(make(), asks))
    a, b = tell(W.Seeded("s"), asks), tell(W.Seeded("s"), [("now_ms", []), ("read_file", ["zz"]), *asks])
    expect("one more read does not change the random numbers or other files", a[1:7] == b[3:9], (a, b))
    many = [tell(W.Seeded(i), asks) for i in range(200)]
    expect("reads and writes fail sometimes", {"true", "false"} == {x[3] for x in many} and len({x[2] for x in many}) > 5
           and any(x[2] == "(None)" for x in many))
    expect("the clock does not go back", all(int(x[0]) <= int(x[7]) for x in many))
    expect("random numbers stay in range", all(0 <= int(x[1]) <= 9 and A.I64_MIN <= int(x[6]) <= A.I64_MAX for x in many))
    m, _ = load("fn save(x: Int) -> Int\nensures result == 1\neffects fs\n{ if write_file(\"a\", show(x)) { 1 } else { 0 } }")
    p = A.prop_test(m, m.fns["save"], quiet=True)
    expect("a property test meets a failing write and shows it", p["status"] == "counterexample"
           and "-> false" in p["error"]["world"][0], p)


def axon(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), *args], capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def cli(d):
    at = lambda name: os.path.join(d, name)

    def write(name, text):
        with open(at(name), "w") as fh: fh.write(text)
        return at(name)
    read = lambda name: open(at(name)).read()
    data, q = write("n.txt", "41"), json.dumps(at("n.txt"))
    src = write("c.axs", COUNT)
    rc, j = axon("test", src)
    expect("testing leaves files alone", rc == 0 and read("n.txt") == "41" and sorted(os.listdir(d)) == ["c.axs", "n.txt"], (j, os.listdir(d)))
    rc, j = axon("run", src, "next", q)
    expect("run without the capability", rc == 1 and j["errors"][0]["code"] == "E_CAPABILITY" and read("n.txt") == "41", j)
    rc, j = axon("run", src, "log", q, "--allow", "fs", "--record", at("t.json"))
    expect("record", rc == 0 and read("n.txt") == "42" and len(json.loads(read("t.json"))["calls"]) == 4, j)
    want = j.get("result")
    write("n.txt", "7")
    rc, j = axon("run", src, "log", q, "--replay", at("t.json"))
    expect("replay gives the same result and touches nothing", rc == 0 and j["result"] == want and read("n.txt") == "7", (j, want))
    rc, j = axon("run", src, "next", q, "--replay", at("t.json"))
    expect("replay of another program", rc == 1 and j["errors"][0]["code"] == "E_REPLAY", j)
    rc, j = axon("run", src, "next", q, "--allow", "fs,io")
    expect("unknown capability", rc == 1 and j["errors"][0]["code"] == "E_USAGE", j)
    write("n.txt", "x")
    rc, j = axon("run", src, "next", q, "--allow", "fs", "--record", at("bad.json"))
    expect("a failing run is recorded too", rc == 1 and j["failed"] == '"not a number"' and len(json.loads(read("bad.json"))["calls"]) == 1, j)

    os.mkdir(at("sub"))
    os.rename(at("t.json"), at("sub/t.json")); os.rename(at("bad.json"), at("sub/bad.json"))
    t = write("t.axs", COUNT + f'test same replay "sub/t.json": log({q}) == {want}\ntest bad replay "sub/bad.json" fails fail: next({q})\n')
    rc, j = axon("test", t)
    expect("tests replay recordings, relative to their file", rc == 0 and "2/2 unit tests" in j["summary"], j)
    rc, j = axon("verify", t)
    rc, j = axon("verify", t)
    expect("verify is quiet", j["summary"].startswith("OK: no changes"), j)
    write("sub/t.json", read("sub/t.json").replace('"41"', '"40"'))
    rc, j = axon("verify", t)
    expect("verify notices an edited recording", rc == 1 and j["failed_tests"][0]["error"]["code"] == "E_REPLAY", j)
    write("sub/t.json", read("sub/t.json").replace('"40"', '40'))
    rc, j = axon("test", t)
    expect("a recording with a wrong type", rc == 1 and "does not fit" in j["failed_tests"][0]["error"]["message"], j)
    os.remove(at("sub/t.json"))
    rc, j = axon("test", t)
    expect("a missing recording", rc == 1 and j["failed_tests"][0]["error"]["code"] == "E_REPLAY", j)
    write("lib.axs", COUNT.replace("fn next", "pub fn next") + 'test l replay "sub/bad.json" fails fail: next(' + q + ")\n")
    rc, j = axon("test", write("use.axs", "import lib\nfn f(p: Str) -> Int effects fs fail { lib.next(p) }\n"))
    expect("a recording of an imported module", rc == 0 and "1/1 unit tests" in j["summary"], j)
    new = write("new.axs", COUNT.replace("show(n + 1)", "show(n + 2)"))
    rc, j = axon("diff", src, new)
    f = next(x for x in j["functions"] if x["fn"] == "next")
    expect("diff sees a different file written", f["status"] == "changed" and f["old"]["result"] == f["new"]["result"]
           and f["old"]["wrote"] != f["new"]["wrote"], f)
    rc, j = axon("mutate", t.replace("t.axs", "c.axs"), "next")
    expect("mutate runs", "mutants" in j, j)
    rc, j = axon("rust", write("net.axs", 'fn f() -> Bool effects net { is_some(http_get("http://x")) }'), at("out"))
    expect("no network in Rust", rc == 1 and j["errors"][0]["code"] == "E_RUST_UNSUPPORTED", j)


def main():
    unit()
    with tempfile.TemporaryDirectory() as d: cli(d)
    print(json.dumps({"ok": not BAD, "checks": N[0], "failures": BAD, "summary":
                      f"FAIL: {', '.join(b['case'] for b in BAD)}" if BAD else
                      f"OK: {N[0]} checks of effects, capabilities, simulation, record and replay"}, indent=2, ensure_ascii=False))
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.modules.setdefault("axon", A)
    sys.exit(main())
