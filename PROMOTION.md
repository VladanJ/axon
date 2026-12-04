# Promotion plan (to get followers and contributors)

## 1. Prepare the repo
- GitHub settings: description, topics (programming-language, llm, formal-verification, smt, rust, ai-agents), social preview image = `assets/logo.svg` exported as PNG.
- 30-second demo at the top of the README: record `bash demo.sh` with asciinema (`asciinema rec demo.cast -c "bash demo.sh"`), convert it to a GIF with `agg demo.cast demo.gif`, and embed the GIF.
- 5–10 issues labelled "good first issue": a missing builtin, editor syntax highlighting, a new example, cheat-sheet gaps.
- CONTRIBUTING.md: run `python3 tools/check_all.py --quick`; every claim needs a command (ToDo ground rules G1–G16); one version = one commit + tag.
- A one-command install (`pip install axon-lang`).

## 2. Launch
1. Show HN: "Show HN: Axon – a programming language designed by an LLM for LLMs, with SMT-proved contracts". Post on a weekday, 8–10 am US Eastern; answer every comment.
2. Reddit, each with its own angle: r/ProgrammingLanguages (design), r/rust (safe Rust + difftest), r/LocalLLaMA and r/MachineLearning (learned from a 2,400-token cheat sheet).
3. Lobste.rs (plt, rust, ai), via an invitation from a member.

## 3. Ongoing
- Blog post: "I let an AI design a programming language for itself. Here is what the benchmark said." The honest result (same correctness as Rust, +9–15% tokens) is the hook.
- X/Twitter, Bluesky, Mastodon (fosstodon, types.pl): short clips of the prover finding a counterexample.
- Discord: Programming Languages, Rust, AI-agent communities (Aider, OpenHands).
- arXiv preprint / workshops (LLM4Code, ML4PL).
- PRs to the awesome lists: awesome-programming-languages, awesome-llm-agents, awesome-formal-verification.

## 4. Contributor magnets
- Open benchmark challenge: run `benchmark/` with other models (including weaker ones) and submit the results.
- The decisive maintenance-at-scale benchmark (BENCHMARK.md), offered as an open research question.
- Reply to issues within a day; merge small PRs generously.
