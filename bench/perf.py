#!/usr/bin/env python3
"""ToDo P2-5: performance of the patterns that used to be quadratic or limited, at n and 4n.

Each pattern is a small Axon function of n. The interpreter runs it in-process; compiled Rust runs
it from a release binary built from the transpiled crate. For a linear pattern the time ratio
t(4n) / t(n) should be about 4 (the ToDo asks for <= 5); about 16 means quadratic.

usage: python3 bench/perf.py [--quick] [--json]
"""
import json, os, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.setrecursionlimit(100000)
import axon as A  # noqa: E402
import axon_rust as R  # noqa: E402

SRC = """module perf

// loop append: a string grows by one character per iteration
fn str_append(n: Int) -> Int
requires n >= 0 && n <= 100000000
{
    var s = ""
    var i = 0
    while i < n invariant i >= 0 && i <= n decreases n - i { s = s + "x"; i = i + 1 }
    s.len()
}

// loop push: a list grows by one element per iteration
fn list_push(n: Int) -> Int
requires n >= 0 && n <= 100000000
{
    var xs = [0]
    var i = 0
    while i < n invariant i >= 0 && i <= n decreases n - i { xs = xs.push(i); i = i + 1 }
    xs.len()
}

// list concatenation in a loop: `xs = xs + [i]`
fn list_concat(n: Int) -> Int
requires n >= 0 && n <= 100000000
{
    var xs = [0]
    var i = 0
    while i < n invariant i >= 0 && i <= n decreases n - i { xs = xs + [i]; i = i + 1 }
    xs.len()
}

// a conditional push in a for loop (the update sits under `if` and a `let`)
fn cond_push(n: Int) -> Int
requires n >= 0 && n <= 100000000
{
    var xs: List<Int> = []
    for i in 0..n { if i % 3 != 1 { let v = i * 2; xs.push(v) } }
    xs.len()
}

// set in a loop: overwrite every element of an n-element list
fn set_loop(n: Int) -> Int
requires n >= 1 && n <= 100000000
{
    var xs = [0].map(|x| x)
    var k = 1
    while k < n invariant k >= 1 && k <= n decreases n - k { xs = xs.push(0); k = k + 1 }
    var i = 0
    while i < n invariant i >= 0 && i <= n decreases n - i { xs = xs.set(i, i); i = i + 1 }
    xs[n - 1]
}

// tail recursion of depth n
fn count_down(n: Int, acc: Int) -> Int
requires n >= 0 && acc >= 0 && acc <= 100000000
{ if n == 0 { acc } else { count_down(n - 1, acc + 1) } }

fn tail_rec(n: Int) -> Int
requires n >= 0 && n <= 100000000
{ count_down(n, 0) }

// building a list recursively with cons (not a tail call; each cons copies the list)
fn build(n: Int) -> List<Int>
requires n >= 0
{ if n == 0 { [] } else { cons(n, build(n - 1)) } }

fn build_rec(n: Int) -> Int
requires n >= 0 && n <= 100000
{ build(n).len() }

// building a list recursively by pushing onto the result of the recursive call
fn build_p(n: Int) -> List<Int>
requires n >= 0
{ if n == 0 { [] } else { build_p(n - 1).push(n) } }

fn build_push(n: Int) -> Int
requires n >= 0 && n <= 100000
{ build_p(n).len() }
"""

PATTERNS = [  # (function, n for the interpreter, n for Rust)
    ("str_append", 20000, 200000),
    ("list_push", 20000, 200000),
    ("list_concat", 20000, 200000),
    ("cond_push", 20000, 200000),
    ("set_loop", 20000, 20000),
    ("tail_rec", 100000, 10000000),
    ("build_rec", 2000, 2000),
    ("build_push", 20000, 20000),
]
CAPPED = {"build_rec": 100000, "build_push": 100000}  # non-tail recursion: the interpreter's depth limit

