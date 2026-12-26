#!/usr/bin/env python3
"""Explicit unknowns (v0.94): what is not known is said, and never turns into a claim.

- a hole `??` checks, names the type it needs and what is in scope, stops the program with E_HOLE, and
  makes `test`/`verify` INCOMPLETE; nothing that reaches one is ever proved or compiled;
- `assume "..."` changes no hash and no behaviour and is listed in every report;
- a loop without a measure is reported, never proved, and cannot hang `test`;
- `let mut` and `_ =>` mean exactly what their Axon spelling means (same hash), with a warning.

usage: python3 tools/check_unknowns.py      exit 0 iff everything holds
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import axon as A  # noqa: E402
import axon_smt  # noqa: E402

BAD, N = [], [0]
SHAPE = "type Shape = Circle(r: Int) | Square(s: Int) | Dot\n"
SPIN = """fn spin(n: Int) -> Int
requires n > 0 && n < 9
ensures %s
{ var go = true
  while go { go = true }
  n }
"""


def expect(what, cond, got=None):
    N[0] += 1
    if not cond: BAD.append({"case": what, "got": str(got)[:600]})


def load(src, surface=True):
    m = A.load(src, surface); ck = A.Checker(m); ck.check()
    A.CURRENT["mod"] = m
    return m, ck


def hashes(src, surface=True):
    m, _ = load(src, surface)
    h = A.Hasher(m)
    return {n: h.h(n) for n in m.fns}


def fails(what, src, code, text, surface=True):
    try: _, ck = load(src, surface); d = ck.errors[0] if ck.errors else {}
    except A.AxError as e: d = e.d
    expect(what, d.get("code") == code and text in d.get("message", "") + str(d.get("fix")), d)


def holes(src, surface=True):
    _, ck = load(src, surface)
    return [(w["expected"], w["in_scope"]) for w in ck.warnings if w["code"] == "W_HOLE"], ck


def unit():
    # the type a hole needs, from every kind of context
    for what, src, want in [
            ("return value", "fn f(x: Int) -> Str { ?? }", ["Str"]),
            ("stated type", "fn f(x: Int) -> Int { let y = ?? : List<Int>\n y.len() }", ["(List Int)"]),
            ("first operand", "fn f(x: Float) -> Float { ?? * x }", ["Float"]),
            ("second operand", "fn f(x: Int) -> Bool { x < ?? }", ["Int"]),
            ("equality", "fn f(x: Str) -> Bool { ?? == x }", ["Str"]),
            ("condition", "fn f(x: Int) -> Int { if ?? { 1 } else { x } }", ["Bool"]),
            ("branch", "fn f(x: Int) -> Int { let y = if x > 0 { ?? } else { 2 }\n y }", ["Int"]),
            ("branch beside a fail", 'fn f(x: Int) -> Int effects fail { if x > 0 { ?? } else { fail("no") } }', ["Int"]),
            ("argument", "fn g(s: Str) -> Int { s.len() }\nfn f(x: Int) -> Int { g(??) }", ["Str"]),
            ("list element", "fn f(x: Int) -> List<Int> { [x, ??] }", ["Int"]),
            ("later use fixes a let", "fn f(x: Int) -> Int { let y = ??\n x + y }", ["Int"]),
            ("generic argument", "fn g<T>(a: T, b: T) -> T { a }\nfn f(x: Int) -> Int { g(a: x, b: ??) }", ["?"]),
            ("two holes", "fn f(x: Int) -> Int { ?? + ?? }", ["Int", "Int"]),
            ("contract", "fn f(x: Int) -> Int\nensures ??\n{ x }", ["Bool"]),
            ("undetermined", "fn f(x: Int) -> Int { let y = ??\n x }", ["?"]),
            ("test", "fn f(x: Int) -> Int { x }\ntest t: f(??) == 1", ["Int"])]:
        got, ck = holes(src)
        expect(f"hole: {what}", not ck.errors and [t for t, _ in got] == want, (got, ck.errors))
    got, ck = holes("fn f(n: Int) -> Int { var a = 0\n for i in 0..n { if i > 2 { a = a + ?? } }\n a }")
    expect("a hole duplicated by the translation is reported once, without generated names",
           len(got) == 1 and got[0][0] == "Int" and sorted(got[0][1]) == ["a: Int", "i: Int", "n: Int"], got)
    got, ck = holes("(fn f (params (x Int)) (returns Int) (body (+ x (??))))", surface=False)
    expect("core hole", [t for t, _ in got] == ["Int"], got)
    fails("a hole used at two types", "fn f(x: Int) -> Int { let y = ??\n if y == \"a\" { y } else { x } }", "E_TYPE", "conflicting")
    fails("match on an untyped hole", SHAPE + "fn f(x: Int) -> Int { match ?? { Circle(r) => r, Square(s) => s, Dot => 0 } }",
          "E_TYPE", "?? : T")
    m, _ = load("fn f(x: Int) -> Int { x + ?? }")
    try: A.Interp(m).call("f", [4]); expect("running a hole", False)
    except A.AxError as e:
        expect("running a hole", e.d["code"] == "E_HOLE" and e.d["expected"] == "Int" and e.d["in_scope"] == {"x": "4"}, e.d)

    # assumptions
    plain = "fn f(x: Int) -> Int\nrequires x > 0\n{ x }"
    said = 'assume "a"\nfn f(x: Int) -> Int\nrequires x > 0\nassume "b"\n{ assume "c"\n x }'
    expect("assume changes no hash", hashes(plain) == hashes(said))
    expect("assumptions are listed", [a["text"] for a in A.assumptions(load(said)[0])] == ["a", "b", "c"])
    expect("core assumptions", [a["text"] for a in A.assumptions(load(
        '(assume "a") (fn f (params) (returns Int) (assumes "b") (body 1))', False)[0])] == ["a", "b"])
    expect("`assume` is still an ordinary name", not load("fn assume(x: Int) -> Int { x }\ntest t: assume(1) == 1")[1].errors)

    # habits
    expect("`let mut` is `var`", hashes("fn f(n: Int) -> Int { let mut a = n\n a += 1\n a }")
           == hashes("fn f(n: Int) -> Int { var a = n\n a += 1\n a }"))
    _, ck = load("fn f(n: Int) -> Int { let mut a: Int = n\n a += 1\n a }")
    expect("`let mut` warns", [w["code"] for w in ck.warnings] == ["W_RUST_SYNTAX"], ck.warnings)
    expect("a variable named mut", not load("fn f(n: Int) -> Int { let mut = n\n mut }")[1].errors)
    wild = SHAPE + "fn f(s: Shape) -> Int { match s { Circle(r) => r, _ => 0 } }"
    expect("`_` is the exhaustive match", hashes(wild) == hashes(
        SHAPE + "fn f(s: Shape) -> Int { match s { Circle(r) => r, Square(_) => 0, Dot => 0 } }"))
    _, ck = load(wild)
    expect("`_` names what it hides", [(w["code"], w.get("hidden"), w.get("line")) for w in ck.warnings]
           == [("W_WILDCARD", ["Square", "Dot"], 2)], ck.warnings)
    m, ck = load("fn f(o: Option<Int>) -> Int { match o { Some(x) => x, _ => 7 } }")
    expect("`_` on an Option", not ck.errors and A.Interp(m).call("f", [A.NONE()]) == 7, ck.errors)
    fails("`_` that hides nothing", SHAPE + "fn f(s: Shape) -> Int { match s { Circle(r) => r, Square(q) => q, Dot => 0, _ => 1 } }",
          "E_REDUNDANT_CASE", "every constructor")
    fails("`_` alone", SHAPE + "fn f(s: Shape) -> Int { match s { _ => 1 } }", "E_REDUNDANT_CASE", "always matches")
    fails("`_` before another case", SHAPE + "fn f(s: Shape) -> Int { match s { _ => 1, Dot => 2 } }", "E_FORM", "last case")
    for what, src in (("type", "fn f(p: (Int, Str)) -> Int { 1 }"), ("value", "fn f() -> Int { let x = (1, 2)\n 1 }"),
                      ("pattern", "fn f() -> Int { let (a, b) = 1\n 1 }")):
        fails(f"tuple {what}", src, "E_SYNTAX", "declare a record")

    m, _ = load((SPIN % "result > 0") + "test t: spin(1) == 1")
    A.TEST_SECONDS = 0.5
    r = A.run_unit_test(m, *m.tests[0])
    expect("a loop without a measure cannot hang a test", r.get("error", {}).get("code") == "E_TIMEOUT", r)

    # soundness: neither prover entry point may prove past a gap, whatever the contract says
    for what, src in (("unchecked loop, false contract", SPIN % "result == 12345"), ("unchecked loop, true contract", SPIN % "result > 0"),
                      ("hole", "fn f(x: Int) -> Int\nensures result == result\n{ ?? }"),
                      ("hole behind a call", "fn g(x: Int) -> Int { ?? }\nfn f(x: Int) -> Int\nensures 1 == 1\n{ let y = g(x)\n 1 }"),
                      ("hole over a domain", "fn f(x: Int) -> Int\nensures result == x\ndomain x in 0..3\n{ if x < 9 { x } else { ?? } }")):
        m, ck = load(src)
        r = A.prove(m, list(m.fns))
        expect(f"never proved: {what}", not ck.errors and all(f["status"] != "proved" for f in r["functions"]) and not r["ok"], r)
        if axon_smt.z3 is not None:
            for f in m.fns.values():
                if f.ensures and "domain" not in what:
                    st = axon_smt.z3_prove(f, m)[0]
                    expect(f"z3 directly: {what}", st != "proved", st)


def axon(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "axon.py"), *args], capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def cli(d):
    def write(name, text):
        with open(os.path.join(d, name), "w") as fh: fh.write(text)
        return os.path.join(d, name)
    part = write("part.axs", "fn f(x: Int) -> Int\nrequires x > 0 && x < 100\nensures result > x\n{ if x < 50 { x + 1 } else { ?? } }\n"
                 "test low: f(1) == 2\ntest high: f(60) == 61\n")
    rc, j = axon("check", part)
    expect("check accepts a hole", rc == 0 and "1 hole(s)" in j["summary"], j["summary"])
    rc, j = axon("test", part)
    expect("test is INCOMPLETE", rc == 1 and j["summary"].startswith("INCOMPLETE") and "1/2 unit tests" in j["summary"]
           and j["incomplete"][0]["cases"] > 0 and j["incomplete"][0]["reached_hole"] > 0, j)
    for i in (1, 2):
        rc, j = axon("verify", part)
        expect(f"verify stays INCOMPLETE, run {i}", rc == 1 and j["summary"].startswith("INCOMPLETE") and j["changed"], j["summary"])
    wrong = write("wrong.axs", open(part).read().replace("x + 1", "x - 1"))
    rc, j = axon("test", wrong)
    expect("a hole does not mask a counterexample", rc == 1 and j["summary"].startswith("FAIL") and j.get("counterexamples"), j)
    for cmd, *rest in (("rust", os.path.join(d, "out")), ("mutate",)):
        rc, j = axon(cmd, part, *rest)
        expect(f"{cmd} refuses a hole", rc == 1 and j["errors"][0]["code"] == "E_HOLE", j)
    rc, j = axon("evidence", part)
    expect("evidence of a hole", j["functions"][0]["level"] == "unchecked", j)

    write("lib.axs", SHAPE + "pub fn dot() -> Shape { Dot }\npub fn area(s: Shape) -> Int { match s { Circle(r) => r, _ => 0 } }\n"
          'assume "lib"\n')
    use = write("use.axs", "import lib\nfn f(x: Int) -> Int { lib.area(?? : lib.Shape) }\n"
                "fn g(s: lib.Shape) -> Int { match s { lib.Dot => 1, _ => 2 } }\ntest t: g(lib.dot()) == 1\n")
    rc, j = axon("check", use)
    expect("holes, `_` and assumptions across modules", rc == 0 and [w.get("expected") or w.get("hidden") for w in j["warnings"]
           if w["code"] in ("W_HOLE", "W_WILDCARD")] == [["lib.Circle", "lib.Square"], ["lib.Square", "lib.Dot"], "lib.Shape"]
           and j["assumptions"] == [{"text": "lib", "module": "lib"}], j)
    old = write("old.axs", 'fn f(x: Int) -> Int\nassume "a"\n{ x }')
    rc, j = axon("diff", old, write("new.axs", 'fn f(x: Int) -> Int\nassume "b"\n{ x }'))
    expect("diff lists assumptions", j["assumptions"] == {"added": [{"fn": "f", "text": "b"}], "removed": [{"fn": "f", "text": "a"}]}
           and not j.get("functions"), j)


def main():
    with tempfile.TemporaryDirectory() as d: cli(d)
    unit()
    print(json.dumps({"ok": not BAD, "checks": N[0], "failures": BAD, "z3": axon_smt.z3 is not None,
                      "summary": f"FAIL: {', '.join(b['case'] for b in BAD)}" if BAD else
                                 f"OK: {N[0]} checks of holes, assumptions, unchecked loops and accepted habits"},
                     indent=2, ensure_ascii=False))
    return 1 if BAD else 0


if __name__ == "__main__":
    sys.modules.setdefault("axon", A)
    sys.exit(main())
