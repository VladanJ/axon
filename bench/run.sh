#!/bin/sh
# Benchmark: C vs Rust generated from Axon vs the Axon interpreter.
# usage: bench/run.sh [N] [M]     (insertion-sort N values, then M binary searches)
# Note: the interpreter run dominates the total time (about 8 minutes with the defaults).
set -e
cd "$(dirname "$0")"
N=${1:-5000}; M=${2:-1000000}
OUT=out
rm -rf "$OUT"; mkdir -p "$OUT"

gcc -O2 -o "$OUT/bench_c" bench.c

python3 ../axon.py rust ../examples/binsearch.ax "$OUT/binsearch" > /dev/null
mkdir -p "$OUT/binsearch/src/bin" && cp main.rs "$OUT/binsearch/src/bin/bench.rs"
(cd "$OUT/binsearch" && cargo build -q --release --bin bench \
   && cp target/release/bench ../bench_rust \
   && cargo build -q --release --bin bench --features contracts \
   && cp target/release/bench ../bench_rust_contracts)

"$OUT/bench_c" "$N" "$M"
"$OUT/bench_rust" "$N" "$M"
# With contracts ON, insert's loop invariant (is-sorted acc) is O(N) per iteration, making the
# sort O(N^3), and every bsearch re-checks (is-sorted xs). So the checked runs use a smaller workload.
"$OUT/bench_rust_contracts" $((N / 10)) $((M / 100))
python3 bench_axon.py $((N / 10)) $((M / 100))