MAIN_RS = """use std::time::Instant;
fn main() {
    // deep non-tail recursion needs more than the main thread's 8 MiB
    std::thread::Builder::new().stack_size(1 << 30).spawn(run).unwrap().join().unwrap();
}

fn run() {
    let args: Vec<String> = std::env::args().collect();
    let n: i64 = args[2].parse().unwrap();
    let t = Instant::now();
    let r = match args[1].as_str() {
%s
        _ => panic!("unknown pattern"),
    };
    println!("{} {}", r, t.elapsed().as_secs_f64());
}
"""


def interp_time(mod, fn, n):
    it = A.Interp(mod)
    t0 = time.perf_counter()
    r = it.call(fn, [n])
    return time.perf_counter() - t0, r


def main(argv):
    quick = "--quick" in argv
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "perf.axs")
        with open(src, "w") as fh:
            fh.write(SRC)
        mod = A.load_file(src)
        ck = A.Checker(mod); ck.check()
        assert not ck.errors, ck.errors
        crate = os.path.join(d, "crate")
        R.transpile(mod, crate)
        os.makedirs(os.path.join(crate, "src", "bin"), exist_ok=True)
        crate_name = next(l.split('"')[1] for l in open(os.path.join(crate, "Cargo.toml")) if l.startswith("name"))
        arms = "\n".join(f'        "{f}" => {crate_name}::{f}(n) as i64,' for f, _, _ in PATTERNS)
        with open(os.path.join(crate, "src", "bin", "perf.rs"), "w") as fh:
            fh.write(MAIN_RS % arms)
        b = subprocess.run(["cargo", "build", "--release", "-q", "--bin", "perf"], cwd=crate,
                           capture_output=True, text=True)
        have_rust = b.returncode == 0
        exe = os.path.join(crate, "target", "release", "perf")
        rows = []
        for fn, ni, nr in PATTERNS:
            if quick:
                ni, nr = max(1, ni // 4), max(1, nr // 4)
            row = {"pattern": fn}
            n4 = min(4 * ni, CAPPED.get(fn, 4 * ni))
            t1, r1 = interp_time(mod, fn, ni)
            t4, r4 = interp_time(mod, fn, n4)
            row["interp"] = {"n": ni, "t_n": round(t1, 4), "n4": n4, "t_4n": round(t4, 4),
                             "ratio": round(t4 / t1, 2) if t1 > 0 else None}
            if have_rust:
                def rust(n):
                    out = subprocess.run([exe, fn, str(n)], capture_output=True, text=True, timeout=600)
                    if out.returncode != 0:
                        return None
                    return float(out.stdout.split()[1])
                rt1, rt4 = rust(nr), rust(min(4 * nr, CAPPED.get(fn, 4 * nr)))
                row["rust"] = {"n": nr, "t_n": rt1, "t_4n": rt4,
                               "ratio": round(rt4 / rt1, 2) if rt1 and rt4 else None}
            rows.append(row)
        # the ToDo's depth: one tail recursion of 10^6 in each backend; non-tail recursion at the
        # interpreter's limit of 10^5 nested calls (99,000 deep)
        t6, _ = interp_time(mod, "tail_rec", 1000000)
        t5, _ = interp_time(mod, "build_push", 99000)
        deep = {"interp_tail_rec_1e6_s": round(t6, 2), "interp_nontail_1e5_s": round(t5, 2)}
        if have_rust:
            out = subprocess.run([exe, "tail_rec", "1000000"], capture_output=True, text=True)
            deep["rust_tail_rec_1e6_s"] = float(out.stdout.split()[1]) if out.returncode == 0 else None
    report = {"patterns": rows, "deep": deep, "rust_built": have_rust}
    if "--json" in argv:
        print(json.dumps(report, indent=2))
    else:
        for r in rows:
            i = r["interp"]
            line = f"{r['pattern']:12} interp n={i['n']:>8} {i['t_n']:>9.4f}s 4n {i['t_4n']:>9.4f}s ratio {i['ratio']}"
            if "rust" in r:
                ru = r["rust"]
                line += f" | rust n={ru['n']:>9} {ru['t_n']}s 4n {ru['t_4n']}s ratio {ru['ratio']}"
            print(line)
        print(deep)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
