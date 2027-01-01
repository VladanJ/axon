# Changelog

How Axon evolved, and which experiment motivated each change. Every change after v0.1 came from a concrete failure or friction observed while writing Axon code, not from a feature wish list.

Each entry from v0.3.1 onward corresponds to one git commit, tagged with its version. Earlier versions predate the repository and are included in the initial commit.

## v0.117: calls that mix named and positional arguments are printed correctly

Found and reported by Velibor, who ran Axon v0.91 with five local models and looked into a strange answer. His fix is the one used here.

**The bug.** Named and positional arguments may be mixed in one call, `g(a: 1, true, 2)`. Such calls are computed correctly. But the code that prints a call assumed that its arguments are either all named or all positional. So a test that failed ended in `E_INTERNAL`
(`'bool' object is not subscriptable`) instead of showing the call, or showed a wrong one: `s(a=1, yz=2)` for `s(a: 1, "xyz", 2)`.

The same line was used in more places than the report says:

- A broken `requires` or `ensures` with such a call gave the same error or a wrong text.
- `prove` said "unbounded" where it had found a counterexample; it now says "refuted". We found no case where it wrongly said "proved".
- `render` and `mutate` stopped for the whole file.

`tools/check_calls.py` (new gate step) writes a call of three parameters in all 34 possible ways, for functions and constructors, and checks the text in all of these places. On v0.116 it finds 401 wrong answers for 102 calls.

**Also from his report:**

- `SPEC.md` said that named and positional arguments cannot be mixed. `SURFACE.md` and the code say that they can; `SPEC.md` now says so too.
- `x > 1 => y > 1` and `x > 1 implies y > 1` in a condition got an error without a hint. They now say what to write, like `==>` did: `!a || b`.

Not changed: Axon prints a named argument as `a=1`, so a printed call cannot be pasted back into a program without changing `=` to `:`.

## v0.116: a tour of the language in the browser

[`showcase/tour`](./showcase/tour/README.md) shows eight short programs that look right. The reader guesses, and Axon answers with a proof or with the input that breaks the program. Every program can be edited. The station of v0.115 shows what the tools can do, but hardly any of the language; this page is about the language.

It is the real Axon: the browser loads the same `axon*.py` files, with Python (Pyodide) and z3 as WebAssembly. Nothing in Axon had to change. Python in a browser has no timers, so Axon's own time limits do not work there; the page stops the worker after 30 seconds instead.

`tools/tour_page.py --check` (new gate step) asks Axon about all 18 programs again and fails if an answer is no longer the one on the page. Without z3 it is skipped.

**The random value generator gave up when the clock jumped** (since v0.109). For a type with an invariant it looks for a valid value for at most 0.5 seconds, and it asked the clock on the wall. If the computer slept or the clock was set during these milliseconds, `test` said "found no random value", and the same run said something else the next time. It now counts only the time that it computes.

## v0.115: a railway station as a showcase; a fourth false proof fixed; `prove` reads through small helpers

**The showcase.** [`examples/station.axs`](./examples/station.axs) sets the signals and points of a small station with two single-track lines and two platforms. [`showcase/station/index.html`](./showcase/station/index.html) (one file, open it in a browser) runs that program, compiled to Rust and
WebAssembly, and lets you try to crash trains. What is known about the program:

- `prove`: none of its functions can break a rule of the station, for every station and every argument.
- `model no_crash`: with any number of trains, for any length of time, and orders given and taken back in any order, there are 498 situations. In none are two trains in one place, and points never move under a train.
- `model no_jam`: six trains always get through, whatever a dispatcher does first (3,809 situations).

`tools/station_mistakes.py` plants 170 small mistakes in it, one at a time, and lets trains run into them with all contracts switched off:

| 170 mistakes | Noticed |
|---|---|
| by the 5 ordinary tests, without contracts | 105 |
| by `prove` | 145 |
| by the models | 169 |
| together | 170 |

Of the 65 that pass the ordinary tests, 22 end in a collision or derailment and 36 block the station. At first one mistake was noticed by nobody: the station refused a departure that would have been fine. The fifth test is there because of it, so the number of tests was not chosen before the count.

**What the showcase found in its own program.** The first version ([`first_try.axs`](./showcase/station/first_try.axs)) passed its tests and all its proofs. It freed a platform when the front of a train had passed the signal. Once the model said that a train is long, it found a collision after 12 steps. The rules in the types said nothing
about the length of trains, so the proofs said nothing either.

**A fourth false proof, since v0.70.** A called function promises that its result is an `Int`, and what its `ensures` says. `prove` used that promise also for what is evaluated before the call. After `let x = n + 1`, a call `same(x)` with `ensures result == x` "proved" that `n + 1` fits in an `Int`. The same happened
with a call in `ensures`, with the field of a returned record and in recursions. Now a promise holds only if everything before it went well. All 139 functions of the examples that were proved are still proved.

It was found by reading the code while writing the next item. Neither fuzzer nor the second prover had seen it, because their programs hardly ever put a value near the ends of `Int` into a `let` and then into a call. `prove_data_fuzz` now writes such programs (every fifth one) and notices the old bug, put back on
purpose, in 11 of 1,000 programs.

**`prove` reads through small helpers.** A pure helper without `ensures`, such as `fn other(side: Side) -> Side`, told its callers nothing, so everything that used it was `unbounded`. Now its body is used in place of the call, with its `requires` and everything that can go wrong in it. A call can also be a condition (`requires is_small(n)`).
Recursive and generic helpers are still known only by their contract.

**Limits of the showcase.** The trains in the browser are drawn by JavaScript that follows the rules of the model. Every train stops at red and every sensor works. It shows a way of working, and it is no interlocking for a real railway.

## v0.114: a second prover with a translation of its own; `/` checks its overflow in the interpreter

**What it found.** `-9223372036854775808 / -1` does not fit in an `Int`. The specification asks for `E_OVERFLOW`, and compiled Rust stops there, but the interpreter returned 9223372036854775808, since v0.6. `quot`, `div`, `rem`, `mod` and `%` did check. `prove` asks the
interpreter whether a counterexample is a real one, so it was misled as well: `fn half(a: Int, b: Int) -> Int requires b != 0 { a / b }` was `proved`. Both are fixed.

**The second prover.** `tools/recheck_cvc5.py` cannot see mistakes in the translation from Axon to questions for a solver. `tools/second_prover.py` (new gate step, needs cvc5) does the same job in another way and shares no code with `axon_smt.py`: it runs the function like the
interpreter, with unknown inputs. Every `if` and `match` splits the run, an overflow or a broken contract is the end of a run, called functions are run and not trusted, and values of declared types are taken apart. It was written from the interpreter and the specification. When the two provers
disagree, the interpreter runs the counterexample.

| | Functions | Both say `proved` | `proved`, and no counterexample up to a small size | Both say `refuted` | Contradictions |
|---|---|---|---|---|---|
| 12,800 random programs | 15,390 | 3,512 | 3,091 | 8,099 | 0 |

For the rest, at least one of the two gave no answer, or the first one's counterexample was larger than what the second one looks at.

**Does it notice mistakes?** Each of ten mistakes put into the first prover on purpose is noticed: eight of them within 1,000 random programs, two (a backslash read as an escape, and variables with the same name mixed up) only with the cases in `examples/prove_soundness.axs`. In the real v0.112 it finds
the bug with backslashes. It does not find the other bug fixed in v0.113, because that needs a loop with millions of rounds.

**Limits.** Loops, recursion, lists as inputs and types that contain themselves are followed only up to 3 rounds or elements (fewer if that is too much work), so there it can contradict a proof but not confirm it. It does not understand `U64`, `Float` or functions as values. Both provers use the same parser, the same checker
and the same interpreter, and have the same author.

In about 3 of 100 random functions the second prover finds a counterexample where `prove` answers `unbounded`. `prove` does not use this yet.

## v0.113: two false proofs fixed; a second solver checks every proof

Both false proofs were found by reading the prover before the second solver was connected. Both are in `examples/prove_soundness.axs` now.

**A counterexample that takes long to run was forgotten** (since v0.63). `prove` runs every counterexample of z3 in the interpreter, for at most 2 seconds. One that runs without a failure is left out, and z3 is asked again. A run that was stopped
after 2 seconds was left out as well, and if there was no other counterexample the answer was `proved`: for example for a function with `requires n == 40000000` that counts to `n` and promises `result == 0`. Now an input is only left out if exactly this
input ran to its end, or is not allowed by `requires`. Otherwise the answer is `unbounded`, and the reason names the input. The same holds for a counterexample that could not be run for another reason.

**A backslash in a string.** z3 reads `\u{41}` in a string as the letter `A`. In Axon, `"\\u{41}"` is a string of six characters, but the prover passed it on unchanged, so `"\\u{41}" == "A"` was `proved`. Backslashes are now escaped for z3.

**A second solver.** `tools/recheck_cvc5.py` (new gate step, optional: `pip install cvc5`) takes every question that z3 answered with "no counterexample" and asks cvc5. With 10 seconds for each question, cvc5 confirms 113 of the 119 proofs in the examples
that z3 made; for the other 6, all about the order of strings or hashing, it gave no answer in time. In 8,000 random programs it confirms all 4,205 proofs. It contradicts none. The step ends with a test of itself: z3 is made to hide its counterexamples, and
cvc5 notices.

**What this does not show.** Both solvers get the same questions. If Axon asks the wrong one, both agree: cvc5 would not have found the backslash, nor any false proof that comes from the translation. The fuzzers look for those by running programs. No gate step
had noticed the other mistake, because no test had a counterexample that slow.

No proof of a correct example was lost: the same 139 functions are proved as before. No hash changes.

## v0.112: `model`: every state that can be reached

```rust
model payment {
  init [start()]
  next send
  next arrive
  next confirm
  next lose
  always charged_once
  ends |w| w.paid || w.tries == 3
}
```

Tests, contracts and proofs are about one call. Many mistakes need an order of events: an answer is lost, the customer pays again, and the money is taken twice. `test` now looks at every state that such a model can reach
and shows the shortest way to a mistake. The steps are functions of the program itself, so the model is not a second description that may differ from it, and their contracts and invariants are checked in every state.

Take the line that recognises a repeated request out of `examples/models.axs`, and the contract about it: the random tests of all eight functions pass. The model fails after four steps: send, arrive, send, arrive.

The report says `every reachable state` only if the search came to its end. A search that stops at a `limit` says so, and one that gives up by itself does not pass. SPEC §6.3 has the rules.

**Where it comes from.** From Blood's `pkg/verify`, a library of explicit-state model checking, and from TLA+ and SPIN before it. INFLUENCES.md says what was left out: liveness under fairness, symmetry, and comparing real code with a model.

**How it is checked.** `tools/check_models.py` (new gate step): 360 random transition systems against a search written separately, in the interpreter and 72 of them in compiled Rust, and fixed cases; 506 checks. It notices six sabotages of the search.

`==>` now has a hint (`!a || b`): the author of this version wrote it by habit from Dafny.

**[AXON_VS_BLOOD.md](./AXON_VS_BLOOD.md)** compares both languages, with the same programs in both; its Axon programs are checked in the gate.

**Limits.** A model is a statement about its own small numbers. The interpreter looked at 15,625 small states in one second on the development machine; larger states take longer. No model has been written by a language model in a test yet, so there is no evidence that it helps them.

## v0.111: failures in signatures: when a function fails, and what the caller does about it

```rust
fn withdraw(a: Account, amount: Int) -> Account
  effects fail BankError
  fails if a.frozen || amount > a.balance

match try withdraw(a, 30) { Ok(b) => ..., Err(Insufficient(m)) => ..., Err(Frozen) => ... }
```

Until now a signature said that a function may fail and with which type, but not when, and no Axon program could handle a failure: it went up to `run`. Now

- **`try f(x)`** gives `Ok(v)` or `Err(e)`, an ordinary value of the builtin type `Result<T, E>`. Only failures are caught, never a broken contract;
- **`fails if COND`** is exact: the function fails if a condition holds and only then. `test`, every call, compiled Rust and `prove` check both directions (`E_FAILS`), and callers may rely on it;
- `prove` reads functions that may fail: before, one `fail` in a body made it give up. `diff` says if a new version fails more or less often, with an input;
- a `try` that nothing reads is `W_FAILURE_IGNORED`. The syntax of other languages (`?`, `catch`, `is_ok`, `match f(x) { Ok ...`) gets one error with the Axon form.

SPEC §5.0 has the rules, `examples/failures.axs` a bank account. **Where it comes from:** Blood puts the types of errors into signatures and makes callers write `?` or `catch`. Axon had the types;
the exact condition is Axon's own addition. INFLUENCES.md has more.

**How it is checked.** `tools/check_failures.py` (new gate step): 129 checks, 152 with Rust. `tools/prove_fail_fuzz.py` (new gate step): random functions that fail, call and handle each other; what `prove` calls proved is run on
concrete inputs. No false proof in 28,000 functions, and five sabotages of the prover are noticed. Two of them were not at first: the generator made too few callers that depend on the condition of a callee. `check_programs` has `try` in its random programs.

**An incompatible change: `trim()`** removes tabs and line ends too, as in Rust and Python. It removed only spaces, and SURFACE.md said so. `(str-trim s)` of the core is unchanged.
**The hash of a function that calls `trim()` does not change although its meaning may**: library functions are part of a hash by name only. Check such functions by hand; `diff` between versions of a program cannot see it.

**An old mistake found on the way.** A declared type named like the type parameters of the builtin tuples (`T0`) made a program with tuples fail with `E_FORM`.

**z3 4.9.** Its usual engine runs out of time on simple questions (`n > 5`: can `n + 1` be too large?), and `prove` gave up. It now asks z3's other engine for a second before it gives up, with every version of z3.

No function of the examples or of the benchmark programs has another hash.

**Limits.** A function has one type of failure. `prove` does not read functions that may fail and have a loop or call themselves; those are tested. `fails if` says when, not with which value. In Rust, `try` builds the value it matches on.
No model has used this yet, so there is no evidence that it helps models.

## v0.110: correct loops are no longer refused or stopped by a measure that nobody wrote

```rust
while i < a.len() && j < b.len() {          // merging two sorted lists
    if a[i] <= b[j] { out.push(a[i]); i += 1 } else { out.push(b[j]); j += 1 }
}
```

This loop stopped with `E_DECREASES`: only the first comparison counted, and `i` does not grow in every iteration. The same happened to a breadth-first search, to trial division and to Collatz. Now the distances of all comparisons
are added up, and there is no measure (`W_TERMINATION_UNCHECKED`) where the body shows that a guess cannot work. SPEC §4 has the rule.

**`while y < 3.0` was refused.** So was every loop whose first comparison is about `Float`, `U64` or `Str`, with a type error about a `-` that nobody wrote. The checker, which knows the types, now decides which distances count.

**How it was found.** By translating Python functions, which are known to end, into Axon. Of 1,200 such functions with a `while`, v0.109 stopped 51 with `E_DECREASES` and v0.110 stops 14; loops whose end is not checked went from 114
to 97 functions. The 14 need a `decreases`, or a condition that says more.

**What must not get worse.** An endless loop still has to fail at once. A first draft gave up its guess more easily, and a forgotten `i += 1` then ran for 10 seconds instead of naming the line, while the random tests passed.
`tools/check_measures.py` (new gate step) has 22 loops that end and 9 that do not; v0.109 misjudges 14 of them. The random programs of `check_programs` found two more mistakes in drafts: `i < n && s < t` was refused for two texts, and in `i >= 0 && i < n` the two distances cancelled each other.

No function of the examples or of the benchmark programs has another hash. Programs whose loops had a wrong guess do, because the measure is part of the function.

## v0.109: invariants of types

A rule about data is written once, next to the data, and holds for every value:

```rust
type Cart { items: List<Item>, total: Int }
  invariant total == sum_of(items)
```

Until now such a rule had to be repeated in the contract of every function, or stood in a comment that whoever changes another part of the program may never read. Now

- every constructor call checks it, in the interpreter and in compiled Rust, and a violation is `E_TYPE_INVARIANT` where the value is made;
- random tests and `diff` use valid values only: a field that follows from others is computed, the rest is searched for;
- `prove` may rely on it for parameters, results and list elements, and has to show it for every value a function makes, also without a contract;
- it is part of the type's hash. A function that it calls counts as part of the type, for `impact` and for what `verify` tests again;
- `diff` lists changed invariants, and `--spec-gate` fails if one is removed or replaced.

SPEC §3.2 has the details, `examples/invariants.axs` a cart, a booking and a search tree. No function of the v0.108 examples has another hash.

**Also new in `prove`: calls with named arguments.** `check` recommends them, and `prove` answered "unsupported" to every function that used one.

**How it is checked.** `tools/check_invariants.py` (new gate step): 87 checks, 103 with Rust. `prove_data_fuzz` now puts invariants on the types of every second program, and notices if the prover does not show them
or takes a stronger rule for granted. `check_hash` found a mistake in a draft: after a change to a function that an invariant calls, the types kept their old hashes within one process.

**The benchmark for it.** `maintenance/rules.py` turns both benchmark programs into versions that store what they used to compute (free units per product, the sum of an order, current prices in drafts), so eight of the old
requests can now break a rule that they do not mention. The rules stand as comments, as invariants (Axon) or as a check after every command (Rust): that separates the feature from the language.
**No model has run it yet**, so there is no evidence that invariants help models.

**Limits.** An invariant is about one value; a step that changes two stored facts has to make them in one constructor call. Checking costs time: in the benchmark program all rules run on every command, and `test` takes about
four times as long, mostly to find valid random states. Rust code that builds an enum variant directly, and values from `extern rust`, are not checked. An invariant over a recursive type is checked again at every level.
`prove` does not read trees, so for the search tree above it proves nothing.

## v0.108: `prove` reads tuples, records, sum types and Option

`prove` stopped at every function that takes or returns one of these ("unsupported return type"), so v0.107 made a kind of function popular that could not be proved. Now

```rust
fn div_rem(a: Int, b: Int) -> (Int, Int)
requires b > 0 && a >= 0
ensures result.0 * b + result.1 == a && result.1 >= 0 && result.1 < b
{ (a / b, a % b) }
```

is proved, and so is a caller that relies on it. `match`, fields, constructors, `None` before a loop and values that nothing reads work in bodies and in contracts; a recursion may return any of these types, or
a list. A counterexample reads like the value: `s = (Rect 1 -1)`. Not covered: a type with a `Float` inside, types that contain themselves (trees), function values.

**A false proof, fixed.** `prove` said that `[[0.0]] == [[-0.0]]` is false; it is true. Lists of Float were left out of the prover for this reason, lists of lists of them were not. v0.67 has the bug too.

**A false refutation, fixed.** `xs[0] <= 9223372036854775807` was refuted with a list that holds 9223372036854775808, which is no Int.

**How the prover is checked.** `tools/prove_data_fuzz.py` (new gate step, 15,000 programs in the full gate) makes random functions over these types, asks the prover, and runs what it calls proved on 400 inputs.
It can also break the prover on purpose: it notices all seven ways (`--sabotage`). It found 20 false proofs in a draft of this version: with reused names, a variable `v` in the body was taken for the `v` of
`match ... { Some(v) => ... }` in the contract. After the fix it found none in more than 90,000 functions, of which more than 20,000 were proved, with z3 4.9.0, 4.13.4 and 5.4.1. That is evidence, not a proof of the prover.

| | v0.107 | v0.108 |
|---|---|---|
| proved in the completeness suite | 39 of 47 | 47 of 47 |
| "proved" in the suite of false claims | 1 | 0 |
| contracts in the older examples: proved | 116 | 122 |
| the same: refuted, all with a confirmed input | 58 | 60 |

One of the new refutations is a mistake in an example: `norm1` in `examples/surface_more.axs` overflowed for its smallest allowed point. Its `requires` is fixed, so its hash changes.

Also: `mutate` says "NOTHING TESTED" instead of a score of 1.0 when there was nothing to change; `prove` gives its advice about `domain` in the notation of the program; `prove_mutants.py` runs files in parallel
(100 s instead of 320 s) and looks for another counterexample when the first only hits the recursion limit.

Hashes: only `norm1` changes. Checker, interpreter and Rust output are untouched.

## v0.107: tuples, and large functions load in seconds

Tuples were the most frequent reason why a program that a model wrote was refused, and deeply nested code could take minutes to load.

**Tuples.** `(Int, Str)` is a type and `(1, "a")` a value: `let (q, r) = div_rem(17, 5)`, `p.0`, `(a, b) = (b, a)`, `for (a, b) in ps`, `for (i, x) in xs.enumerate()`, `|(a, b)| a + b`, and
patterns such as `(Some(x), 0)` in `match`, `if let` and `let ... else`. A tuple is a generic record that the program gets when it uses one, so the checker, hashes, contracts, `test` and Rust output
treat it like any record. It has 2 to 12 values. Refused with a fix: patterns as parameters of functions, `p.0 = 1`, the wrong number of names, a name for a tuple type. `examples/tuples.axs`.

**A wrong result, fixed.** In v0.106, `let P(a, Some(b)) = p else { return 0 }` gave `a` the value 0: a field next to a nested pattern was lost, with no error.

**Large functions.** Several translations of the surface doubled the code with every repetition of a statement. The translator now counts its steps, and a function that takes more than 5,000 (the
largest in the repository takes 1,376) is translated in a second form, in which each branch and loop appears once.

| | v0.106 | v0.107 |
|---|---|---|
| random program 40153: size after translation | 1,382,966 nodes | 11,048 nodes |
| the same: time to load | over a minute | 1.2 s |
| loops with a `return`, one after another | 12 in 14.5 s, doubling with each | 100 in 0.4 s |

Fixed on the way:

- **Complete cases that were refused**: overlapping ranges next to a guard, as in `match n { 0..5 => a, 3.. if g => b, 5.. => c, ..0 => d }`.
- **Rust output that did not compile**: a call of a generic function whose result type is only known through its arguments.

Checked: the random programs now use tuples, and every fifth is translated in the second form (3,600 programs with 143,989 tests, 119 others compiled to Rust; 65 fixed cases, of which the four new ones that
need no tuple fail in v0.106). `check_mistakes.py` has 119 habits, and 97.5% of its mistakes give exactly one error.

What it brought: 64 instead of 61 of the 102 programs that models wrote pass `check`. None of the three new ones passes all hidden tests of its task (112 of 143, 33 of 153, 86 of 149). Whether models solve
more tasks with tuples was not measured.

Limits: `prove` cannot reason about functions that return a tuple, as with every record; a small `domain` still proves them by trying every case. A program over the 5,000 steps gets a new hash; there is none in
the repository.

Hashes: none of the programs in the repository that were accepted before changes. The Rust output of all examples is unchanged.

## v0.106: programs as models write them

Of the 102 programs that models wrote in the benchmark rounds, 49 do not pass `check`, most of them because of syntax that other languages have. This version adds what has one clear meaning and
answers the rest with an error that says what to write.

**Patterns.** `match` takes numbers, strings, truth values, ranges (`1..=9`, `90..`, `..0`), `p | q`, patterns in patterns, guards (`x if x > 3`) and several values
(`match (a, b) { (0, _) => ... }`, without tuples). New: `if let`, `let Some(x) = o else { return ... }`, `return`, `break` and `continue` in a branch or case of a value, `for i in a..=b`,
`s[a..b]` and `xs[a..]`, `/=` and `%=`. All of it is translated to the core as it was: a `match` on numbers has the hash of the same chain of `if`s, contracts can use it, and `prove` works
through it. A `match` must cover every value (`E_NONEXHAUSTIVE` names what is missing, such as "other values of A(_)"), and a case that can never match is an error. `examples/patterns.axs`.

**One answer to one mistake.** A wrong token used to end in up to eight errors, most of them not about the mistake. The parser now goes on where the next item starts, says once that a
`}` is missing, and every error has a line and a file. In 6,700 examples with one token deleted, doubled or replaced (`tools/check_mistakes.py --n 200`, new gate step `mistakes`):

| | v0.105 | v0.106 |
|---|---|---|
| exactly one error | 78.6% | 97.8% |
| first error at most one line from the mistake | 95.4% | 99.3% |

**Habits.** 87 forms from other languages have a fixed answer in the same tool. Read as the Axon form with one warning per kind: Rust's types, `struct`, `P { a: 1 }`, `Type::Constructor`, `and`,
`or`, `elif`, `#` comments, functions in functions. Refused with the Axon form in the fix: macros, `as`, `?`, maps, `impl`, `enum`, `x++`, `unwrap`, iterators and others.

Fixed on the way, all of it older than this version:

- **Exponential translation.** What follows a branch that may leave the function was copied into the other branches, so 14 times `if a { if b { return x } }` took 11 s to load (now 0.15 s) and 25 times did not finish.
  Where more than 8 copies would be made, the branch notes how it ends and the rest comes once.
- **"unknown variable" in correct programs**: a variable declared in a branch, assigned in a nested one, and read only for a value that nothing needs.
- **A lost error**: in `v = xs[9]; for ... { if c { continue; } var w = v; }` nothing reads `w`, but the loop still counted as a reader of `v`, so the wrong index was dropped. v0.105 has it
  too; one of 4,000 random programs found it.
- **Rust output that did not compile**: a declared `Option` or an empty list in a loop that is never filled, and two variables with one name but different types in two branches.
- **Crashes and errors without a line**: `0x` without digits, `x²`, a type or constructor in small letters.

Checked: random programs with patterns (`check_programs.py`, 4,000 in the gate and 12,000 others, 61 fixed cases), 510 others compiled to Rust, 130 cut into modules. Programs above 20,000 nodes are left
out of the Rust check, because `rustc` needs gigabytes for them; the tool says how many.

What it brought: 61 instead of 53 of the 102 programs pass `check`. Three of the eight new ones pass all hidden tests of their task, five have mistakes of their own. Whether models solve more
tasks with the new syntax was not measured. Tuples are now the most frequent reason for a refusal.

Hashes: none of the 225 programs in the repository that were accepted before changes. The Rust output of all examples is unchanged.

Not covered: a branch that changes several variables is still translated once per variable, so deeply nested ones grow: 3 of the 12,000 random programs took more than a minute to load. `W_WILDCARD` appears only where a whole case stands for constructors.
A capitalized name in a pattern is always a constructor: `Some(X) => X` is refused now, `let MAX = 5` works as before.

## v0.105: a program computes what it says

`tools/check_programs.py` (new gate step `programs`) writes random programs that mix everything (expressions, lambdas, `if` and `match` as values and as statements, loops,
assignments, `break`, `continue`, `return`, `fail`) and computes the result of every call with an evaluator of its own that shares no code with Axon. With `--rust` the same programs are
compiled. On v0.104, 255 of the first 400 programs and 31 of 36 fixed cases give something else than they should. Fixed:

- **Values that nothing reads were left out**, with their errors and type errors. `let x = xs[9]`, `let ok = check(n)` in a branch, or `y = xs[9]` before `y` is assigned again did
  nothing; `let x = p.typo` and `let x = 1 + "a"` passed `check`. The same held for a loop or a condition whose results nobody used.
- **The declared type of a variable was ignored**: `let x: Str = 5; x + 1` passed `check`. It is compared now, also at every later assignment, and it is the type of the variable.
- **A declared failure could overtake a mistake before it**: `xs[9] = 2; if c { fail("no") }` returned the failure instead of the broken contract. `for i in a..b` evaluated `b` first.
- **Crashes of the tools**: an assignment to an unknown variable in a loop, and an argument called `name` next to several variables that change in a loop or branch
  (`P(name: [1, 2])`), ended in an internal error. In a branch the unknown variable was accepted, and so was an assignment to a variable of a pattern.
- **What a loop shows about a type was forgotten**: after `var out = []; for ... { out.push(x); }`, `out.sort()` was refused, and so were `out[0] + "a"` and `out[0] < "b"` for strings.
- **`push` and `pop` as the value of a block** (`if c { xs } else { xs.push(n) }`) and **`(a < b) == c`** were refused.
- **Rust**: tests with `fails` did not compile when the function declares `fail`. A variable was moved although a later `let` still reads it, so 3 of 320 random programs did not compile.
- An unused record of another module was kept and one of the same module left out, so cutting a program into modules could change a hash. `check_split.py --random N` cuts random programs.

Checked with 24,000 random programs (960,000 results), 800 of them also compiled to Rust, and 1,200 cuts of 400 of them into modules. The seeds are fixed, so the numbers can be repeated.

Hashes: functions that build a record of another module in a branch or loop get the hash that they have in one file. Of the 315 programs in `examples/` and `benchmark/` that existed before, only two copies of one solution change (a range whose two ends can both fail). Functions that compute something
in vain get a new hash, because they now mean something else. The Rust output of the examples is unchanged except for tests with `fails`; the benchmark program copies a list less.

Not covered: Float, effects (`check_effects.py` does those), generic functions, contracts, and functions that call themselves. Loading is about 40% slower (0.37 s for all examples).
A variable without a declared type may still be assigned a value of another type where nothing reads it.

## v0.104: names change nothing

A program must mean the same whatever its functions, variables and types are called. `tools/check_names.py` (new gate step `names`) declares a function under each of 78 builtin
names, with 76 signatures each, next to a program that uses all operators and loops, and gives everything in the examples awkward names: Rust keywords, names of Rust's standard
library, names from the generated file. On v0.103 it finds 154 differences. Fixed:

- **`for x in xs` called a function `len` of the program, and `xs[i] = v` a function `set`.** With `fn len(xs: List<Int>) -> Int` in the module a loop ran as often as that function said:
  a wrong result without any error. With `fn len(s: Stack) -> Int` or `fn set(s: State, ...)`, both likely, no such loop or assignment in the module was accepted.
- **A program's own `type File { ... }`** was declared, but `File` went on to mean the builtin type of an open file. The own type hides it now.
- **`type Option<T> = Some(value: T) | None`** declares what is builtin. It worked within one file, but its values did not fit `Some(x)` in another module, and the Rust output did not
  compile. It now is the builtin type, with the warning `W_BUILTIN`.
- **`Some` or `None` as constructors of another type** (`type Color = Red | None`) are refused where they are declared. Before, `None` still meant the builtin one, and the error came later and
  somewhere else. "type 'Int' defined twice" now says that `Int` is builtin.
- **Rust output that did not compile:** types named `String`, `Vec`, `Rc`, `Clone`, `PartialEq`, `Ord`, `FnMut`, `FnOnce`, `Drop`, `Sized` or `Self`, and functions whose name starts with `ax_`.
  They get another name in Rust only. The output for all examples is unchanged, and so is every hash.

`examples/own_types.axs` has types with such names.

## v0.103: hashes change exactly when they should; locals named like functions

`verify` and `diff` skip whatever has an unchanged hash, so a wrong hash means a wrong "OK". `tools/check_hash.py` (new gate step `hash`) now tests this directly: in every
example it changes one function, or one type, at a time and compares which hashes change with which should, then gives one parameter at a time the name of an unrelated
function, which must change nothing. 1,633 changes in 68 programs; on v0.102 about half go wrong. Fixed:

- **Two different programs had the same hash.** `fn go(inc: Fn(Int) -> Int, x: Int) -> Int { inc(x) }` calls its parameter; with the parameter renamed to `f` it calls the
  function `inc`. Both had the same hash, so `diff` answered "OK: no semantic change" for that edit, and `verify` did not test `go` again.
- **The name of a parameter was part of the hash** if the function calls it (always), or if a function of that name exists in the module (since v0.101). Renaming never changes a hash now.
- **A change seven or more types away was missed**: type hashes were computed in six rounds. There are now as many as the types are deep, and the result is kept, so `check` is
  faster (0.36 s to 0.22 s for the warehouse).
- **`impact` and `context` listed false callers**: every function with a parameter, local or *field* of the same name, for example five dependents instead of one.
- **Correct modules were refused when imported** ("'size' is a Int, not a function") if a parameter or local that is not a function has the name of a function that is called in its scope:
  for locals always, for parameters since v0.101. `tools/check_split.py` skipped just these programs; it no longer does.
- **The Rust output did not compile** for `let size = 3; size(n)`. In Rust any local hides the function, so such calls are now written `self::size(n)`.

The rule itself is unchanged: `f(x)` calls the local `f` if that is a function, and otherwise the function or builtin `f`. `examples/local_names.axs` has all cases,
`examples/recursive_types.axs` types that contain themselves.

**Hashes:** only functions that call through a parameter or local, and their callers, have a new hash (17 example files, 12 of them programs that must not check); `verify` tests them once more.

**Shorter `evidence`:**

- In the benchmark of v0.102 `evidence` printed more than 8,000 characters every time, 6% of everything that was sent to the models, mostly "no_contract" for one function after another.
  Without names it now describes the functions that have a contract, an assumption or something weak below them, and only names the others: 4,300 characters instead of 9,400
  for the warehouse. `--full` prints what it printed before. `tools/check_trust.py` checks that nothing weak is ever left out.

## v0.102: the maintenance benchmark with harder requests: no difference in what is solved, Axon costs more

- **120 attempts, 2 cheap models, the 10 harder requests** ([results](./maintenance/results/2026-12-26-hard/README.md)): 118 solved, one failure in each language. The requests are still too
  easy to tell the conditions apart by success.
- **Effort can be compared, and it speaks against Axon here:** without extra tools about as many turns as Rust (1.13 times, interval 0.95 to 1.34) but 1.9 times the input tokens.
  With `diff`, `context`, `impact` and `evidence` Axon attempts take 1.34 times the turns of those without, and nothing gets better. The behavioural diff never led to an edit.
- **The first run of the same attempts** was worth more for what it broke: the bugs fixed in v0.99 and v0.100. Without those fixes Axon took 1.68 times the turns of Rust.
- `maintenance/effort.py` compares turns, tokens and time in pairs. Of a reply with too many actions only the ones carried out are kept.

## v0.101: cutting a program into modules changes nothing; hashes of mutual recursion

The two module bugs of v0.99 were found by accident, so this version looks for more on purpose. `tools/check_split.py` cuts every single-file example into
2 to 6 random modules and compares: the program must load, keep every function's hash and warning, and have the same outcome of every unit and property
test. On v0.98, 41 of 88 cuts fail. It found, and this version fixes:

- **A wrong result without any error:** in an imported module, a call through a parameter that has the name of one of the module's functions went to the
  *function*. `pub fn go(xs: List<Int>, twice: Fn(Int) -> Int) -> List<Int> { xs.map(|x| twice(x)) }` ignored its argument if the module had a `twice` too.
- **A module's own function as a value** (`xs.map(inc)`) was an "unbound name" as soon as the module was imported.
- **A private function** of another module could be used as a value. Now `E_PRIVATE`, as for a call.
- **Hashes depended on the module's name** for functions with a declared `fail` type or mutual recursion, against SPEC §2.1.

Found while fixing the last one:

- **`verify` missed what a change breaks in mutual recursion.** If `a` and `b` call each other, a change of `a` could leave the hash of `b` as it was, and `b` was
  not tested again. Functions that call each other are now hashed as a group. **This changes the hashes** of such functions and of their callers (66 functions in 7 of
  the examples, no others), so `verify` tests them once more.
- `context`, `impact` and the other commands accept a function that is named like a builtin (`get`); `diff` no longer says "FAIL: OK: ...".
- New gate step `split`; the full gate also compiles 29 of the cut programs to Rust and runs their tests. Not covered: programs with `extern`, and those where a local
  variable has the name of a function (the new checks in `tools/check_lines.py` cover that case).

## v0.100: random values of recursive types end; the benchmark understands how models really write actions

- **Fixed: `check`, `test`, `verify` and `diff` never finished** if a parameter had a type like `type Tree { value: Int, children: List<Tree> }`, a syntax tree
  of two types, or a state that keeps its past states. Every constructor contains the type again, so the random value grew without end. Lists
  of such types now get shorter with depth and are empty in the end; the values of all other types are the same as before. A model lost 300 s and its
  design to this in the `undo` request. New gate step `gen` (`tools/check_gen.py`, 23 checks).
- **A type without any value** (`type T { t: T }`) also hung; functions that take one are now `skipped` with the reason.
- **Fixed: a generic type used above its declaration** was refused ("type 'Pair' takes 0 type argument(s), got 2"). The order of types does not matter now.
- **The benchmark dropped actions without a word** when a model forgot the line break (`Let me read it.@READ app.axs`) or wrote its own tool format
  (`<tool_call>READ app.axs`). That happened 131 times to one model in Axon and at most a few times in Rust, so it distorted the comparison. Both are accepted now,
  and replies without an action are counted.

## v0.99: two old module bugs; ten harder change requests

- **Fixed, a wrong-result bug:** named arguments in a call into another module (`m.f(b: 1, a: 2)`, `m.P(y: 1, x: 2)`) were read **by position**, and
  an unknown or repeated name was accepted. `check` said nothing. It has been so since imports exist (v0.65). Calls inside one module were
  always right. Now both work the same way. Programs that named their arguments in the declared order keep their meaning; no definition
  hash in the repository changes. Writing the solution of a new benchmark request (`rename`) found it. The first trial's Axon attempts
  were scored again with the fix: every outcome is the same.
- **Fixed: correct programs refused as "defined twice".** If a module imports `a` and then `b`, and `a` imports `b` too, `b` was loaded twice and
  `check` said that its first type or function is "defined twice". With the two import lines swapped, the same program worked. Also since v0.65.
  A model in the harder benchmark run below lost a whole attempt to it: it renamed the function twice, and the new name was "defined twice" as well.
- **A function that really is defined twice** is now reported with both lines, and with the file in an imported module. There was no line before.
- **Callers of a function with errors are not run.** `test` and `verify` ran their property tests anyway and reported the same mistake again as a
  crash (`E_INTERNAL: ValueError: 'taxes' is not in list`). They are now `skipped` with the reason, as unit tests were, and tested after the repair.
- **Ten harder requests** in `maintenance/`, 30 in all, with solutions in both languages and 600 more hidden sessions.
- **`--provider lmstudio`** for a local model in LM Studio, also from WSL, and `--context N` for a small context window (the oldest results are forgotten first).
  At most 30 actions per reply are carried out, and repeated reads in one reply are skipped: a local model once wrote 979 reads in one reply.
- `tools/check_lines.py` has 22 new checks for all of this.

## v0.98: the maintenance benchmark after a first trial with models

- **Trial:** 40 attempts, 2 cheap models, 5 requests, $0.63 ([results](./maintenance/results/2026-12-25-trial/README.md)). 35 solved; all 5 failures come
  from the benchmark itself. No conclusion about Axon against Rust or about the tools: the requests were too easy.
- **Fixed:** two requests did not say which error text a bad amount gets; the limit of 8,000 tokens per reply left a thinking model no room to answer (now 32,000,
  and a cut-off reply is reported and counted); the prompt now says that the guide's `axon.py` commands are not available in the loop.

## v0.97: a maintenance benchmark; errors that name their file

- **`maintenance/`:** the benchmark that BENCHMARK.md asks for before more language work. One program in Axon and in Rust, 20 change
  requests, 1,180 hidden test sessions computed by a Python reference, and an agent loop with tools on or off *in both languages*,
  to tell the language apart from its tools. The new tool in both is a behavioural diff of the whole program.
  `maintenance/bench.py selftest` shows that each request can be solved as worded, and that the tests notice when it is not.
  **No model has run it yet**, so there is no result. The programs have about 670 and 850 lines, less than the 2-5k planned.
- **Fixed: lines in programs with imports.** An error in the main module had no line at all, and one in an imported module had a line but
  no file, so it looked like a line of the main module. Now each has its `line`, and those in imported modules their `file`.
  Failed unit tests have a `line` too; they never had one.
- **Accepted:** a line that starts with `&&`, `||`, `==`, `!=`, `<=`, `>=`, `+` or `%` continues the previous one (rustfmt's layout),
  and `pub type`. All were syntax errors before, so no working program changes. Both problems, and the lines above,
  came up while the 9 modules of the benchmark were written. One archived model solution (`date_add`, round 7) that failed to load now does.
- **Not done, on purpose:** state, async and tuples wait for a benchmark result that asks for them.
- **Gate steps `lines`** (`python3 tools/check_lines.py`) **and `maintenance`** (4 requests in the quick gate, all 20 in the full one).

## v0.96: the outside world — `clock`, `random`, `fs`, `net`, simulated in tests, recorded and replayed

- **Four effects and five operations:** `now_ms`, `random_int`, `read_file`, `write_file`, `http_get` (SPEC §5.1).
  Until now such code needed `io`, which is neither tested nor compared by any tool.
- **Tests control the world.** Unit tests get a calm one, the same in both backends; property tests and `diff` get
  arbitrary answers, so a contract that forgets that a write can fail gets a counterexample, with the
  answers that led to it.
- **`run --allow fs,net`, `--record FILE`, `--replay FILE`,** and `test NAME replay "FILE": EXPR`. A run that fails in the
  real world becomes a test that fails in the same way. `verify` runs such a test again when its recording changes.
- `prove` skips functions with these effects, also over a domain.
- The lines of tests and types in surface modules are recorded (used by the diagnostics of v0.97).
- **Not done:** mutable state and async, which the plan makes depend on the maintenance benchmark; `net` in Rust; anything but
  GET. `io` and `ffi` stay outside this mechanism, so `--allow` is no sandbox.
- **Gate step `world`** (`python3 tools/check_world.py`, 46 checks) and `examples/outside.axs`.

## v0.95: fix effects that ran twice, or not at all

- **Fixed: the surface translation repeated or dropped effects** (as far back as `var` merging goes). A branch that assigns
  several variables was translated once per variable, so in `if c { let t = noisy(1); a = t; b = t + 1 }` the call ran
  twice; `if c { let t = noisy(5) }` never ran it. The same held inside loop bodies, for branch conditions, and for a
  call whose only effect is `fail`. Such a body is now translated once, to a generated record (`Merge__N`) with the new value of
  every variable. Which calls have effects comes from the declared effects, also those of imported modules.
- `while` conditions with an effect are allowed (termination unchecked, v0.94); `xs[f()] += 1` with an effect in the
  index is an error, because it would run twice.
- **Rust backend:** a generic value bound inside a loop body no longer gets an unresolved type parameter.
- **Gate step `effects`** (`python3 tools/check_effects.py`): 600 random programs with effectful and failing calls in every
  position, compared with Python on trace and outcome; `--rust` does the same for 150 compiled programs (full gate).
  Negative control: with `AXON_ROOT` at v0.94, 235 of the 600 differ. Beyond the gate, 12,000 programs
  (`-n 3000 --seed 1..4`) agree.
- **No hash changed** in the 312 modules under `examples/`, `bench/` and `benchmark/`: only code with such calls is
  translated differently, and no module in the repository has any where it matters, which is why nothing noticed.

## v0.94: explicit unknowns — holes, assumptions, unchecked loops; two Rust habits accepted

- **Holes: `??`, `?? : T`.** `check` passes and names the type needed and what is in scope; the rest of the module still
  runs; reaching one is `E_HOLE` with the values in scope. `test` and `verify` say `INCOMPLETE` (exit 1) and count how
  many cases passed and how many reached a hole. `prove` refuses anything that can reach one, before any prover sees
  it; `rust` and `mutate` refuse the module.
- **`assume "..."`** at the top level, as a clause or as a statement. No runtime effect, not hashed, listed by `check`,
  `test`, `verify`, `prove`, `evidence` and `diff`. The tools cannot tell whether an assumption is true.
- **A `while` without an inferable measure is no longer an error** (`E_MISSING_DECREASES` is gone) but
  `W_TERMINATION_UNCHECKED`. Such a loop is never proved to end, so no contract that relies on it is ever `proved`. Until now
  every unit test was sure to end; one that can reach such a loop now has a limit of 10 s (`E_TIMEOUT`).
- **Accepted with a warning:** `let mut x` (as `var x`) and a last `_ =>` arm. `_` is expanded when the module loads, so
  the hash and both backends see the exhaustive match, and `W_WILDCARD` names what it hides. This gives up "a new
  constructor breaks every match" for matches that use `_`; `check` still shows them.
- **Tuples stay out.** They were the habit that kept DeepSeek-V3 stuck in the benchmark, but they need a decision about
  types, patterns, hashing and the Rust backend. The error now shows the record to write instead.
- Property tests also put their time limit on evaluating `requires`, which can run a loop without a measure.
- **Gate step `unknowns`** (`python3 tools/check_unknowns.py`: 57 checks with z3), and `examples/unknowns.axs` runs through
  every example step, including `cargo test`. Whether any of this helps a model has not been measured.

## v0.93: the tools claim no more than they checked — `evidence`, honest `prove`, `verify` that remembers failures

- **Fixed: `verify` forgot failures.** It saved the new hashes even when a test or property failed, so running it
  again on the same broken module said "OK: no changes since last verify" (since `verify` exists). With a function
  filter it also recorded functions it had never tested. The baseline now holds only what passed, and also the hash of
  each unit test, so an edited expected value runs again. Old baseline files are ignored once (format version 2).
- **`prove` no longer says "OK: 0 proved".** `OK` means every contract was proved (`complete`), `INCOMPLETE` that some
  were, `NOTHING PROVED` that none was; the last one exits 1. Without z3 the `fix` says how to install it, and a
  `note` says that only the bounded prover ran.
- **`axon.py evidence FILE [FN...]`** (`axon_evidence.py`, SPEC §9.2): per contract `proved`, `proved_in_domain`,
  `tested` (with the number of cases and the reason there is no proof), `assumed` (externs), `unchecked` or
  `refuted`, plus the weakest link among the callees. On `binsearch.ax`: 5 tested, 0 proved, 5 functions without a
  contract.
- **Gate step `trust`** (`tools/check_trust.py`). Negative control: on v0.92 the second `verify` of the failing module
  answers "OK: no changes since last verify".

## v0.92: `diff` — what did an edit change?; `mutate` works again on modules with tests

- **`axon.py diff OLD NEW` / `diff FILE --rev REV`** (`axon_diff.py`, SPEC §9.1). For every function whose content
  hash changed, both versions run on the same inputs, and the smallest input on which they differ is reported, with
  both outcomes. Without a found difference the answer is `no_difference_found` with the number of cases, never
  "equivalent".
  - Inputs are biased toward the constants of the changed code: `n <= 100` -> `n < 100` differs at one value.
  - The two versions keep separate type tables, so an old and a new type of the same name do not mix.
- **Weakened specs are a separate list** (`spec_review`): looser `ensures`, stricter `requires`, removed or edited
  tests, narrowed domains. The verdict is decided by clause inclusion, by an example, or by z3. `--spec-gate` makes
  a non-empty list fail.
- **Fixed: `mutate` ended in `E_INTERNAL` ("too many values to unpack") on every module with a unit test**, since
  v0.73 added the expected code to tests. No gate step ran `mutate`. Expected-failure tests now also judge mutants, and
  mutants keep the module's externs.
- **Gate step `diff`** (`tools/check_diff.py`): 17 planted edits with the report each must produce (among them a rename
  and an equivalent rewrite, which must stay quiet); every example against itself must report nothing; recall on
  mutants that a unit test kills: **255 of 256** found (`python3 tools/check_diff.py`; the gate fails below 95%);
  `mutate` runs on a module with tests. Negative control: `mutate examples/basics.ax` fails on v0.91.
- **`tools/check_all.py --jobs N`** runs independent commands ahead, N at a time. The checks and the default (1) are
  unchanged.
- Limits: a function whose signature changed, or that reads files, is not compared.

## v0.91: the surface parser reports every syntax error in one pass

The benchmark sweep (rounds 3–9, BENCHMARK.md) measured the feedback loop with real models: even
a frontier model compiles only 2/7 tasks under one-shot + checker feedback, because the surface
parser reported **one syntax error per run** — and every model leaks several Rust idioms per file
(`match` on Int literals, tuples, `_`, `let mut`, `s[0..4]`, `format!`). Each additional error
cost a whole round trip, and models rotate idioms faster than they fix them.

- **The parser now recovers and reports everything in one pass**: `err()` records into `ERRS`;
  statement-level recovery in `block()` skips to the next statement, item-level recovery in
  `program()` skips to the next top-level item, and `translate()` raises one `E_SYNTAX` whose
  message lists every collected error with its line and fix (plus a `syntax_errors` list).
  A signature error still skips that item's body — recovery descends no deeper than needed.
- **The message format:** `"3 syntax errors:\nline 3: ...  (fix: ...)\nline 8: ..."` — one round
  trip per iteration instead of one per error.
- **Regression:** the new gate step `multi_syntax` (`tools/check_multi_syntax.py`) pins the
  behavior: a file with three planted Rust-isms must report them all in one message. Negative
  control: on v0.90 the same file reports only the first (`line 3`), missing `line 8`.
- **Gate:** full quick gate green (adds the `multi_syntax` step); modules_bad 8/8 and
  generic_bad 18/18 unchanged — no existing example or suite result changed.

## v0.90: generated Rust uses the names as written — no `__N` (ToDo P3-7, last item)

- The surface translator names each reassignment (`best` → `best__1`) and renames a user function
  that collides with a builtin (`max` → `max__0`). Since v0.83 no tool output showed those names,
  but the generated Rust did: 117 identifiers in 10 examples' crates.
- **Locals** (`rust_locals`, `_binders`): a version becomes plain Rust shadowing
  (`let best = best + 1;`, `let mut out: String = String::from(&*out);`) unless the new binding
  would hide another variable that is still referenced in its scope.
  - The scopes mirror what the emitter produces, including its hidden references: loop variables
    are reassigned at the end of every iteration, after the `with` bindings, and parameters at
    every tail self call.
  - Names bound together (a pattern's binders, a lambda's parameters) must differ.
  - A version that cannot shadow is `best_1` if that name is unused in the function. Over all
    examples: **177 versions shadow, 22 are `x_N`, none keeps `__N`.**
  - The emitter's move and borrow analysis still runs on the unique core names. Only `ident()`
    output changes, so ownership decisions are unchanged.
- **Functions** (`fn_renames`): `max__0` is emitted as `max` unless a local anywhere in the module
  has that name; 10 functions over the examples.
- Contract messages (`precondition of f violated …`, loop invariant and measure messages) and the
  `/// Axon:` doc comments show the written names (`undecorate`).
- **Gate:** `no_generated_names` also scans every generated `lib.rs` (string literals excluded),
  5 × 63 outputs.
  - **Negative control:** with the v0.89 backend it finds 117 identifiers in 10 files; with v0.90,
    0.
  - Every example compiles and passes `cargo test`.
- **Tools that call into a generated crate** use `axon_rust.rust_paths(mod)` for function paths:
  difftest, `benchmark/harness.py`, and the gate's `api_transpile` check. The first full gate of
  this version caught them still calling `max__0`: compile errors in difftest for `huffman.axs` and
  `stdlib/*`, not mismatches. Harness check: the committed round-2d solutions score 153/153
  (`roman_strict`) and 160/160 (`csv_fields`).
- RUST_BACKEND.md gains a Names section.
- **Full gate (local, z3 5.4.1): OK: all steps green in 1973.1 s.** difftest 65,647 cases, 0
  mismatches; `cargo test` 59/61 (the 2 expected-failure files); `api_transpile` 663 functions;
  `no_generated_names` 310 outputs, 0 found.
- G5/G8: the interpreter, checker and hasher are unchanged in this version.

## v0.89: module names reach the tools (pre-existing since v0.65)

- **`module X` was ignored for files loaded by path.** `load_file` (every CLI command) takes the
  `(module ...)` forms out before building the module, so every module was named `main`. That
  name shows in `render` ("# module main"), `graph`, and the crate name of `axon.py rust` (always
  `main`), for surface and core files alike. Only the Python API (`axon.load(src)`) kept the name.
  - Fix: the root module gets its declared name.
  - Without a `module` line, the file name is used, as SURFACE.md and AXON_FOR_LLMS.md already
    said: `tail_calls.axs` is module and crate `tail_calls`.
  - A crate name that would clash with Rust's own crates (`std`, `core`, `alloc`, `proc_macro`,
    `test`) gets `_ax` appended (`module std` → crate `std_ax`, builds).
- Every tool that builds a crate takes its name from `transpile` (difftest, harness, perf, the
  gate), so nothing else depended on `main`. No example declares a Rust crate dependency that could
  share its name.
- **Full gate (local, z3 5.4.1): OK: all steps green in 2019.0 s.** Every example compiles under its
  own crate name: `cargo test` 59/61 (the 2 expected-failure files), difftest 65,659 cases, 0
  mismatches. Test outputs and hashes do not contain the module name.
- SPEC §2 and SURFACE.md document the default.

## v0.88: non-tail recursion up to 100,000 calls (ToDo P2-5 done); R.2 F26 (late alarms)

- **`Interp.MAX_DEPTH` 3,000 → 100,000.** Python 3.12 runs pure-Python recursion without C
  stack, so the limit is memory: about 3.5 KB per Axon call (357 MB peak at 100,000).
  `sys.setrecursionlimit` is 4,000,000 (up to ~40 Python frames per call).
  - **No C recursion per call:** `any`/`all`/`count`/`position` were C builtins over generators,
    which add a level of C recursion each time. CPython limits that far below 100,000
    (`via_any(10000)` raised `RecursionError`). They are now plain loops.
  - **Unit tests:** Python's own `RecursionError` (only reachable with values nested deeper than
    this) is reported as `E_DEPTH`, not `E_INTERNAL`.
  - **Property tests keep finding runaway recursion.** Reaching depth 100,000 takes about 3 s,
    longer than the 2 s per-case limit, so a runaway would have become a mere `W_SLOW`. Instead,
    a case that runs out of time while its call stack is deeper than 3,000 (the old limit) is an
    `E_DEPTH` counterexample: "call depth was N in 'f' when the case ran out of time (2.0 s)",
    with the last 3 argument sets.
    - It is not minimized (`"minimal": false`), because each attempt would take the full 2 s.
    - A shrinking attempt that runs out of time now ends the shrinking and keeps the
      counterexample found so far. Before, it turned the whole result into `W_SLOW`.
    - Nothing v0.87 reported as `E_DEPTH` goes unreported: those cases were deeper than 3,000.
    - **Shrinking has a 10 s budget** (`SHRINK_SECONDS`). A candidate can now recurse 100,000 deep
      before failing (~1.5 s), and stepping toward the depth boundary one value at a time took
      156 s for `prove_soundness.axs`'s mutual recursion `mutual_a`. With the budget it takes 11.7 s;
      its counterexample is less shrunk than in v0.87. Ordinary counterexamples shrink in
      milliseconds and are unchanged.
  - **Compiled Rust:** `axon.py rust` writes `.cargo/config.toml` with `RUST_MIN_STACK = 1 GiB`
    for `cargo test` threads (128 MiB measured enough for depth 100,000 in debug builds, including
    closures). `tools/difftest.py` and `bench/perf.py` run in a thread with a 1 GiB stack.
- **`examples/deep_recursion.axs`** (6 tests): `sum_to(60000)`, `build_up(30000)` (pushes onto the
  recursive result, in place since v0.86), `via_any(30000)`, `via_fold(30000)` and `nest(40000)`.
  - v0.88: 6/6 in `axon.py test` and in `cargo test`; difftest 300 cases, 0 mismatches.
  - **Negative control (v0.87):** the 5 deep tests fail with `E_DEPTH`. Without the generated
    `.cargo/config.toml`, `cargo test` aborts: `thread 'axon_tests::t_a' has overflowed its stack`.
  - Runaway recursion is still caught: `runaway(n) = 1 + runaway(n + 1)` and an odd `down2(n - 2)`
    are `E_DEPTH` counterexamples (v0.87: minimal inputs, 1.0 s; v0.88: 5.7 s for the file).
- **R.2 F26 (high, found by the v0.88 full gate).** The per-case timer raised `_Slow` from the
  signal handler. Python runs a handler late, after a long C operation such as freeing the
  traceback of a 100,000-frame error, so the exception could land in an `except` or `finally`
  block after the case had finished. difftest of `prove_soundness.axs` crashed with a traceback
  in its `finally`. The race existed before, but cases rarely ran close to 2 s.
  - Fix: the handler only sets a flag. The interpreter polls it once per call, per loop
    iteration and per `forall`/`exists` step, and raises `_Slow` there, inside the case.
  - `arm()`/`disarm()` clear the flag, in the property tester, the shrinker, difftest and the
    counterexample replay.
  - Checked: an endless `while` and a `forall` over 10^12 still give `W_SLOW` after 2 s.
- **Docs:** SPEC §6 (`E_DEPTH` at 100,000, Rust stacks, `RecursionError`) and §6.1 (deep cases that
  time out), AXON_FOR_LLMS.md, RUST_BACKEND.md ("Recursion depth").
- **`bench/perf.py`** (Rust main in a 1 GiB-stack thread; `build_rec`/`build_push` capped at 100,000
  instead of 2,900): `build_push` (`build_p(n - 1).push(n)`) from 20,000 to **80,000 deep**: ratio 4.54
  in the interpreter (2.28 s at 80,000) and 3.73 in Rust. Non-tail recursion 99,000 deep: 2.59 s in
  the interpreter. `build_rec` builds with `cons`, which copies the list in both backends (prepending
  to an array is O(n)); it stays quadratic: 6.48 (interpreter) and 13.0 (Rust) for 2,000 → 8,000.
  Building by `push` is the linear pattern. All loop patterns stay at ratio 3.3–4.3 (Rust
  `list_push` 5.3 on sub-millisecond times).
- **Gates (z3 5.4.1):**
  - Full gate: difftest **65,647 cases, 0 mismatches**; `cargo test` 59/61 (the 2 expected-failure
    files); `hang_guard` OK. Its one failure was the timeout of `axon.py test
    examples/prove_soundness.axs` (over 600 s, `mutual_a` shrinking for 156 s), fixed by the shrink
    budget.
  - With the budget, the quick gate: **OK: all steps green in 564.6 s** (test 58/62). difftest and
    `cargo test` do not run the shrinker.
  - The full gate takes longer (deep cases now run instead of stopping at 3,000 frames):
    `difftest examples/prove_soundness.axs 50` 341 s (v0.87: 105 s).
- **G8:** `axon.py test` JSON over the 61 shared examples is identical to v0.87 except in
  `prove_soundness.axs`:
  - `depth_and_noterm`: the time-out `E_DEPTH`, not minimized;
  - `mutual_a`/`mutual_b`: E_OVERFLOW inputs shrunk within the 10 s budget, so they depend on
    machine speed;
  - the usual `W_SLOW` iteration counts.
- G5: hashes are unchanged (no checker/hasher change).

## v0.87: String mode in compiled Rust — linear string building (ToDo P2-5, part)

- **String mode** (`axon_rust.py`: `str_friendly`, `emit_string`, `stringable`), like the Vec
  mode for lists. A Str loop variable that is only appended to (`s + x`, `concat(s, x)`, under
  `if`, and through the `let` chains the surface translator produces for several appends per
  iteration) and otherwise only borrowed (`len`/`get`/`slice`) is a `String` inside the loop.
  Each append is a `push_str` on the moved `String`. It becomes an `Rc<str>` once when it leaves
  the loop (or for contract-only clauses).
- **`bench/perf.py` `str_append`, compiled Rust** (Rust n raised to 200,000):

  | | t(n), n = 200,000 | t(4n) | ratio |
  |---|---|---|---|
  | v0.86 (`ax_concat` copies) | 1.675 s | 38.746 s | 23.13 |
  | v0.87 (String mode) | 0.0027 s | 0.0103 s | **3.81** |

  All other Rust patterns are unchanged: `list_push` 4.03, `list_concat` 4.08, `cond_push` 3.63,
  `set_loop` 2.56.
- **Correctness:** `examples/inplace.axs` gains `repeat_ab`, `digits` and `wrap` (String mode; `wrap`
  appends up to three times per iteration through `if`s), plus `str_alias` (`t = s` keeps the old
  value) and `str_double` (`s + s`), which correctly stay `Rc<str>`.
  - `cargo test` 20/20; difftest 1,042 cases, 0 mismatches.
  - The generated crate declares exactly three `let mut …: String` loop variables (`s__1`,
    `s__3`, `out__3`).
  - An invariant that reads the String-mode variable (`s.len() == 2 * i`) compiles and is checked
    under `cargo test --features contracts`, including an expected `E_INVARIANT` failure.
  - Among the existing examples, `strings.ax` (2 loops) and `surface_more.axs` (3) now use String
    mode: `cargo test` passes, difftest 500 and 350 cases, 0 mismatches.
- RUST_BACKEND.md has a String mode section; SPEC §6 mentions it.
- **Full gate (local, z3 5.4.1): OK: all steps green in 1440.2 s.** difftest 65,571 cases, 0
  mismatches; `cargo test` 58/60 (the 2 documented expected-failure files); `hang_guard` OK.
  The interpreter and the hashes are unchanged in this version.

## v0.86: in-place list updates in the interpreter (ToDo P2-5, part); R.2 F25 (typed `[]` crashed the SMT)

- **Interpreter `push`/`set`/`+`/`cat` run in place when the old list can never be seen again.**
  Lists stay values; `push`/`set`/`+`/`cat` still return a new list. But the interpreter now
  modifies the list when no one can observe the difference, in two cases.
  - **Loops** (`Interp.loop` → `ev_upd`/`update`): an update in tail position (through
    `if`/`let`/`do`/`match`, and `(let t (push xs e) t)`) of a `with` binding or a `next` value.
    The update runs in place if both of these hold:
    - **liveness:** no later `with`/`next` expression of the iteration mentions any name bound to
      the list. Axon has no shadowing, so a name means one binding.
    - **exact reference count:** `sys.getrefcount` equals the references the loop's own
      environments hold (counted by identity), so no other variable, structure or caller holds it.
    - A loop with a lambda that becomes a closure value in its `with`/`next` clauses never updates
      in place (a closure could read the old list later). Lambdas passed directly to `map`/`filter`/…
      are fine.
    - The previous state shown in `E_INVARIANT`/`E_DECREASES` diagnostics keeps an undo log
      (`_Prev`), so it is unchanged (checked: an invariant failure after a push and a set in one
      iteration shows the same `previous_state` as v0.85).
  - **Fresh temporaries** (`_fresh`): when only the builtin's argument list holds the list, e.g. a
    call's result in `build(n - 1).push(n)`.
- **Negative controls** (`examples/inplace.axs`, 15 tests; `examples/inplace_core.ax`, 2 tests;
  both identical on v0.85):
  - Without the reference-count check: `alias_keep` (a `snap = xs` alias) and `nested` (a list
    of lists containing the list) fail.
  - Without the liveness check: `old_name` (`let old = xs; xs.push(i); … old.len()`) and both
    core cases fail (`order-core`: a later `next` value reads the old list; `with-alias`).
  - With `_fresh` always true: `keep_arg` (a call returning its argument) and `keep_field` (a
    record's list field) fail.
  - difftest: `inplace.axs` 592 cases, `inplace_core.ax` 100 cases, 0 mismatches.
- **`bench/perf.py`** gains `list_concat`, `cond_push` and `build_push`; `set_loop` now runs at
  n = 20,000 in the interpreter. `python3 bench/perf.py`, interpreter, t(4n)/t(n) at n = 20,000:

  | pattern | v0.85 | v0.86 |
  |---|---|---|
  | `list_push` (`xs = xs.push(i)`) | 12.14 | **4.08** |
  | `list_concat` (`xs = xs + [i]`) | 11.75 | **3.89** |
  | `cond_push` (push under `if`/`let` in a `for`) | 7.52 | **4.12** |
  | `set_loop` (`xs[i] = i`) | 10.38 | **4.16** |
  | `str_append` (ropes since v0.57) | 4.10 | 4.15 |

  At 4n, `list_push` takes 1.92 s (was 9.84 s) and `set_loop` 4.12 s (was 16.52 s). A binary
  heap built by sifting (`heap` in `inplace.axs`) is linear too: 4.19 for 4,000 → 16,000
  elements. `build_push` is limited to 2,800 deep by the recursion limit; see v0.88.
- **R.2 F25 (medium, pre-existing since v0.63):** the SMT encoded a typed empty list `[]`
  (core `(nil T)`) with the *element* sort, so z3 raised "Non-sequence … passed to Empty".
  Every function containing `var xs: List<Int> = []` was `unbounded` with an `internal:` reason.
  The gate's `prove internal` check found it on `inplace.axs`.
  - Fix: `(nil T)` is `Empty(Seq(T))`.
  - `prove_complete.axs` `nil_len` is proved (v0.85: internal error).
  - `prove_soundness.axs` `nil_len_wrong` (`ensures result == 1` for an empty list's length) is
    refuted with a replayed counterexample, and is listed in `tools/smt_coverage.json`.
  - The R10 snapshot gains that one entry on z3 4.9.0, 4.13.4 and 5.4.1 (`--r10-only
    --update-r10`); no other entry changed.
- **SPEC §6** describes the cost of list updates.
- Quick gate on z3 5.4.1: **OK: all steps green in 495.8 s** (test 57/61; replay 56/56; `no_internal`
  305; `api_transpile` 652 functions).
- **G8:** `axon.py test` JSON over all 59 examples is identical to v0.85, except for the two new
  suite cases and the timing-dependent iteration counts in `prove_soundness`'s `W_SLOW` messages.
- G5: hashes are unchanged (no checker/hasher change).

## v0.85: two v0.81 regressions found by CI (R.2 F22 difftest hang, F23 Rust tail call with a moved list); F24 replay timeout reason

- **R.2 F22 (high, in the reviewer's own v0.81).** The CI full gate of v0.81 ran for over 75
  minutes; v0.80 took 18.
  - Cause: since v0.81 a non-terminating self tail call loops in constant stack instead of failing
    fast with `E_DEPTH` (3,000 frames, milliseconds). `tools/difftest.py` skipped an interpreter
    case that hit its 2 s alarm (`_Slow`) and drew a new input, up to `n × 50` = 2,500 tries per
    function.
  - `examples/prove_soundness.axs` has deliberately non-terminating functions (`no_termination`,
    `no_term_callee`, `via_no_term`; `dec_to_zero` on huge `n`), so its difftest ran for up to
    ~83 minutes per function. Locally it was the only file over a 600 s cap. In CI the step timeout
    is 1500 s × 2.
  - It was not caught locally because the v0.81 checks ran difftest on `toolkit.axs` only, not the
    full gate.
- **Fix:** like the property tester (which stops a function at its first `W_SLOW`), difftest stops
  a function after 10 slow cases (at most 20 s) and lists it in the new output field
  `slow_functions`. The gate records it per file.
  - `difftest examples/prove_soundness.axs 50`: **105 s** (over 600 s before); 4,810 cases, 0
    mismatches. `slow_functions`: `dec_to_zero`, `no_termination`, `no_term_callee`,
    `via_no_term`.
  - Coverage kept: `stdlib/numbers.axs` 1,510 cases in 56 s (v0.84: 1,550 in 115 s), `toolkit.axs`
    3,011 in 88 s (v0.84: 3,050 in 154 s). A cut-off at 3 slow cases left `is_prime` with 7 cases,
    so 10 was chosen.
- **R.2 F23 (high, also v0.81).** The Rust tail-call loop pushed the `ensures` frame (clones of
  the current parameters) *after* evaluating the arguments. When an argument moved a parameter
  (`bsearch_range(xs, key, lo, mid)`: `let __a0 = xs;`), the push used it after the move, so
  `examples/binsearch_recursive.ax` no longer compiled (E0382).
  - The full gate's `cargo test` and difftest steps fail on it. The v0.81 checks did not include a
    full gate run.
  - Fix: the frame is pushed first; the parameters do not change before the reassignment.
  - `cargo test` 4/4 with and without `--features contracts`; difftest 632 cases, 0 mismatches.
- **R.2 F24 (medium).** `axon_smt._gate` replays a counterexample a second time with a 2 s alarm.
  A replay that *timed out* was reported as "counterexample did not fail on replay (spurious or
  unreachable state)", which is wrong.
  - Under machine load (the quick gate next to 4 parallel difftests) this flipped `bad_loop`
    from refuted to that reason, and the R10 snapshot reported drift.
  - Now: "counterexample replay timeout (over 2 s): neither confirmed nor spurious". It contains
    "timeout", so R10 treats it as volatile, like a solver timeout. It can never become "proved".
  - Shown by calling `_gate` directly: v0.84 gives the "spurious" reason for a 5.5-million-iteration
    replay; v0.85 gives the timeout reason. A fast refutation is still `refuted`.
- **Full gate (local, z3 5.4.1): OK: all steps green in 1421.5 s.**
  - difftest: 64,379 cases, 0 mismatches.
  - `cargo test`: 56 of 58 crates pass; the other 2 are the documented expected-failure files.
  - `hang_guard` OK.
  - `slow_functions` are listed per file (e.g. `toolkit.axs`: `fib`, `is_prime`, `pad_left`).
  - The CI artifact of v0.81 shows exactly these failures: `difftest`/`cargo test` on
    `binsearch_recursive.ax` and `difftest examples/prove_soundness.axs 50 did not finish within
    3000s`.
  - G5: `axon.py` is unchanged; no hash can change.

## v0.84: the P3-7 benchmark from the cheat sheet alone; R.2 F20 (transpile via the API emitted no functions), F21

- **LLM benchmark (ToDo P3-7 proof).** A fresh contestant (a general-purpose subagent with no
  memory) got only `AXON_FOR_LLMS.md`, no SURFACE.md and no examples, and solved the 7 round-2
  tasks (`BENCH_TASKS=tasks2`).
  - New workspace variant `axon-llm` in `benchmark/setup_workspaces.py`: copies `axon.py`,
    `axon_surface.py`, `axon_smt.py` and the cheat sheet; the `./check` kinds are
    test/check/prove/render.
  - `benchmark/analyze.py` scores `axon-llm` as surface.
  - Scored with `harness.py score` (compiled Rust, contracts on): **1078/1078 hidden cases**,
    7/7 tasks, 3,842 implementation tokens, 11 tool runs (1 failed), 140 s span.
  - Baselines: Rust 1078/1078, 3,332 tokens, 8 runs; Axon v0.9 with the 9 KB guide and 2
    examples 1078/1078, 3,638 tokens, 14 runs. BENCHMARK.md round 2d; raw data and the
    contestant's report in `benchmark/results/round2-llm-v083/`.
  - **Scope:** one contestant, one run. Being limited to the cheat sheet was an instruction, not a
    sandbox.
- **Cheat sheet gaps reported by the contestant, fixed:**
  - `while` measures: when one is inferred, `E_MISSING_DECREASES`, and that the measure is checked
    only before an iteration that runs.
  - A record constructor and a function returning `Option` with a `match` test.
  - `Str <` ordering, `split` on `""` and with an empty separator, and what `parse_int` accepts.
    Each fact was checked with `axon.py test` (12 probes).
  - `E_MISSING_DECREASES` and `W_WEAK_COVERAGE` added to the table.
  - Size: 9,055 bytes, **2,754 tokens** (`cl100k_base`) and 2,773 (`o200k_base`), still under
    3,000.
  - The example module checks and passes 3/3 tests; `prove` proves 1 function.
- **R.2 F20 (high), found by scoring.** `axon_rust.transpile` on a module from `axon.load()`, the
  Python API that `benchmark/harness.py` uses, emitted **no functions, only the tests**.
  - Cause: `RustGen.crate` kept a root function only if `fn_mod.get(name) == ""`, and a module
    without a module graph has no `fn_mod`. Broken since v0.65: every Axon solution failed to
    compile in the harness. The CLI (`load_file`) was not affected.
  - Fix: `fn_mod.get(name, "")`.
  - New gate step `api_transpile` (also in `--quick`, no cargo): the 50 import-free examples (633
    functions) are loaded with `axon.load`, checked, and transpiled; each function must appear
    as `fn NAME`.
  - **Negative control:** with the fix reverted, the step fails.
- **R.2 F21 (low).** `axon.py rust` on a module with tests but no functions failed with
  `E_INTERNAL` when a test used `let` (`RustGen.cur_fn` was set only by `emit_fn`). Tests
  emitted after functions also looked up the last function's `?`-let records.
  - Fix: `cur_fn` is initialised and reset to `None` for the tests.
  - `examples/tests_only.ax`: check/test/prove/hash/render OK, `rust` + `cargo test` 2/2,
    difftest 0 mismatches.
- Quick gate on z3 5.4.1: **OK: all steps green in 621.0 s** (test 55/59 with `tests_only.ax`;
  `no_internal` 295; `api_transpile` 633 functions, 0 missing; `no_generated_names` 0).
- G5: `axon.py` (checker, hasher) is unchanged in this version; no hash can change.

## v0.83: fluency for LLMs — no `__N` in output, a targeted `W_NAMED_REQUIRED`, `AXON_FOR_LLMS.md` (ToDo P3-7, part)

- **No generated names in user-facing output.** The surface translator renames a user function
  that collides with a builtin (`max` → `max__0`) and each reassignment of a variable
  (`best` → `best__1`); those names leaked into `check`, `test`, `prove`, `render` and `hash`.
  - `generated_names(mod)` collects the translator's `name__N` identifiers of a surface module
    (functions, parameters, every symbol in bodies, contracts and tests, imported modules
    included). `emit` and `render` map exactly those tokens back to the written name, and the
    `[test]` property-test lines on stderr do the same.
  - The core keeps `name__N`, so hashes and in-process tools are unchanged.
  - Measured with `grep -oE "\w+__[0-9]+\b"` over `check` + `render` of every
    `examples/*.axs`: 632 hits on v0.82, **0** on v0.83. An imported surface module that renames
    `max` shows as `lib.max` in `prove`, also in a refutation path.
  - **Gate:** new step `no_generated_names`. Every `test`/`prove`/`check`/`render` output the
    gate already collects (4 × 58 commands) must not contain `\w+__\d+\b`.
- **`W_NAMED_REQUIRED` warns only on a plausible swap.** A positional call to a function with
  several parameters of the same type warns only when an argument is a variable named after a
  *different* parameter of that type (`clamp(lo, x, hi)` for `clamp(x, lo, hi)`). Literals,
  expressions and unrelated names no longer warn. The surface mixed named/positional rule
  (`E_NAMED_REQUIRED`) uses the same test.
  - Warnings over all examples (`axon.py check`): **116 → 8**. `W_NAMED_REQUIRED` went from
    109 to 1, `W_DEEP_NESTING` stays at 7.
  - The remaining `W_NAMED_REQUIRED` is a true positive: `sha256.axs` calls
    `add(state, rounds(…))` where `add` has parameters `(s, state)`. The first argument is named
    after the *second* parameter. The call is correct (addition commutes) and the warning shows
    the named rewrite.
  - The 7 `W_DEEP_NESTING` warnings are in the core examples kept as "before" versions:
    `rewrite_json.ax` (6, the JSON parser that `rewrite_json.axs` flattens) and `v06.ax`
    (`eval-digits`). They are unchanged.
- **`AXON_FOR_LLMS.md`** (new): the complete surface syntax, types, builtins, contract and test
  idioms (`fails E_*`, `requires`/`ensures`, loops with `invariant`/`decreases`), the edit →
  `check` → `test` → `prove` loop, and the error codes with their fixes.
  - Size: 7,935 bytes, 1,319 words. **2,412 tokens** (tiktoken `cl100k_base`) and 2,428
    (`o200k_base`), under the 3,000 limit.
  - Its worked example module passes `check`, `test` (2/2) and the property test (2/2).
- **Surface is the only authoring syntax.** README, SPEC.md and SURFACE.md now say so. Core
  stays the parseable intermediate form that tools read and that `render`/`context` print.
- **Not done in this version:**
  - Generated Rust identifiers still contain `__N` (they are not user-facing output).
  - The LLM benchmark is the remaining P3-7 proof (v0.84).
- Quick gate on z3 5.4.1: **OK: all steps green in 576.3 s** (test 54/58; `no_internal` 290;
  `no_generated_names` 232 outputs, 0 found; `must_not` 38/38).
- G5: all 871 hashes of the 124 files under `examples/` are identical to v0.82 (`axon.py hash`,
  values compared; names in the output are now undecorated).

## v0.82: FFI that works in both backends (ToDo P2-6)

Until v0.81 an `extern` named a Rust function, so code calling it could not run, be tested, be
property-tested or be proved in the interpreter (`E_FFI`).

- **C externs.** `(extern NAME (params ...) (returns T) (requires ...) (ensures ...) (c "symbol"
  "library" (ARG-KIND...) RET-KIND))`.
  - Argument kinds: `long`/`int` (Int), `ulong`/`uint` (Int or U64), `double` (Float), and
    `bytes` (a `List<Int>` as `x & 0xff` bytes, or a `Str` as UTF-8), which passes a pointer
    and its length.
  - Interpreter: `ctypes`. The library is located with `ctypes.util.find_library` and the
    symbol resolved **at load time**.
  - Rust: a `#[link(name = …)] extern "C"` block plus a safe wrapper with the same marshalling
    (`as u8`, `as` casts) and the same contracts.
  - The extern's `requires`/`ensures` are type-checked and checked at the boundary in both
    backends.
  - The `ffi` effect stays explicit in every caller. Functions and tests whose externs are all
    C-bound are property-tested and difftested like pure ones (`ffi_runnable`); Rust-only
    externs keep the old rules.
  - The hasher identifies a C extern by library, symbol and ABI.
- **Proof** (`examples/ffi_zlib.ax`): zlib's `crc32` is bound and compared with the pure Axon
  CRC-32 of `examples/checksum.axs` (now `pub fn crc32`; `pub` is not hashed).
  - `crc_zlib`'s `ensures` is `result == checksum.crc32(bytes)`; `crc_concat` checks zlib's
    running checksum against `checksum.crc32(a ++ b)`.
  - `axon.py test`: 12/12 unit tests. The property test runs 300 cases each for `crc_zlib` and
    `crc_concat` against the Axon implementation: 0 counterexamples.
  - `cargo test`: 12/12, linked against libz.
  - `tools/difftest.py examples/ffi_zlib.ax 100`: 1,329 cases (100 each for `crc_zlib` and
    `crc_concat`), interpreter (ctypes) vs Rust (linked), 0 mismatches.
  - **Negative control:** bound to zlib's `adler32` (same C signature), both functions get
    counterexamples and 3 unit tests fail. difftest still agrees, rightly: both backends call
    the same wrong symbol.
- **Load-time errors** (`examples/ffi_bad/`, 7 cases in `tools/check_must_not.py`, which now
  holds 38 cases):
  - `E_FFI`: missing library (`cannot find the C library 'no_such_axon_lib'`), missing symbol,
    a Str parameter passed as `long`, kind count, result type, unknown kind.
  - `E_EFFECT`: a test calling a Rust-only extern.
- **Gate:** `toolkit.axs` is difftested again; its exclusion as "hanging" was stale (it
  completes in ~2.5 minutes). CI installs `zlib1g-dev` for the full gate's cargo builds.
  - Quick gate on z3 5.4.1: **OK: all steps green in 532.2 s** (test 54/58; `no_internal` 290;
    `must_not` 38/38; replay 55/55).
  - G5: all 782 hashes of v0.81 are unchanged.
  - G8: `axon.py test` JSON identical to v0.81 for every example except the new one
    (`prove_soundness`, `tail_calls` and `toolkit` were not rerun for this comparison: FFI does
    not touch them, and they take minutes).

## v0.81: self tail calls in constant stack; `_flat` without copies; `bench/perf.py` (ToDo P2-5, part)

- **Self tail calls** (both backends). A call of the function itself in tail position (through
  `if`, `let`, `do`, `match`; positional or named arguments) no longer recurses.
  - Interpreter: `ev_tail` returns a `_TailCall`, and `Interp.call` loops and rebinds the
    parameters.
  - Rust: the body runs in `loop { …; break body; }` over `mut` parameters; a tail call
    evaluates its arguments, reassigns, and `continue`s.
  - Contracts are unchanged: `requires` is checked on every call. While a function has
    `ensures`, each frame's parameters are kept (Rust: only when contracts are on) and checked on
    the way out, innermost first, exactly as before. The `bad_ens` probe still reports the
    `n = 0` frame.
  - **Negative control:** `examples/tail_calls.axs` (7 tests: depth 100,000 positional, named,
    behind `let`/`match`, `requires` per iteration).
    - v0.78: the 3 deep tests fail with `E_DEPTH` in the interpreter. The debug Rust build
      aborts: `thread 'axon_tests::t_sum' has overflowed its stack`.
    - v0.81: 7/7 in `axon.py test` (9.8 s) and in `cargo test`; difftest 250 cases, 0 mismatches.
    - Depth 10⁶: 26.9 s in the interpreter (`bench/perf.py`).
  - **Behaviour change (documented in SPEC §6):** a non-terminating self tail recursion now
    loops instead of raising `E_DEPTH`. The property tester's `W_SLOW` warning says so:
    `prove_soundness.axs` `no_termination`, `no_term_callee` and `via_no_term` went from
    `E_DEPTH` counterexamples to `W_SLOW: … the self tail call of 'no_termination' ran 423018
    times without finishing — it may not terminate`. `prove` still reports them unproved ("not
    a structural decrease"). This is the only `axon.py test` JSON difference from v0.80 across
    all examples (G8).
- **`_flat`** no longer copies a list that contains no rope, on every library call: it scans,
  and copies only when a rope is inside. No builtin mutates its input, which was checked.
- **`bench/perf.py`** (new) times each pattern at n and 4n; a ratio of about 4 is linear and
  about 16 quadratic. Run on this machine with `python3 bench/perf.py`:

  | pattern | interpreter n → ratio | Rust n → ratio |
  |---|---|---|
  | string append in a loop | 20,000 → **2.96** (ropes) | 20,000 → **30.8** (quadratic: `ax_concat` copies) |
  | list push in a loop | 20,000 → **13.4** (quadratic: `push` copies) | 200,000 → **3.54** (Vec mode) |
  | `set` in a loop | 2,000 → 4.99 (copying `set`; small n) | 20,000 → 2.78 |
  | tail recursion | 100,000 → **4.13** (was `E_DEPTH`) | 10⁷ → constant (LLVM folds the loop) |
  | build a list recursively | 500 → 4.56 (non-tail, ≤ 2,900 deep) | 500 → 7.5 |

- **Not done in this version (P2-5 stays open):**
  - The interpreter's `push`/`set` still copy. In-place updates of loop variables conflict
    with the loop's `previous_state` diagnostics, which keep the previous iteration's values by
    reference.
  - Compiled string append is still quadratic: `Rc<str>` cannot grow; this needs a String mode
    like the existing Vec mode.
  - Non-tail recursion keeps the 3,000-frame limit.
  - `python3 tools/difftest.py examples/toolkit.axs 50` completes: 3,050 cases, 0
    mismatches, 138.9 s. The ToDo's "does not finish in 10 minutes" was already stale: v0.78
    took 49.6 s. The slowdown comes from deep tail-recursive cases, which stopped at 3,000 frames
    (and were skipped) and now run until the 2 s per-case limit.
- G5: all 777 hashes of v0.80 unchanged.
- **R10:** `no_term_callee`'s counterexample no longer replays (the replay loops until its
  2 s limit), so it is `unbounded: no replayable counterexample found`, a volatile reason.
  `replay_refutations` is 55/55 (was 56/56). The snapshot entries for 4.9.0, 4.13.4 and 5.4.1
  were re-recorded; on 4.9.0, `dec_to_zero`'s line is now 163, as on the other versions.
- **Gate:** quick gate on z3 5.4.1, **OK: all steps green in 440.3 s** (test 53/57 with
  `tail_calls.axs`; `no_internal` 285; `prove_mutants` 0 violations over 3,662).
- The v0.79 full gate ran locally (worktree at 6b444cf): **OK in 1529.6 s**, difftest 60,722
  cases with 0 mismatches, `hang_guard` 30.3 s.

## v0.80: explicit constraints on type parameters (ToDo P1-4 part 3)

Until v0.79 the only constraint was the implicit Comparable one, inferred from a `<` in the
body: the signature did not say what a type parameter must support.

- **Syntax.** `fn largest<T: Ord>(xs: List<T>) -> T`, `fn describe<T: Eq + Show, U>(...)`;
  core `(type-params (T Ord) (U Eq Show) V)`.
  - `Ord`: ordered `< <= > >=`; `Int`, `Float`, `U64`, `Str`; Rust `PartialOrd`.
  - `Eq` (`==`) and `Show` (`show`) hold for every type a parameter can stand for (function
    types cannot instantiate one), so they document intent.
  - An unknown name is `E_TYPE_SYNTAX`.
- **Rules.**
  - A parameter **with** declared constraints gets exactly those: comparing a `T: Eq` is
    `E_TYPE` ("declares only Eq; add the constraint: T: Ord").
  - A parameter **without** keeps the inferred constraint and gets the new warning
    `W_IMPLICIT_CONSTRAINT` ("declare it: fn f<T: Ord>"), the migration aid the ToDo asked for.
  - A declared `Ord` holds for callers from the start of the fixpoint inference and is enforced
    at every call site, even when the body does not compare: `constraint violated: 'keep'
    requires T: Ord, got Bool`.
- **Hashes.** Only an `Ord` the body does not already imply is hashed. Making an inferred
  constraint explicit is free: declaring `T: Ord` on the 9 ordering functions of
  `stdlib/lists.axs` changes none of `stdlib/main.axs`'s 43 hashes, and removes all 27
  `W_IMPLICIT_CONSTRAINT` warnings (9 per stdlib file). An unneeded declared `Ord` changes the
  hash (`declared_unused`: `#7130ce585cf2` vs `#1c9a32ca9e36` without it).
- **Must-check** `examples/constraints.axs`: 10 functions and 12 tests. They cover `Ord` at Int,
  Str, U64 and Float, sorting, `Eq + Show`, a declared-unused `Ord`, an ordered caller passing
  its `T` to an ordered callee, and a function value over a constrained `T`. Results:
  `axon.py test` 12/12, `cargo test` 12/12.
- **Must-not** `examples/constraint_bad/` (9 files, `// expect:` headers, run by
  `tools/check_must_not.py`): `Ord` with Bool, List and a sum type; an unknown constraint; `Eq`
  compared; `Eq` passed to `Ord`; an unused `Ord` violated; a malformed core parameter; `Show`
  compared.
  - The P1-4 must-not total is **49** (18 generic + 22 function + 9 constraint).
  - The must-check suites hold 58 accepted functions: `fn_values` 24, `constraints` 10,
    `generic_types` 15, `r7_flex` 9.
  - **Negative control:** without the declared-`Ord` seeding, `cb07_ord_unused_violated` is
    accepted (30/31); restored, 31/31.
- **Gate:** quick gate on z3 5.4.1, **OK: all steps green in 649.0 s** (with a full gate
  running in parallel).
  - test 52/56 (+`constraints.axs`); `no_internal` 280 commands.
  - `must_not` 31/31.
  - `prove_mutants`: 0 violations over 3,662 mutants. `adversarial`: 0 violations.
- G5: all hashes unchanged except the intended `stdlib` ones of v0.79 (declaring `T: Ord`
  changes none).

## v0.79: function types and values (ToDo P1-4 part 2)

Until v0.78 a lambda could only be the last argument of `map filter fold any all count position`,
so code that differed only in a function had to be written once per function.

- **Types.** `Fn(Int, Int) -> Int` (core `(Fn (Int Int) Int)`) in signatures, `let`
  annotations and lambda parameters. A function type is **pure**: function types carry no
  effects, so purity checking stays sound.
  - An effectful lambda or function used as a value is `E_EFFECT`.
  - A generic function used as a value is `E_TYPE` (wrap it in a lambda).
- **Values.**
  - Lambdas anywhere: `|x: Int| x + 1`, or `|x| ...` where a function type is expected (a
    parameter of type `Fn`, a `let` annotation, the return type, the list of a HOF builtin).
    Inside a generic call, the lambda's parameter types come from the other arguments
    (`map_tree(t, |v| v + 1)`).
  - Named pure functions as values: `apply(inc, 3)`.
  - Closures over immutable values: `adder(n)` returns `|x| x + n`.
  - Calls through a parameter or local: `f(x)`, plus the call of a computed value
    `curry_add(1)(2)(3)`, which lowers to a `let`.
  - The HOF builtins accept any function value of the right shape: `xs.map(inc)`.
- **Not yet**, each a clear `E_TYPE`:
  - comparing or showing functions;
  - functions in lists, options or declared types;
  - a function type instantiating a type parameter.
- **Backends.**
  - Interpreter: `Closure`/`FnRef` values and `Interp.apply`.
  - Rust: `Rc<dyn Fn(..) -> ..>`. A lambda is a `move` closure that clones the locals it
    captures; a function name coerces; generic bounds gain `'static`.
  - `uses()` counts a call head, so `f(x, g(f))` clones instead of moving `f`.
  - Hasher: a function used as a value hashes by the callee's content (renaming `inc` changes
    none of `fn_values.axs`'s 24 hashes). Untyped lambdas keep their pre-v0.79 hash form; typed
    ones include the parameter types.
  - The property tester and difftest skip functions taking function values ("tested through
    their callers"). The SMT backend answers `unbounded`.
- **Must-check suite** `examples/fn_values.axs`: 24 functions and 21 unit tests covering apply,
  twice, closures, compose, currying, typed lambdas in `if` branches, a contract calling the
  function parameter, every HOF builtin with a function value, generic `map_tree`, `fold_tree`
  and `map_list`, and a generic lambda capturing a value of the rigid type parameter.
  - `axon.py test` 21/21; `cargo test` 21/21.
  - `tools/difftest.py examples/fn_values.axs 50`: 364 cases, 0 mismatches (the functions
    without function types in their signatures).
- **Must-not-check suite** `examples/fn_bad/`: 22 files, each with `// expect: E_CODE` in its
  header, checked by the new `tools/check_must_not.py` (a gate step).
  - Cases: lambda arity, parameter and result type; effectful lambda and effectful function as
    values; generic function as a value; uninferable lambda; calling an Int; value-call arity,
    argument type and named arguments; comparing or showing functions; list of functions;
    `Fn` field; `List<Fn>` parameter; wrong returned lambda; wrong function value; HOF arity; a
    function instantiating a type parameter; malformed core `(Fn Int Int)`; lambda shadowing.
  - With the generic suite (18), **40 must-not cases**.
  - **Negative control:** with the lambda purity check removed, `fb04_effectful_lambda` fails
    (21/22); restored, 22/22.
- **stdlib rewrite** (`examples/stdlib/lists.axs`): `member`, `count` and `remove` each
  spelled out the same filtering recursion; `max` and `min` the same reduction. They are now
  one-liners over two generic higher-order functions, `keep_if(xs, p: Fn(T) -> Bool)` and
  `reduce(xs, f: Fn(T, T) -> T)`.
  - 5 hand-written recursions become 2: the module has 14 recursive functions instead of 17.
  - The code-line count is unchanged (76), because the old functions were one-liners already.
  - `stdlib/main.axs`: 27/27 tests (+3) in the interpreter and `cargo test`.
  - G5: the hashes of `lists.count`, `dedup` (calls `remove`), `max`, `member`, `min` and
    `remove` change, intended: 18 entries, because the three stdlib files each list the lists
    functions. The other 719 of v0.78's 737 hash entries are unchanged.
- **G8:** the full `axon.py test` JSON of every existing example is identical to v0.78's (timings
  normalized).
- **Gate:** quick gate on z3 5.4.1, **OK: all steps green in 473.0 s**.
  - test 51/55 (+`fn_values.axs`); `no_internal` 275 commands.
  - `must_not` 22/22; R10 exact.
  - `prove_mutants`: 0 violations over 3,662 mutants.
  - `adversarial`: 88 symbolic proofs, 0 violations.

  The full gate (difftest + `cargo test` of every example) runs in CI on this commit.

## v0.78: CI; R12–R17 done; a call's contract needs its arguments (F15); precise R10 lines

**CI** (`.github/workflows/ci.yml`, new):
- Every push and pull request runs the quick gate four times (z3 4.9.0, 4.13.4, 5.4.1 and no z3)
  and the full gate (difftest + `cargo test`).
- A nightly job runs the prover fuzzer with a date seed.
- `tools/ci_summary.py` renders each report into the run summary; the JSON is uploaded.

**F15 (critical, found while doing R14): a call's contract was assumed even where its
arguments fail.**
- `fn f(n: Int) -> Int ensures true { g(n + 1) }`, with `g` proved by `ensures result == x`, was
  **proved** on v0.70–v0.77. `f(9223372036854775807)` raises `E_OVERFLOW`. Assuming
  `r == n + 1 ∧ r ∈ i64` implies `n + 1` fits, so the call discharged its own argument's
  overflow check.
- Now a call assumes `guard ∧ args_ok ∧ requires(args) ⟹ ensures(args, r)`, where `args_ok` are
  the obligations of its arguments (`call_val`, and the new `self_call_val`).
- `prove_soundness.axs` gains `arg_ovf_call`, `arg_ovf_ens` and `count_up`:

  | case | v0.77 | v0.78 |
  |---|---|---|
  | `arg_ovf_call` | **proved** | refuted, `n = 9223372036854775807` |
  | `arg_ovf_ens` | **proved** | refuted, `n = 9223372036854775807` |
  | `count_up` | refuted | refuted |

  `count_up` (`n + 1` in a recursive argument) is refuted by v0.77's induction, but the first
  R14 draft, without the F15 fix, proved it.
- `smt_coverage.json` has 6 new constructs.

**R12 (z3 4.13.4).**
- The full gate on z3-solver 4.13.4.0 at v0.77 (58ff58d), run in a worktree:
  **OK: all steps green in 1499.5 s**.
  - test 49/53 (4 expected failures); fuzzer 0 violations.
  - Mutants: 0 violations over 3,236. Replay: 50/50.
  - difftest: 59,703 cases, 0 mismatches.
- `r10_snapshot.json` pins `4.9.0`, `4.13.4` and `5.4.1`. They differ only in `no_term_callee`
  (volatile) and in `dec_to_zero`'s line on 4.9.0 (another counterexample, another replay path).

**R13 (the prover must not hang).**
- Every gate command now has a timeout of about 5× its normal duration: 600 s for `axon.py`,
  1800 s for `tools/`, 1500 s for difftest.
  - `AXON_GATE_TIMEOUT_SCALE` multiplies all of them; CI uses 2.
  - The command runs in its own process group, so cargo dies with it. On Ctrl-C or SIGTERM the
    gate kills the running group too, so no orphan is left (checked: SIGTERM during the test
    step leaves no `axon.py` process).
  - A timeout fails the gate as `timeout: <command> did not finish within Ns`.
- `tools/check_hang.py` installs a fake z3 whose `check()` sleeps forever (a sitecustomize).
  Within 30.2 s the gate fails with `timeout: python3 axon.py prove
  examples/prove_soundness.axs did not finish within 30s`. The old `sh()` would have waited
  3,600 s per command. It is the full gate's `hang_guard` step.
- Optional per-function watchdog: `AXON_PROVE_WALL=N` proves each function in a forked child,
  killed after N s, giving `unbounded: solver did not return within Ns`.
  - With the fake z3 and N = 3: 3.3 s for the whole run.
  - Off by default. The overhead on `prove_modular.axs` is 0.61 s vs 0.51 s.

**R14 (guarded self-calls in induction).** Self-calls are handled in `call_val` while the step
case is translated (`SMT.induct`, `self_call_val`), in any expression position and any number per
path.
- The arguments' obligations and the recursive `requires` are guarded obligations.
- The induction hypothesis is assumed as `guard ∧ args_ok ∧ requires(args) ⟹ ensures(args, ih)`.
- `depth_and`, `depth_if` and `depth_or` (`prove_complete.axs`, 38 proved, 1 unbounded) were
  unbounded on v0.77 and are proved now.
  - In the examples, `n` and `k` are bounded by 100. Unbounded, the recursion depth `min(n, k)`
    hit the interpreter's 3,000 frames (`E_DEPTH`): the property tester spent ~60 s per function
    shrinking, and `prove_mutants` (no large thread stack) segfaulted. With both bounds, a mutant
    that drops one conjunct is still shallow.
  - `prove_mutants examples/prove_complete.axs`: 74 s (1,125 mutants), vs 67 s for v0.77
    (878 mutants).
- Must-not cases:
  - `depth_and_noterm`: unbounded ("not a structural decrease").
  - `depth_and_bad`, `depth_if_bad`: refuted at `n = 0`.
  - `depth_or_req`: refuted at `n = 1, k = 1`, where the recursive requires fails.
- The fuzzer template `self_call_and`: 0 violations against v0.77 (`AXON_ROOT` worktree, see the negative controls below). v0.77 was incomplete there, not unsound.

**R15:** `fails` is contextual.
- It is a keyword only between a test name and an error code: `module fails`, `fn fails(…)`,
  `let fails = …` and `test fails: …` parse (`examples/fails_ident.axs`: check, test, rust,
  `cargo test` 3/3).
- In core, `(test t (fails CODE e))` is an expected-failure test when CODE is a failure code or
  no user function is named `fails`; otherwise it is a call.
- An unknown code is still `E_FORM` (now from the surface parser, with its line).

**R16 and F16 (precise lines).**
- A `?`-variable first used as a list (`v.len()`) is now fixed as a list of a fresh variable.
  v0.77 rejected it: "expected a list, got ?". See `r7_flex.axs` `len_first`.
- A conflict names the fixed type and both lines: `it is used as Int at line 9 (…) and as a list
  (len …) at line 10 (…)`. `generic_bad/gb18` pins the message (18/18).
- The lines are right only because of **F16**: since v0.65, every surface diagnostic line was
  the function header. `_re_expr` rebuilt each expression list and lost its line mark, so R10's
  "surface line" was always the `fn` line. Now rewritten nodes inherit their line.
  `prove_soundness` results point at the failing `ensures` (e.g. `pick`: line 20, the `ensures`, not 19, the `fn` line) or
  body line, and every snapshot entry was re-recorded.
- New gate mode: `--r10-only [--update-r10]` (one `prove`, about 1.5 min).

**F17 (no-z3 mode).** `python3 tools/check_all.py --quick` without a usable z3 failed in v0.77:
- 4 R10 format failures: the hand-prover refutations had no obligation or line.
- `prove_complete.axs` was flagged: "1 proved".

Replayed refutations now carry obligation, error, path and line (`_replay_report`). The
completeness threshold is skipped without z3, with the reason recorded.

**F19:** a never-resolved `?` inside a resolved type is `()` in Rust (rustc could not infer `_`,
E0283); `subst_flex` also substitutes inside resolutions.

**R17 / F18 (fuzzer).**
- v0.77's generator discarded 58% of its functions (seed 5, 600 functions):
  - 139 unknown functions (`!=`, `u64`);
  - 131 unbound names (`True`, `False`, bare string literals);
  - 22 bodies `None`: `cond_loops_body` had no `return`, so the grammar never produced the R1
    `cond_loops` class;
  - argument-order and `with`-scope errors.
- Now: **0 invalid** at seeds 5, 7 and 42 (600 each), and `invalid_reasons` is reported.
- 1–3 helpers with exact, weaker, restating or no ensures are called in every Int position, in
  loop bodies and in loop conditions.
- New templates: `self_call_and` (R14) and `arg_overflow_call` (F15). Violations name their
  source.
- `--quick --seed 42`: 500 checked (was 210), 0 violations, 24.8 s.
- **Negative controls** (`--seed 7 --count 2000`, z3 5.4.1): 
  | target | violations | by source |
  |---|---|---|
  | v0.75 | **99** | `arg_overflow_call` 36, `if_call` 32, `guarded_call` 31 (both F1 shapes and F15) |
  | v0.77 | **36** | `arg_overflow_call` 36 (F15); `self_call_and` 0 |
  | v0.78 | **0** | 2,000 checked: 478 proved, 1,176 refuted, 346 unknown |

  Limitation: the grammar alone (random contracts) found none of these bugs; the named
  templates did.
- **0 violations over ≥ 20,000 checked functions:** `--seed 11 --count 10000`: 0 violations (2,336 proved, 5,999 refuted, 1,665 unknown, 0 invalid, 737 s); `--seed 12 --count 10000`: 0 violations (2,401 proved, 5,918 refuted, 1,681 unknown, 0 invalid, 700 s). Total: **20,000 checked functions**.

**Gate.**
- Quick gate on z3 5.4.1 (`python3 tools/check_all.py --quick`): **OK: all steps green in 450.4 s**.
  - test 50/54 (+`fails_ident.axs`); `no_internal` 270 commands.
  - R10 exact on 5.4.1 (68 entries); fuzzer 500 checked, 0 violations.
  - `prove_mutants`: 0 violations over 3,576 mutants. Replay: 56/56.
  - `adversarial`: 86 symbolic proofs cross-checked, 0 violations.
- Quick gate without a usable z3 (system Python, z3 4.8.12 treated as missing):
  **OK: all steps green in 194.0 s**.
- The full gate (difftest + `cargo test` + `hang_guard`) runs in CI on this commit. Locally, the
  full gate is green on 4.13.4 at v0.77 (above).
- G5: all 723 function hashes of v0.77 are unchanged (`axon.py hash` on every example, v0.77
  files with v0.77 code vs this tree). Added: `fails_ident.axs` (2 functions), `prove_complete`
  (3), `prove_soundness` (8), `r7_flex.len_first`.

## v0.77: the full gate on z3 4.9.0, the documented minimum (ToDo R12, part)

G15 says a version requirement must be established by running the gate and the fuzzer on the
versions it names. v0.76 had done that only for 5.4.1.

- **Full gate on z3-solver 4.9.0.0** (venv with `setuptools<70`, Python 3.12.3, rustc/cargo
  1.99.1, commit 63fd441 = v0.76), run with
  `PYTHONWARNINGS=ignore python3 tools/check_all.py --json --update-r10`:
  **OK: all steps green in 1202.9 s**.
  - test 49/53 (the 4 expected failures); `no_internal` 265 commands, 0 `E_INTERNAL`.
  - Fuzzer `--quick --seed 42`: 0 violations over 210 checked.
  - `prove_mutants`: 0 violations over 3,236 mutants. Replay: 49/49.
  - `adversarial`: 0 violations. difftest: 59,701 cases, 0 mismatches.
- **R10 snapshot:** `tools/r10_snapshot.json` now pins `4.9.0` and `5.4.1`. A fresh
  `prove examples/prove_soundness.axs` on 4.9.0 reproduces the pinned entry exactly, and the two
  entries are identical.
- **Correction to v0.76:** the note that `bad_loop2` is unbounded on 4.9.0 (49 refuted,
  12 unbounded) was a load artifact. It was measured while the full gate and two 25,000-function
  fuzzer runs shared the machine. Its reason, "no replayable counterexample found", is in the R10
  volatile class. On an idle machine, 4.9.0 refutes it like 5.4.1.
- **Still open (R12):** the gate on 4.13.x, the implementer's environment.

## v0.76: review of v0.67–v0.75 — call assumptions only where the call runs; the replay search works again (ToDo R.1)

A reviewer re-ran R1–R11 and attacked the new code; ToDo.md section **R.1** lists all 14 findings
(F1–F14), and the open tasks R12–R17. Fixed here:

- **F1 (critical): a false "proved" through a callee contract.** v0.70's `call_val` assumed the
  callee's `ensures` unconditionally, also behind `&&`/`||` short-circuit and in the untaken branch
  of a value-level `if`. A callee whose `ensures` restates its `requires` leaked that range into
  the caller and made the other branch vacuous. The assumption also discharged the callee's own
  `requires` obligation.
  - **The fix.** `SMT.guard` holds the conditions under which the current subterm is evaluated
    (each `&&`/`||` operand is translated under the earlier ones, each `if` branch under its
    condition). Every obligation becomes `guard ⟹ cond`. A call assumes
    `guard ∧ requires(args) ⟹ ensures(args, r)`; for a fresh `r` and a callee proved total and
    correct, that excludes no real state.
  - **The evidence:** `python3 axon.py prove examples/prove_soundness.axs`:

    | case | v0.75 | v0.76 |
    |---|---|---|
    | `guarded_call` (`if n >= -100 && n <= 100 && dom_id(n) == n { 0 } else { n }`, `ensures result >= 0`) | **proved** | refuted at `n = -101` |
    | `if_call_leak` (`let t = if … { dom_id(n) - n } else { n }; t`) | **proved** | refuted |
- **F2: the counterexample search was dead since v0.75.** `_replay_fails` returns `(ok, err)` since
  v0.75, but `_solve_refute` (twice) and the no-z3 path of `_smt_or_legacy` still tested it as a
  bool (a tuple is always truthy). The replay-and-block loop therefore accepted the first model,
  and the final `_certify` replay turned a spurious first model into `unknown`. Without z3, the
  hand-written provers' refutations were not replayed at all.
  - **Fixed** (`[0]`); `_z3_body` also no longer stops at the first `unknown` path.
  - Evidence (`prove examples/prove_soundness.axs`, z3 5.4.1): six cases were `unbounded:
    counterexample did not fail on replay` on v0.75 and are refuted on v0.76: `half_f`,
    `bad_float_neg`, `bad_float_cmp`, `bad_loop`, `bad_loop2`, and the new `then_call` (spurious
    models in the then-branch, the real counterexample in the else-branch).
  - Whole file: v0.75 6 proved (2 false), 41 refuted, 18 unbounded; v0.76 4 proved (the
    declared helpers), 50 refuted, 11 unbounded.
- **F3/F13: completeness.**
  - Guarded obligations make `xs.len() > 0 && xs[0] == 1` and calls in one `if` branch provable.
  - A function without `ensures` is now provable ("proved" = total under its requires), so its
    callers no longer "rely on unproved" (the R5 requirement).
  - `examples/prove_complete.axs` gains `first_is_one`, `head_or_zero`, `in_dom`,
    `guarded_in_dom`, `safe_div`, `div_by_seven`: 35 proved, 1 unbounded (`opt_unwrap`, as
    before). On v0.75: 30 proved, 6 unbounded. `first_is_one`, `head_or_zero` and
    `guarded_in_dom` fail through F3; `safe_div` ("no ensures") and `div_by_seven` (relies on it)
    fail through F13.
  - Must-not case `div_nonneg` (no `ensures`, `b` may be 0): v0.75 unbounded ("no ensures"),
    v0.76 refuted.
- **F4: the z3 minimum stays 4.9.0, now for the real reason.** v0.68/v0.69 justified it with
  `Int2BV`'s argument order, but 4.8.12 already has `(a, num_bits)`. The reviewer first lowered the
  minimum to 4.8.12 on the strength of the prove suites. The fuzzer then hung at 0% CPU inside
  `Solver.check()`.
  - The query is trivial: `a` in i64 range, is `a + 100` out of range?
    (`fn f(a: Int) -> Int ensures true { a + 100 }`).
  - On z3 4.8.12 it deadlocks even with a timeout set, and also outside Axon (a 6-line z3py
    script). It does not deadlock with bounds of 2³¹, or with `Then('simplify', 'smt')`.
  - The cause is z3's `scoped_timer` (Z3Prover/z3#5371, fixed in 4.8.14; #5990 and #6102, fixed
    in 4.9.0).
  - On z3-solver 4.9.0.0 the same query returns `unknown` after the timeout (sound). Axon reports
    `unbounded: solver timeout on an obligation`.
  - On z3 4.9.0 the suites match 5.4.1 except one case: `prove_complete` 35/1,
    `prove_modular` 18, `symbolic` 11, and `prove_soundness` 49 refuted, 12 unbounded, where
    `bad_loop2` is `no replayable counterexample found`. `add100` is unbounded (timeout) instead
    of refuted. The fuzzer finishes: `--seed 7 --count 400` 0 violations (28 s),
    `--quick --seed 42` 0 violations.
  - `Z3_MIN = (4, 9, 0)` with the reason in `axon_smt.py`, README and DESIGN.md §16.
  - Note: z3-solver 4.9.0 needs `setuptools<70` (`pkg_resources`) on Python 3.12; without it,
    `import z3` fails and Axon reports `z3 not installed`.
- **F5: R10 snapshot per z3 version.** `tools/r10_snapshot.json` is now
  `{"by_z3": {version: results}}`.
  - The live report is compared exactly when the running version has an entry. The format
    invariants (refuted → obligation and int line, unbounded → reason) are checked always.
  - `--update-r10` records the running version.
  - Timeout and "no replayable counterexample" outcomes are volatile and may flip under load;
    a flip to "proved" still fails the hard assertion.
  - The v0.75 entries (z3 4.13.3, recorded with F1/F2 present) were dropped. Pinned now:
    `5.4.1` (recorded with `--update-r10` and compared exactly on the next full run).
- **F6: gate gaps.**
  - New step `no_internal`: `check`, `render` and `rust` on every example; it fails on
    `E_INTERNAL`.
  - `test`/`prove` output (also of expected-failure files) is scanned for `E_INTERNAL`/`Traceback`.
  - `examples/modules_types/` is included.
  - `prove_no_z3` fails on any proof by smt/symbolic/inductive/ordered.
  - Per-file keys are paths relative to `examples/` (`stdlib/main.axs` vs
    `modules_types/main.axs`).
- **F7:** a constant overflow in a test (`fails E_OVERFLOW: 9223372036854775807 + 1`) made rustc
  reject the crate (deny-by-default `arithmetic_overflow`). The prelude now allows
  `arithmetic_overflow` and `unconditional_panic`.
- **F14 (found by this version's gate): `x / 0` named a different builtin in Rust.** The
  interpreter reports surface `/` by zero as `precondition of builtin 'fdiv' violated`, but the
  Rust backend compiled Int/U64 `/` to `ax_quot`/`ax_uquot`, whose panic says `'quot'` (G9).
  - This was pre-existing and never exercised. The new `div_nonneg` made difftest feed
    `b = 0`, and the full gate failed: `difftest: prove_soundness.axs`, 10 mismatches, 9 in
    `div_nonneg` and 1 in the old `rec_arg`, whose random inputs shifted.
  - Now `/` compiles to `ax_idiv`/`ax_udiv`, which panic with `'fdiv'`.
  - `examples/semantics.axs` gains `idiv_raw` and `udiv_raw` (domains keep the property tester
    away from 0; difftest ignores domains) and two `fails E_REQUIRES` tests (36/36 unit tests).
  - **Negative control:** `python3 tools/difftest.py examples/semantics.axs 50` with the old
    mapping gives 10 mismatches (`idiv_raw`, `udiv_raw`); with the fix, 0 mismatches over 1,215
    cases. `prove_soundness.axs`: 0 mismatches over 5,027 cases.
- **G5:** all 709 function hashes of v0.75 are unchanged (`axon.py hash` on every example, the
  v0.75 files with v0.76 code and v0.75 code). Added: 6 functions in `prove_complete.axs`, 6 in
  `prove_soundness.axs`, 2 in `semantics.axs`.
- **F9: the fuzzer could not find F1.** Its helper only had `ensures result == x`, and no
  template put a call under `&&` or in one `if` branch.
  - New templates `guarded_call` and `if_call`; the helper sometimes restates its `requires`.
  - **Negative control (G4)**, `AXON_ROOT=/tmp/r75/head python3 tools/prove_fuzz.py --seed 7
    --count 400` against v0.75 (z3 5.4.1):
    - v0.75's own generator: 0 violations (177 checked).
    - The new generator: **28 violations** (175 checked; e.g. `a = -101` through the guarded
      helper).
    - The same command on v0.76: **0 violations** (175 checked, 22 proved, 124 refuted,
      29 unknown).
  - **0 violations over ≥ 20,000 checked functions (R2):**
    - `python3 tools/prove_fuzz.py --seed 3 --count 25000`: 0 violations, 0 errors (10,302
      checked: 1,642 proved, 6,754 refuted, 1,906 unknown; 14,698 invalid; 877 s).
    - `--seed 4 --count 25000`: 0 violations, 0 errors (10,256 checked: 1,539 proved, 6,767
      refuted, 1,950 unknown; 14,744 invalid; 722 s).
    - Total: 20,558 checked, z3 5.4.1.
    - Also `--seed 1`/`--seed 2 --count 10000`: 0 violations (4,097 + 4,191 checked).
- **F8/F10:** the baseline is refreshed (with the environment block), and the ToDo summary's
  "10,000 fuzz cases" is corrected (v0.68 ran 20,000 generated / 8,193 checked).
- **Gate (z3 5.4.1, Python 3.12, `python3 tools/check_all.py --json --update-r10`):** **OK: all steps green in 1370.4 s**
  (`--baseline 15f6975`; the `environment.commit` field shows the parent because the run was on
  the uncommitted v0.76 tree; Python 3.12.3, rustc/cargo 1.99.1). Per step:
  - test 49/53 (expected failures: `binsearch_buggy.ax`, `buggy.ax`, `prove_soundness.axs`,
    `wrong_fails.axs`).
  - `no_internal`: 265 commands, 0 `E_INTERNAL`. `prove_no_z3`: clean.
  - R10: exact on 5.4.1. `smt_coverage`: 33 constructs.
  - Fuzzer `--quick --seed 42`: 0 violations over 210 checked.
  - `prove_mutants`: 0 violations over 3,236 mutants. Replay: 50/50.
  - `adversarial`: 80 symbolic proofs cross-checked, 0 violations.
  - `pyoracle`: 0 mismatches.
  - difftest: 50 files, 59,701 cases, 0 mismatches.
  - cargo test: 52 crates; only the expected-failure crates fail.
  - `modules_bad`/`generic_bad`: all cases as expected.

  The first full run (before F14) failed only on `difftest: prove_soundness.axs`.

  **Baseline diff vs v0.75:** test changes none.
  - Hash changes: only added functions (see G5).
  - Prove changes in `prove_complete`, `prove_soundness` and `semantics` (new functions; F1/F2/F3
    above).
  - Prove changes in `stbds` and `surface_more` (F13: requires-only functions are now analyzed):
    - `bucket` and `twice` are now **proved** (total).
    - `rotl`, `rotr`, `caesar` and `norm1` now name the unsupported construct instead of
      "no ensures".
- **Open (ToDo R.1, R12–R17):**
  - R12: the full gate on 4.9.0 and on 4.13.x, with pinned snapshots.
  - R13: a gate/prove watchdog against solver hangs.
  - R14: guarded self-calls in induction; `depth_and`, `depth_if` and `depth_or` are true but
    unbounded on v0.75 and v0.76.
  - R15: `fails` as a contextual keyword.
  - R16: the R7 message names the resolved type.
  - R17: the fuzzer has 59% invalid functions and calls only in templates.

## v0.75: `prove` reports what failed and what to do; the gate is reproducible (ToDo R10, R11)

- **R10 — every non-proved result names the problem and its fix.** A `refuted` entry now carries
  the failing obligation's description (the R1 `what`, e.g. `Int result fits in i64 (E_OVERFLOW)`,
  `get(xs, i): 0 <= i < len(xs)`, `ensures: …`), the replay's error code and path, the **surface
  line** (`node_line`; a fn item's line was recorded as its tparams list since v0.66 — fixed, and
  every sub-node now maps to its line), and a one-line fix hint from a table keyed on the
  obligation kind (division → `add requires d != 0`, `get` → bound the index, overflow → add
  bounds, unproved callee → prove `g` first, …). `unbounded` entries get a hint from the reason.
  The format is **pinned**: `tools/r10_snapshot.json` snapshots all 57 non-proved results of
  `prove_soundness.axs` (43 with a named obligation), and the gate fails on any drift.
- **R11 — the gate records its environment and degrades gracefully.** The gate JSON (and hence
  `check_all.baseline.json`) records python/z3/rustc/cargo versions and the commit; `--quick`
  (skips difftest and cargo, ~3 minutes) is documented for every commit and the full run for every
  version. With `cargo` absent from PATH the difftest and cargo steps are **skipped with a
  message, never failed**: the full gate with cargo hidden reports `cargo_available: false,
  skipped: "cargo is not in PATH"` and everything else green in 223.6 s.
- **Regression checks:** full quick gate green in 254.2 s (with the R10 snapshot step); the
  fuzzer, mutants, replay and adversarial steps unchanged.

## v0.74: R9 — work order and documentation drift

CHANGELOG v0.64 gains the G5 correction note (the `binsearch_recursive.ax` entry did not list the
8 changed hashes: `is-sorted-from` gained `requires (<= i (len xs))` and its 7 transitive callers
changed with it). DESIGN.md §16 was already current after the R3/R4 work (i64 overflow obligations,
non-NaN as obligations, the z3 requirement and the without-z3 behaviour). ToDo.md follows G11.

## v0.73: expected-failure tests — the error cases are now tests, not just difftest fodder (ToDo R8)

An Axon test could only assert a `Bool`, so "this call must raise `E_OVERFLOW`" could not be
written — all 22 unit tests in `semantics.axs` only tested in-range values, and all 22 passed on
v0.63, which had no overflow checks at all. Now:

- **Syntax.** Surface `test name fails E_OVERFLOW: expr` (and the block form); core
  `(test name (fails E_OVERFLOW expr))`. Allowed codes: `E_OVERFLOW`, `E_REQUIRES`, `E_ENSURES`,
  `E_INVARIANT`, `E_DECREASES` and `fail`; anything else is `E_FORM` at load.
- **Semantics.** A `fails` test passes iff evaluating `expr` raises **exactly** that code
  (`fail` matches the `AxFail` payload). Otherwise it reports the actual outcome — a value, or a
  different code, with the error's message. The checker type-checks the expression normally and
  allows any type. Tests stay outside function hashes.
- **Rust.** `#[test] #[should_panic(expected = "…")]` where the substring comes from one table
  (`E_OVERFLOW` → "overflow", `E_REQUIRES` → "precondition", `E_ENSURES` → "postcondition",
  `E_INVARIANT` → "invariant", `E_DECREASES` → "decrease"), so the compiled tests check the same
  contract as the interpreter; `fails fail` asserts `.is_err()`.
- **Proofs.** `semantics.axs` gains 12 expected-failure tests — `+ - *` (incl. a `fold`), unary
  minus, `abs`, `shl`, `quot`/`rem` of −2⁶³ by −1, `sum`, and a builtin-precondition (`E_REQUIRES`)
  — all pass in `axon.py test` (34/34) **and** `cargo test` (34/34). **Negative control:** with the
  interpreter's `+` overflow check temporarily removed, the `+` tests fail (32/34) and a
  counterexample appears in `sum_checked`; restored, 34/34. `examples/wrong_fails.axs` pins the
  wrong-code behavior: the gate asserts it fails with `expected E_ENSURES, got a value (no error)`.
  Full quick gate green in 234.6 s.

## v0.72: `?` is one unknown type per binding, not a wildcard — and Rust never crashes on it (ToDo R7)

In `let r = Err(n)` the value has type `Result<?, Int>`, and the checker treated `?` as "anything"
at *each* use: the `Ok` payload could be an `Int` in one `match` and a list in the next. The
interpreter never ran that branch, but `axon.py rust` crashed with `E_INTERNAL` (G12).

- **Flexible inference variables.** A `let` binding whose type contains `?` now replaces each `?`
  with a fresh variable owned by the current function. The first use fixes it (both sides of
  `want` participate); a conflicting later use is `E_TYPE` naming **both locations**
  ("this use expects (List Int), the use at fn:… fixed it as Int"), with a fix suggesting an
  explicit annotation. `join` treats an unresolved variable as pick-the-concrete-side, so `if`
  branches, `push`, `Some`/`None` and generic calls with unconstrained type arguments all resolve
  through later uses instead of crashing on a `None` type.
- **The Rust backend never sees the raw `?`.** The checker records each function's resolved
  let-types (`mod.infer_lets`), and the emitter uses them unconditionally for those bindings —
  including a generic call whose result the emitter itself left as an uninstantiated `Var`. An
  inference variable still unresolved at the end of the function stays `?` and compiles as `_`
  (`rty`), never an `E_INTERNAL`.
- **Proofs.** The reproducer is permanent as `examples/generic_bad/gb17_infer_conflict.axs`
  (**E_TYPE**, `tools/check_generic_bad.py` now 17/17). Five accepted programs — an `Err` payload
  fixed by a match, an empty list fixed by a later `push`, an `Option<?>` fixed by a match, an
  empty list fixed by a later element read, and an unconstrained generic argument fixed by a
  match — live in `examples/r7_flex.axs`: 6/8 property-tested, checks clean, transpiles, and
  `cargo test` passes. Full quick gate green in 212.3 s.

## v0.71: imported types load; constructors no longer clash across modules (ToDo R6)

`load_types` checked the *first* character of the type name, so a qualified `lists.Point` failed
with E_FORM "type Name must be capitalized"; and constructors were one global registry, so two
modules both declaring `Circle` clashed with E_DUPLICATE. Now:

- **Types and constructors register qualified.** `load_types` capitalizes-checks the *last* dotted
  component, and the loader prefixes a module's own constructor names in its declarations, calls
  and match patterns — inside the declaring module a type/constructor is used unqualified, from an
  importing module as `mod.Type` / `mod.Ctor(...)` / `mod.Ctor(x) => ...`. The surface accepts
  dotted ctor names in patterns and nullary dotted ctors (`json_types.JNull`). Values *print* the
  unqualified constructor name (matching Rust's `AxShow`, the variant name inside its `pub mod`).
- **Content-hashed constructors.** The Hasher now hashes a constructor as its type's *content*
  hash plus the constructor's index — computed per type from the local ctor names, field names and
  field types with type parameters positional and referenced types by their own content hash
  (fixpoint for mutual recursion), never by the module the type lives in. Moving a type between
  modules changes **no** function hash: `huffman.axs` and `json.axs` were split so their types live
  in `huffman_types.axs` / `json_types.axs` — both hash diffs are **empty** (verified against the
  single-file layout with the same Hasher).
- **Proofs.** The two R6 reproducers are permanent: `examples/modules_types/ut.axs` (uses `t1.Pt`
  in params, calls, field access, patterns and a unit test — 4/4 property-tested) and
  `examples/modules_types/main.axs` (uses *both* `a.Circle` and `b.Circle` in one module — 3/3,
  difftest 0 mismatches, Rust `cargo test` passes). `examples/modules_bad/` gains four negative
  cases (unknown imported type E_TYPE_SYNTAX, unqualified ctor E_UNBOUND, non-exhaustive match on
  an imported type E_NONEXHAUSTIVE, unqualified pattern E_TYPE); `tools/check_modules_bad.py`
  runs the checker too and reports **8/8**. `tools/pyoracle.py` now loads `.axs` examples through
  the import-resolving path and builds qualified ctors: 0 mismatches over 2,700 cases.
- **Regression checks:** full quick gate green in 225.9 s; `tools/prove_mutants.py` 0 violations;
  json difftest 0 mismatches after the split.

## v0.70: modular calls in the SMT backend (ToDo R5)

P0-1 required "calls are modular: at a call site, prove the callee's `requires`, then assume its
`ensures`" — v0.63 never implemented it, so any call to another function made `prove` answer
unknown and only leaf functions could be proved. Now the SMT backend translates a call `g(a₁, …, aₙ)`
to a proved, pure, non-generic callee as: the translated arguments (their obligations verified),
the callee's `requires[params := args]` as obligations, and a fresh constant of the callee's return
sort with the callee's `ensures` (plus i64 bounds for an Int result) as assumptions — threaded
through every path, loop clause, and induction step.

- **Soundness (the dependency order).** `prove` proves callees before callers (reverse topological
  order of the call graph); a caller may assume a callee's contract only if the callee is proved —
  otherwise it reports `unknown` with `relies on unproved g`. A call-graph cycle of length > 1
  (mutual recursion) stays unknown; self-recursion keeps the structural-induction rule; a callee
  without `ensures` contributes only its `requires`; a generic callee stays unknown, so its callers
  do too.
- **Proofs.** `examples/prove_modular.axs` (+ the imported `examples/prove_modular_util.axs`):
  **18/18 proved** — 13 callers proved through callee contracts (sum2/sum3, clamp via max2/min2,
  double_add, len_sum, joined, is_not_succ, …), including three **cross-module** callers
  (`inc_twice`, `twice_double`, `abs_is_nonneg` via `prove_modular_util`). Five new must-not-prove
  cases in `prove_soundness.axs` (R5a–e): a call violating the callee's `requires` (refuted,
  replayed), a wrong callee contract (callee refuted, caller unproved), an unproved callee
  (caller unknown), a caller relying on a property the callee does not promise (refuted), mutual
  recursion (unknown) — all never proved. The suite now declares its correctly-proved *helpers* in
  a header line that the gate and `tools/adversarial.py` honor.
- **Fuzzer extended with calls** (the R2 promise): 30% of generated modules contain a helper `g`
  with a true contract that `f` sometimes calls; the fuzzer proves `g` first and passes it as the
  proved set. `--quick --seed 42`: 0 violations, 0 errors (28 proved through the helper contract).
- **Regression checks:** `prove_complete.axs` still 29 proved; `prove_soundness.axs` 0 proved
  non-helpers (2 declared helpers proved); `tools/prove_mutants.py` 0 violations over 2,952
  mutants (604 refutable); full quick gate green in 238.6 s.

## v0.69: `prove` never crashes because of z3, and never falsely proves without it (ToDo R3, R4)

Without z3, `prove` crashed with `E_INTERNAL` on 28 example files, and with z3 4.8.12 (Ubuntu's
`apt install python3-z3`) it crashed on `z3.Abs`; meanwhile the fallback path let the hand-written
provers report "proved" for unbounded Ints (they predate v0.64's i64 semantics). Both are gone.

- **R3 — robust import and version handling.** The `I64_LO, I64_HI = z3.IntVal(...), z3.IntVal(...)
  if z3 else ...` precedence bug is fixed (the conditional bound only the second element, so
  `IntVal` ran on `None` without z3); `z3.Abs` (absent on 4.8.12, used 3×) is replaced by a local
  `_abs(x) = If(x >= 0, x, -x)`; the version is read at import and anything below 4.9.0 is treated
  as missing with reason `z3 X.Y.Z too old (need >= 4.9.0)`; `AXON_NO_Z3=1` simulates a missing
  z3; and `_smt_or_legacy` wraps the SMT call so a crash is an honest `unknown` with
  `internal: smt error: <type>: <message>` (the gate fails on `internal:` reasons — R1).
- **R4 — without z3, nothing proves falsely.** The hand-written `symbolic`/`inductive`/`ordered`
  provers may now only *refute*, and only with a counterexample confirmed by the interpreter
  replay; with z3 present they are the same refutation cross-check. Without z3, `prove` reports
  `unbounded` with the z3 reason for every function without a `(domain ...)` — only the bounded
  exhaustive `(domain ...)` prover may say "proved". Proofs: `AXON_NO_Z3=1 python3 axon.py prove
  examples/symbolic.axs` → **0 proved**; `tools/adversarial.py` reports 0 symbolic proofs;
  `prove_complete.axs` keeps 29 proved with z3 and 1 (the bounded-domain function) without.
- **Gate.** New step `prove_no_z3`: `AXON_NO_Z3=1` prove on every example — no `internal:` reasons
  and no `smt`-marked "proved" with z3 disabled. The gate report also records the environment
  (python, z3 version, commit, rustc/cargo) — the R11 reproducibility groundwork.
- Docs: README install section and DESIGN.md §16 corrected (`Int` as i64 with overflow
  obligations, non-NaN as obligations, the z3 requirement and the without-z3 behaviour). Scope
  note: the gate runs on z3 4.13.3 here; 4.8.12 is handled by the version guard rather than by a
  second gate run.

## v0.68: the prover fuzzer (ToDo R2)

The must-not-prove suite was written by hand and missed six constructs. `tools/prove_fuzz.py`
generates small random functions over the SMT fragment (Int/List<Int>/Str/Float/U64 parameters,
`let`/`if`, every partial operation, loops with `invariant`/`decreases` and `with` bindings,
structural recursion with extra arguments, and six verbatim R1 attack templates), runs the SMT
`prove` and the property tester on each, and reports a **violation** = "proved" plus a
property-test counterexample. Counterexamples with code `E_DEPTH` are excluded (the interpreter's
3000-frame stack limit is a resource bound outside the semantics; compiled Rust recurses deeper).

- **Negative control (G4).** Against v0.66 (`git worktree`, `AXON_ROOT=/tmp/v066 python3
  tools/prove_fuzz.py --seed 42 --count 5000`): **622 violations** (1,025 falsely proved
  functions); the first 20 cover **4 of the 6 R1 classes** — `with_div` (7), `let_before_loop`
  (8), `cond_loops` (4), `rec_arg` (1). Against v0.68 at the same seed: **0 violations, 0 errors**
  (2,065 checked, 347 proved, 1,334 refuted, 384 unknown).
- **0 violations over ≥ 20,000 functions** on the committed code:
  `python3 tools/prove_fuzz.py --seed 42 --count 20000` → **0 violations, 0 errors** (8,193
  checked, 1,319 proved, 5,255 refuted, 1,619 unknown, 11,807 invalid, 298 s).
- **The fuzzer already earned its keep**: it found two real v0.66 bugs that the gate never
  exercised — `z3.Int2BV`'s argument order changed in z3py ≥ 4.9 (`(a, num_bits)`), and U64
  literals translated as `Int` because `U64` subclasses `int` and `val`'s dispatch checked
  `isinstance(e, int)` first. Both fixed in `axon_smt.py` (a signature-sniffing `_int2bv`
  helper and the dispatch order).
- **Gate step:** `tools/check_all.py` runs the fuzzer at `--quick --seed 42` (500 functions) and
  fails on any violation.

## v0.67: the SMT backend may no longer report a false "proved" (ToDo R1)

A reviewer found **six ways** the SMT backend reported "proved" for wrong contracts (`axon.py test`
and `tools/adversarial.py` refute every one; the reproducer was
`examples/review_v066/smt_false_proofs.axs`, now deleted after merging its cases into
`examples/prove_soundness.axs`): obligations created but never verified — recursive-call arguments
other than the decreasing one, loop `with` bindings, `let` bindings before a loop, path conditions
of branches ending in a loop, list-of-Float equality (Python element equality vs Z3 structural
equality), and string literals above SMT-LIB's 0x2FFFF character range. All of it was one bug class:
`axon_smt.py` appended an obligation and nothing discharged it.

- **Obligation accounting makes the class impossible.** `SMT.obligation(cond, what)` registers
  every precondition (`what` names the construct, e.g. `"fdiv: divisor != 0"`); `_verify` marks an
  obligation discharged only when it is proved; and if a function comes out "proved" with an
  undischarged obligation, the result is `unknown` with reason `internal: unverified obligation:
  <what>`. The gate **fails on any `internal:` reason** (`tools/check_all.py` now scans every
  prove result), so a future "forgot to verify" is a red gate, never a shipped false proof.
- **The six sites are fixed**, each with its must-not-prove case: every recursive-call argument is
  translated once and its obligations verified under the step path; `with`/`let`-before-loop
  obligations are verified in order; path-condition obligations are verified under their *prefix*
  (never under the condition itself — circular); `==` on `List<Float>` and string literals with a
  code point ≥ 0x20000 answer `unknown`; the obligations of the loop state at V' are verified
  instead of deleted; evaluating an `ensures`/`invariant` can raise, so those translations carry
  obligations too (three more instances of the same class, found by the accounting itself).
- **`python3 axon.py prove examples/prove_soundness.axs` → 0 proved, 42 refuted, 7 unbounded**
  (the merged reproducer cases refute with replayed counterexamples or answer unknown);
  `examples/prove_complete.axs` still **29 proved**; `tools/prove_mutants.py` 0 violations over
  1,721 mutants.
- **Coverage table (G13):** `tools/smt_coverage.json` maps every construct the SMT translates to a
  must-not-prove case; the gate fails if a named case is missing or proved.
- **Negative control (G4):** with the `with`-verification deliberately removed, `with_div` reports
  `unknown` with `internal: unverified obligation: …` (never "proved") and the gate fails with
  `FAIL (1): prove internal: prove_soundness.axs:with_div: internal: unverified obligation: Int
  result fits in i64 (E_OVERFLOW)`; with the fix restored the gate is green. Both outputs quoted
  above; the temporary patch was exactly: drop the `_verify(smt, pos, smt.obl[obl_with:], ...)`
  call in `_z3_loop`.
- Scope note: R2 (the prover fuzzer), R3–R5 and R6–R11 of the review are still open and follow in
  order.

## v0.66: generic sum types (ToDo P1-4, part 1 of 3)

Sum types and records could not take type parameters (only the built-in `Option`), so a tree or a
result type had to be rewritten per element type. Now `type Tree<T> = Leaf | Node(left: Tree<T>,
value: T, right: Tree<T>)`, `type Result<T, E> = Ok(value: T) | Err(error: E)` and generic records
(`type Box<T> { value: T }`) work end-to-end: the checker, interpreter, property tester, hasher,
renderer and the Rust backend (generic `enum`s). Function types/values and explicit constraints
are the remaining P1-4 parts (v0.67/v0.68).

- **Syntax.** Surface `type Name<T, ...> = ...` / `type Name<T> { field: T }`; core
  `(type Name (type-params T ...) (Ctor (field Type)...)...)`. Type application everywhere:
  `Tree<Int>`, `Result<Str, Int>`, `List<Tree<Int>>` (surface `<...>` becomes `(Name args...)`).
  A bare generic name (`Tree`) or a wrong argument count is `E_TYPE_SYNTAX`.
- **Typing.** Constructor type arguments are inferred the same way function type arguments are
  (fresh renames, unification, unbound → `?`): `Ok(3)` types as `Result<Int, ?>`, and a
  constructor call is checked against its context. The rigid-parameter rule carries over:
  `match r { Ok(v) => v, Err(e) => 0 }` on `Result<T, Str>` is `E_TYPE` — a caller-chosen `T`
  cannot become `Int`. `match` exhaustiveness still enforced; field access still restricted to
  records, with the type arguments substituted into the field types.
- **Values and hashing.** Values stay as before (a constructor name plus fields), so property
  testing generates `Tree<Int>` values by substituting the arguments into the field types.
  Hashing is position-based (v0.58): renaming a type parameter of a generic type changes no
  function hash — verified by `tools/check_generic_bad.py`, which renames `T→X, E→Y` in
  `examples/generic_types.axs` and asserts every hash is unchanged.
- **Rust.** Generic `enum`s with per-parameter `Clone + PartialEq + Debug + AxShow` bounds;
  type-parameter fields are stored as `Rc<T>` (a type parameter may be instantiated with a
  recursive type). Rust's `Result` is aliased to `AxResult` in generated code, so a user type
  named `Result` (as in the ToDo) compiles. difftest emits turbofish on generic constructors and
  functions.
- **Proofs.** `examples/generic_types.axs`: 15 functions (trees, a Rust-style `Result`, a generic
  record, generics-over-generics), 12 unit tests passing in the interpreter and compiled
  (`cargo test` 12/12); `tools/difftest.py examples/generic_types.axs 30` → ok, 450 cases,
  0 mismatches. The must-not suite `examples/generic_bad/` (16 one-case files: bare generic
  name, wrong arity, wrong/nested type arguments, non-exhaustive match, ctor arity, wrong ctor,
  rigid parameter as a concrete type, rigid argument, missing field, field on a sum, duplicate /
  clashing type parameters, non-type argument, wrong record field type) passes 16/16 via
  `tools/check_generic_bad.py`, now a gate step.
- **Limitation (documented in the example).** The interpreter and checker accept calls whose
  type arguments are left unconstrained (`swap<E>(Ok(3))` — `E` appears only in the input's
  generic argument); transpiled Rust cannot infer those, so such calls need a concrete context.
- **Full gate** (`python3 tools/check_all.py`, on the committed code): **all steps green in 537.3s** —
  test 39/42 (3 expected failures), prove_complete 29 proved, adversarial 47/0, pyoracle 0
  mismatches, prove_mutants 0 violations over 1721 mutants, replay 38/38, difftest 39 files /
  55,832 cases / 0 mismatches, cargo test 41 crates, modules_bad 4/4, generic_bad 16/16.

## v0.65: modules and imports (ToDo P1-3)

A file was one module and there was no import: real software could be rewritten in Axon only as
isolated components. Now `import mod` (surface) / `(import mod)` (core) resolves relative to the
importing file (then the working directory), imported names are used qualified (`mod.f`), `pub`
marks a function importable, and **every command works on the module graph** — `check`, `test`,
`prove`, `mutate`, `verify`, `context`, `impact`, `hash`, `render`, `rust` (one crate, one Rust
`mod` per Axon module).

- **Loading.** `axon.py` commands load `FILE` plus its transitive imports, merged into one module
  namespace: an imported module's functions/types register under `prefix.name`, the root module's
  stay unprefixed; each module's bodies are rewritten so its own references gain its prefix, and
  qualified references `X.f` are validated (imported? `pub`?). Modules are memoized by absolute
  path, so a diamond import loads once. Errors: `E_IMPORT_CYCLE` (with the cycle path),
  `E_IMPORT` (missing module, with the lookup paths tried), `E_DUPLICATE` (an import name clashing
  with a local function or type), `E_PRIVATE` (a non-`pub` cross-module reference). Types and
  constructors are importable; constructors stay global (already unique per type).
- **Content hashing is module-independent.** A call canonicalizes to the callee's *hash*, so moving
  a function to another module cannot change its hash — proven below with the stdlib split.
- **The stdlib split** (`examples/stdlib.axs` → `examples/stdlib/{lists,strings,numbers,main}.axs`):
  all 40 functions moved unchanged, the 24 unit tests now call them qualified, plus one new
  cross-module function (`numbers.sum_list` uses `lists.max2`). Proof:
  `python3 axon.py test examples/stdlib/main.axs` → 24/24 tests passed; hashing the old file and
  the new graph gives **40/40 identical hashes (empty diff)** for the moved functions.
- **Negative suite** `examples/modules_bad/` (cycle, missing module, name clash, private access)
  with `tools/check_modules_bad.py`, a gate step: **4/4 cases produce their expected error code**.
- **Cross-module impact:** `python3 axon.py impact examples/stdlib/main.axs lists.max2` lists
  `numbers.sum_list` — a dependent of a function in module `lists` that lives in module `numbers`.
- **Compiled form:** the transpiled crate has `pub mod lists/strings/numbers`, cargo test passes
  **24/24**, and `python3 tools/difftest.py examples/stdlib/main.axs 50` reports **ok, 2072 cases,
  0 mismatches** (difftest now emits module-qualified call sites in its harness).
- **Full gate** (`python3 tools/check_all.py`, on the committed code): **all steps green in 544.6s** —
  test 38/41 (3 expected failures), prove_complete 29 proved, adversarial 47/0, pyoracle 0
  mismatches, prove_mutants 0 violations over 1721 mutants, replay 38/38, difftest 38 files /
  55,082 cases / 0 mismatches, cargo test 40 crates (binsearch_buggy fails by design).
- Scope notes / limitations: one module per file (unchanged — a file may not declare two modules);
  the qualified-name scheme was chosen over explicit import lists; `pub` is per-function (types are
  always importable); `context` line numbers for imported modules are best-effort — the surface
  line map is per-file and only the last translated file's nodes are annotated.

## v0.64: one semantics — the interpreter and compiled Rust mean the same thing (ToDo P0-2)

> **Correction (v0.73, ToDo R9/G5):** this entry's hash list is incomplete. In
> `examples/binsearch_recursive.ax`, `is-sorted-from` gained `requires (<= i (len xs))`, and its
> seven transitive callers changed hashes with it (8 changed hashes in that file, not the 1 the
> list implies). The entry's omission is documented here rather than rewritten, per G5.

`Int` was unbounded in the interpreter and `i64` in Rust, so verified code could behave differently
in production: `stdlib.factorial` returned a huge number in the interpreter but panicked in Rust,
and `tools/difftest.py` had to count Rust overflow panics separately (`i64_overflow`). Now **`Int`
is 64-bit signed in both backends**: every overflowing operation raises the new `E_OVERFLOW` with
the exact panic text of compiled Rust, and difftest compares **outcomes** (values *and* errors)
message-for-message.

- **Interpreter `E_OVERFLOW` checks** on every Int result: `+ - *` (each reduction step, like Rust's
  left fold), unary `-` and `abs` (`attempt to negate with overflow`), `shl` (`attempt to shift left
  with overflow`), `quot`/`div` of −2^63 by −1 (`attempt to divide with overflow`), `rem`/`mod` of
  −2^63 by −1 (`attempt to calculate the remainder with overflow` — the outcome comparison found
  Rust's `%` panics there while the old interpreter returned 0), and `sum`. Integer literals outside
  i64 are a load-time error in both backends; `div`/`mod` are floor, `quot`/`rem`/surface `/`/`%`
  truncate, with no overflowing intermediate (Rust's `ax_mod` = `a - b*ax_div(a,b)` overflowed for
  `a = i64::MIN, b = 3`; rewritten as a remainder adjustment). The SMT backend models all of this
  exactly.
- **Builtin preconditions coincide message-for-message:** `ax_oob`/`ax_slice`/`ax_range` dropped
  their extra `(index …, len …)` detail; string indexing (`s[i]`) and string `slice` panic with the
  same `get`/`slice` text as the interpreter.
- **`tools/difftest.py` compares outcomes:** a body error must equal the Rust panic text exactly
  (contract-evaluation errors are interpreter-only and skipped — compiled code checks contracts in
  debug builds only); the `i64_overflow` category is gone. The gate runs it at 50 cases per function.
- **Boundary values in the generators:** Int ±(2^63−1)/−2^63, Float NaN/±inf/−0.0/subnormals/±1e308,
  U64 0/2^63/2^64−1, strings with `\r` `\x1d` `\u2028`. Fallout fixed with honest `requires`/`domain`
  (nothing hidden): `abs`/`neg`/`sum`/`double`/`inc`/`add3`/`lcm`/`factorial`(n≤20)/`sum_range`/
  `collatz_steps` bounds across basics, purity, strings, v06, symbolic, toolkit, stdlib, surface,
  surface_more, control_flow, huffman, sha256 (`bytes` 0..255), checksum (`adler32` bytes 0..255),
  math_stats (`sqrt` finite, `stddev` via `variance(xs) < 1e308`), binsearch (`big-sum` n≤10^6),
  prove_complete and prove_soundness suites.
- **`examples/semantics.axs`**: one function per divergence class (the four historical ones plus an
  overflow case for every Int operation), 22 unit tests, passing under both `axon.py test` and
  `cargo test`. The overflow functions use `(domain ...)` instead of `requires`, so the property
  tester stays green while difftest feeds ±2^63 straight into them.
- **SPEC.md §4.5** — a semantics table: every builtin × {interpreter, Rust} → result or error.
  `_domain_bounds` now *counts* a domain before materializing it (a ±10^9 domain used to allocate
  ~56 GB and take the machine down).
- **Difftest, 50 cases per function, every transpilable example: 0 mismatches, including error
  outcomes** (e.g. semantics.axs compares 204 error outcomes alone). The sweep caught and fixed
  real divergences (rem/mod of −2^63 by −1; `get`/`slice` message text on strings).
- **The mutation audit caught the SMT out too:** with the boundary generators, `tools/prove_mutants.py`
  (now 1,721 mutants, 388 refutable, **0 violations**) found that the SMT proved overflowing and
  NaN-failing contracts — `prove` would have said "proved" for functions the interpreter rejects.
  Fixed: every Int op in the SMT now emits an `E_OVERFLOW` obligation (i64 bounds, `-2^63` cases,
  with `Int`-parameter and `2^62`-list-length assumptions), and Float equality now models IEEE NaN
  (`NaN == NaN` is false in the interpreter even for two evaluations of the same expression), with
  non-NaN Float inputs as an *obligation* the contract must imply. Along the way: `len(slice …)` is
  translated as `j - i` (z3 was grinding on the sequence theory), `sum_loop` gained an
  `invariant 0 <= i`, and `_shrink` no longer swallows the timeout (`_Slow`) — the one-shot alarm
  was consumed by the first case and a slow shrink candidate hung the whole mutation audit.

## v0.63: the SMT backend (ToDo P0-1 complete)

`prove` now has a second, *trusted* way to prove unbounded contracts: an SMT backend
(`axon_smt.py`, the optional `z3-solver` package; a missing package yields `unknown`, never a
crash). Contracts without a `(domain ...)` are decided by Z3; the hand-written symbolic provers
remain only as a cross-check and may never be the only reason for "proved" (G6). DESIGN.md §16
describes the trusted core and what is out of scope.

- **Fragment:** `Int` (mathematical integers), `Bool`, `Str`, `List<Int>` (Z3 sequences), `U64`
  (bit-vectors, wrapping), `Float` (IEEE-754 doubles; proofs assume non-NaN inputs, and -0.0 == +0.0
  matches Python). Every partial operation is an obligation: `get`/`xs[i]`, `slice`, `pop`,
  `quot`/`rem` (truncating) and `div`/`mod` (floor) with the exact Axon semantics, `fdiv` (`/`),
  `to_float` (exact `|n| < 2**1024` overflow bound), `to_int` (U64 ≤ 2^63-1).
- **Recursion:** structural induction with the contract as the hypothesis — `len(xs) == 0` base with
  `slice(xs, 1, len(xs))` steps, or `n == 0` with `n - 1` (and an `n >= 1` termination proof); one
  self-call per step path. Anything else is `unknown`.
- **Loops:** `invariant`/`decreases` clauses — initiation, preservation, termination and exit, each
  checked universally over an arbitrary iteration state. Loops without invariants can be refuted
  but not proved.
- **Every "refuted" carries a certified counterexample:** the solver model is replayed in the
  interpreter and must actually fail; otherwise the assignment is blocked and the solver re-asked
  (with a minimizing last resort). If no replayable counterexample is found, the result is honestly
  downgraded to `unknown`. `tools/replay_refutations.py` now replays **39/39 (100%)**.
- **Must-not-prove suite** (`examples/prove_soundness.axs`, now 42 wrong contracts, incl. a wrong
  loop invariant and Float/U64/generic cases): `prove` → **0 proved** (39 refuted, 3 honest
  `unknown`: ADT `match`, a call to another function, non-termination); `test` finds a
  counterexample for every one of the 42.
- **Completeness suite** (`examples/prove_complete.axs`, 30 true contracts): **29 proved**
  (was 21) — `sum_loop` and `count_loop` now carry their invariants, `count_ones_rec`,
  `u64_xor_twice` and `float_neg_twice` are proved; the old `float_avg` was replaced by
  `float_scale_roundtrip` (a midpoint `(a + b) / 2.0` is provably *not* always in `[a, b]` in
  binary64: `a = b = MAX_DOUBLE` overflows to `inf` — the SMT backend refutes exactly this).
- The adversarial oracle cross-checks the SMT proofs too (45 proofs, 0 violations); the mutation
  audit stays at 0 violations over 1,300 mutants.
- Cost: `prove` over all 37 examples takes ~3 s (vs ~2.8 s hand-written-only), i.e. the trusted
  backend is essentially free at this scale.

## v0.62: contract-mutation audit + counterexample replay (ToDo P0-1, parts 3–4)

- **`tools/prove_mutants.py`**: for every function `prove` reports "proved", generate mutated
  contracts (flip `<`/`<=`, `>`/`>=`, `==`/`!=`; constants ±1; swap `&&`/`||`; drop a `requires`
  conjunct; replace `result` by a parameter). For each mutant the property tester refutes, `prove`
  must not report "proved". Result: **1,282 mutants, 292 refutable, 0 violations**.
- **`tools/replay_refutations.py`**: every `prove` "refuted" in the two suites is replayed in the
  interpreter and must actually fail. Result: **4/4 (100%)**.
- `tools/check_all.py` now runs both audits as gate steps.

## v0.61: prover completeness suite (ToDo P0-1, part 2)

- **`examples/prove_complete.axs`**: **30 true contracts** — linear integer arithmetic, list length,
  string length, string order, structural induction (recursion with termination), plus loops, `U64`,
  `Float` and an `Option` `match` (the last four are outside the current fragment and honestly report
  "unbounded"). `prove` → **21 proved / 9 unbounded / 0 refuted**; `test` finds 0 counterexamples
  (every contract is genuinely true). `examples/symbolic.axs` still proves its 11 (no regression).
- `tools/check_all.py` now hard-asserts both suites: `prove_soundness.axs` must report "0 proved",
  and `prove_complete.axs` must report at least 20 proved. The adversarial oracle now cross-checks
  all 36 symbolic proofs (including the 21 new ones) — 0 violations.

## v0.60: must-not-prove suite extended to 41 (ToDo P0-1, first part)

The SMT backend itself needs `z3` (not installed here), so P0-1 is being done in testable parts. This
part is the **must-not-prove suite**, the soundness oracle that guards the provers.

- **`examples/prove_soundness.axs`** grew from 12 to **41 wrong contracts**, one per soundness class:
  every partial operation (`get`/`slice`/`pop`/`quot`/`rem`/`fdiv`), strings, lists, `U64` wraparound,
  `Float`, generics, an `Option` sum-type `match`, recursion with a wrong step and without
  termination, loops with a wrong postcondition, and the arithmetic builtins (`abs`, `min`/`max`,
  `to_float`, `sort`).
- Verified: `python3 axon.py prove examples/prove_soundness.axs` → **0 proved** (4 refuted, 37
  unbounded), and `python3 axon.py test` finds a **counterexample in 40 of 41** (the 41st is the
  generic `bad_gen_id<T>`, which the property tester exercises only through instantiations — its
  concrete twin `bad_id` is refuted; noted in the file).

## v0.59: the regression gate (ToDo Task 0)

Ground rule G3 — "run the full regression gate before every commit" — was unenforceable because
the gate did not exist. Added it.

- **`tools/check_all.py`**: one command that runs the whole suite and summarizes as JSON:
  `test` + `prove` + `hash` on every example, `tools/adversarial.py`, `tools/pyoracle.py`,
  `tools/difftest.py` (interpreter vs Rust) and `cargo test` on every transpilable crate, plus a
  `--baseline REV` diff. Exit 0 iff green. `--quick` skips the slow Rust steps (~45 s); the full
  run takes ~6 min.
- **Proofs (G1/G4), committed as `tools/check_all.baseline.json`:**
  - `python3 tools/check_all.py --json` → `OK: all steps green in 368.0s`: 33/36 `test` files pass
    (the 3 failures are the planted `*buggy*` + `prove_soundness`), 8,280 difftest cases with
    0 mismatches, 34 crates `cargo test`, adversarial + pyoracle green.
  - **Negative control (G4):** removed `requires a >= 0 && b >= 0` from `gcd` in
    `examples/stdlib.axs`; the gate reported `FAIL (1): test failed: stdlib.axs` (then restored).
  - `difftest` excludes `ffi.ax` and `toolkit.axs` (exponential `fib` — the P2-5 slowness, not yet
    fixed), noted in the script.

## v0.58: a `U64` type, sound generics, checked shifts, Rust/Python operator precedence

Closes the items still open after the v0.24–v0.50 and v0.52–v0.56 reviews.

- **`U64`**, an unsigned 64-bit integer with C `uint64_t` semantics: `+ - *`, unary minus, bitwise
  operators and left shifts wrap modulo 2^64; right shift is logical; `/` `%` and comparisons are
  unsigned. Literals carry a suffix (`0xcbf29ce484222325u64`); `to_u64` (modulo 2^64) and `to_int`
  (requires ≤ 2^63−1) convert. The interpreter computes it exactly; Rust emits `u64` with
  `wrapping_*` operations. **`checksum.axs` (FNV-1a 64) and `stbds.axs` / `stbds_hash.axs` (the
  stb_ds hash) are rewritten with it** — before, they masked unbounded Ints with
  `& 0xFFFF_FFFF_FFFF_FFFF`, which compiled Rust (i64) could not represent, so they never
  transpiled. They now compile, pass `cargo test`, and match the interpreter (difftest: 320 / 160 /
  640 cases); the published test vectors are unchanged. `tools/pyoracle.py` gains a `checksum`
  oracle (zlib CRC-32/Adler-32 and a reference FNV-1a).
- **Generics** (from v0.33–v0.35):
  - Type variables of a callee are renamed apart at each call: `f<T>` calling `wrap<T>(xs)` was
    rejected with "(List T) does not match T".
  - A caller's own type parameters are rigid: `f<T>(x: T)` calling `first<A>(xs: List<A>)` with
    `x` is now an error (unification used to bind `T := List A`).
  - The Comparable constraint propagates through a caller's type parameter (`top<U>` calling a
    comparing `biggest<T>` was rejected outright), and is inferred to a fixpoint before checking, so
    it no longer depends on declaration order (a caller declared first could instantiate a
    comparing generic at `Bool`).
  - The hasher restores the type parameters after hashing a callee (a valid program failed `check`
    with "unknown type T") and hashes type parameters by position, so renaming `T` keeps the hash.
    This changes the hash of generic functions and their callers once.
  - Typed loop variables and `(nil T)` in generic functions work in the checker, `render` and the
    Rust backend.
- **Shifts**: in compiled code an Int left shift that loses bits now panics like any other i64
  overflow — Rust's `<<` only checks the shift count, so `shl(1 << 24, 40)` silently gave 0 in Rust
  and 2^64 in the interpreter. The shift count precondition (0..63) panics with the interpreter's
  message.
- **Operator precedence** now follows Rust and Python: `* / %` > `+ -` > `&` > `^` > `|` >
  comparisons. Before, `& ^ |` bound tighter than `+ -`, so `a + b & 255` was `a + (b & 255)` — a trap
  when porting C. No example's meaning changed (all mixed expressions were parenthesized; verified by
  parsing every example both ways).
- `E_RUST_RANGE` suggests `U64`; README no longer claims `codes`/`text` are not builtins.

## v0.57: fixes from the v0.52–v0.56 review

Strings (the v0.56 rope):

- **`show` of a concatenated string returned it quoted** (critical): `show("a" + "b")` was
  `"\"ab\""` (length 4) in the interpreter but `"ab"` in compiled Rust, because a `Rope` failed the
  `isinstance(..., str)` check and went through the value printer. The same leak crashed `open(dir +
  "/f")` with `E_INTERNAL` (Python's `open` rejects a `Rope`). Ropes are now flattened at the builtin
  boundary: only `+`, `concat`, `len`, `push`, `cons` and `set` see a rope; every other builtin gets a
  plain string.
- **Deep ropes hit the recursion limit**: flattening was recursive, so a `fold` appending ≥ ~50,000
  pieces — which worked in v0.55 — failed with `E_DEPTH`. Flattening is now iterative.
- **The rope did not speed up loops**, contrary to the v0.56 claim: loops rendered every loop variable
  for diagnostics on *every iteration* (and calls rendered their arguments on every call), which
  flattened the rope and cost O(size) per step anyway. Diagnostics now keep references (values are
  immutable) and render only on failure. Appending 8-character pieces in a `while` loop: 40,000 appends
  8.3 s → 0.9 s, 200,000 appends 230 s → 4.2 s (unchanged by v0.56 alone: 8.1 s / 235 s).

Floats (v0.53):

- **Division by zero diverged between backends**: the interpreter enforces `fdiv`'s `divisor != 0`
  precondition, but Rust emitted a bare `a / b` and returned `inf`/`NaN`. It now calls `ax_fdiv`,
  which panics with the same message.
- **`min`/`max` diverged on `NaN` and `-0.0`**: Rust used `f64::min`/`max` (which drop a `NaN`) while
  the interpreter uses Python's `min`/`max`. Rust now emits `ax_fmin`/`ax_fmax` with Python's rule
  (keep the first argument unless the second is strictly smaller/larger).
- **Core syntax read `inf`, `nan`, `infinity` (any case) as Float literals**, because it fell back to
  Python's `float()`; such names failed to load. Float literals now follow the surface grammar. A
  literal that overflows to infinity (`1e999`) is a syntax error in both syntaxes — before, Rust got
  `inff64` and failed to compile.
- `to_float` of an Int beyond the Float range (interpreter only; i64 always fits) was an `E_INTERNAL`
  `OverflowError`; it is now `E_REQUIRES`.
- `Float` satisfies the Comparable constraint of generic functions (it was rejected with Int/Str only).
- SPEC claimed interpreter floats are "arbitrary precision via Python"; they are IEEE binary64, the
  same as `f64`.

Tooling and identity:

- **Hashes restored**: lowering `-x` to `(neg x)` and `/` to `(fdiv a b)` in v0.53 silently changed 31
  function hashes. The hasher now canonicalizes them to `(- 0 x)` / `(quot a b)` (identical meaning
  for Int; the Float spellings of those are type errors, so no collisions); every function that
  existed in v0.52 has its v0.52 hash again.
- Mutation testing mutates `(neg x)` to `x` again (lost when `-x` stopped being `(- 0 x)`).
- **Generic functions now transpile to Rust**: since v0.33 they were emitted without their type
  parameters (`examples/stdlib.axs`: 56 compile errors). They get `<T: Clone + PartialEq + Debug +
  AxShow>`, plus `PartialOrd` for compared parameters; stdlib's 24 unit tests pass under `cargo test`.
- `tools/difftest.py`: generic functions are exercised at `Int`; each call runs under
  `catch_unwind`, so one panic no longer aborts the run, and i64 overflow (the documented limit of
  compiled Int) is counted separately; output is split on `\n` only — `splitlines()` also split on
  `\x1d`, `\x85`, `\u2028`, ..., which caused all 10 "mismatches" in `utf8`.
- **`tools/pyoracle.py`**: the Python-stdlib oracles behind the v0.53–v0.55 "0 mismatches" claims,
  now committed — `math_stats` vs `math`/`statistics`, `huffman` vs a `heapq` reference, `regex` vs
  `re.fullmatch`.
- Regression tests: `examples/toolkit.axs` (`show_concat`, `show_concat_len`, `deep_fold_concat`),
  `examples/math_stats.axs` (`min_nan_first`, `min_nan_second`, `max_zeros`).

## v0.56: a rope for string building (O(n²) → O(n))

The friction flagged since the very first md4c rewrite: immutable strings turned renderers' in-place
buffer writes into concatenation, and `acc + x` in a loop is quadratic.

- **A `Rope`** (lazy string concatenation) in the interpreter: `+` and `concat` now build an O(1)
  tree node instead of copying, and it materializes to a plain `str` on demand (len / indexing /
  comparison / `show` / `codes` / any LIB or string builtin). The recursive renderer pattern —
  `piece + rest` in `md4c_text`, `json`, `csv`, `huffman` — is now **O(n)**. Measured **319×** faster
  than forced-copy `str + str` at 40,000 pieces. *(Correction, v0.57: this did not hold for Axon programs — loops and calls
  flattened the rope on every step for diagnostics; see v0.57 for the fix and real measurements.)*
- Scope note: this is the *interpreter*; the Rust backend still emits `ax_concat` (`format!`), which
  copies per concat, so compiled string building remains quadratic — a separate, larger change.

## v0.55: a backtracking regex engine + a surface lexer fix

- **`examples/regex.axs`**: a Kernighan–Pike-style backtracking matcher — literals, `.`, `*`/`+`/`?`
  quantifiers (also after `[...]` classes), `[...]` with ranges and `^` negation, `^`/`$` anchors —
  full-match like `re.fullmatch`. **0 mismatches** vs Python's `re` over 500 random pattern/string
  pairs, and it transpiles to Rust (66 differential cases, 0 mismatches).
- **Lexer fix (surfaced by the port):** the surface lexer's newline rule checked the last token's
  *value* against `CONTINUE_AFTER`, so a char literal `'^'` (value `"^"`) was mistaken for the `^`
  operator and a following line was glued to the statement. It now only treats *operator* tokens as
  line continuations.

## v0.54: Huffman coding + a binary min-heap priority queue

The port that forces a new data structure: Huffman needs a priority queue, which Axon lacked.

- **`examples/huffman.axs`**: a **binary min-heap** over `List<HNode>` (`sift_up`/`sift_down` via
  persistent `set`/`cons`/`slice` — immutable, no mutation), then **Huffman** (`build_tree` merges
  the two least-frequent nodes, `codes` assigns `0`/`1` prefixes). **0 violations** vs a Python
  `heapq` reference over 300 random frequency tables: the encoded length is always optimal, the
  codes are prefix-free, and every symbol is covered exactly once. Transpiles to Rust — including
  the recursive `HNode` type and the heap — 96 differential cases, 0 mismatches.
- **Finding:** the natural encoding of `[symbol, count]` as `List<List<Int>>` was type-unsafe (the
  property tester generated `[[]]` and it crashed); a `Freq(sym, count)` record fixed it. Records
  exist for exactly this.

## v0.53: a `Float` type, and the first floating-point port

The one gap a statistics/math port would hit was "no `Float`" — so the port and the type landed together.

- **`Float`** type across the checker, interpreter, surface lexer, Rust backend (`f64`), property-test
  generator, and content hasher. Float literals (`3.14`, `1e-5`, `2.5e-3`) in both lexers.
- **Arithmetic is polymorphic**: `+ - *` and `< <= > >=` and `min`/`max` work on Int and Float.
- **`/` is now `fdiv`** (truncating for Int — unchanged behaviour — and real division for Float), and
  **`to_float`** (Int → Float) and **`neg`** (unary minus, polymorphic) were added. `neg` fixes a real
  friction: the surface previously lowered `-x` to `(- 0 x)`, which type-errored once `x` was a Float.
- **`examples/math_stats.axs`**: `sqrt` (Newton's method), `mean`, `variance` (population),
  `stddev`, `abs_f`. **0 mismatches** vs Python's `math.sqrt` / `statistics.pvariance` / `pstdev`
  over 200 random inputs each, and it transpiles to Rust (64 differential cases, 0 mismatches).
  Float contracts report "unbounded" from `prove` (the prover is still integer-only) rather than
  crashing or falsely proving.

## v0.52: an adversarial test suite for the prover

The v0.51 soundness holes existed because the prover was only ever checked in one direction — that
it *proves true things* — and never that it *refuses to prove false things*. This closes that gap
permanently.

- **`examples/prove_soundness.axs`** expanded from 5 to 12 wrong contracts, one per soundness hole
  (order theory, induction, length fragment, counterexample search), each of which `test` refutes;
  `prove` must report **0 proved** on this file.
- **`tools/adversarial.py`** — an automated soundness oracle. For every function a *symbolic* prover
  (`symbolic`/`inductive`/`ordered`) reports as "proved" — i.e. claims to hold for *all* inputs
  without running them — it independently hunts for a counterexample with the property tester and
  flags any "proved"-plus-counterexample pair. Files named `*soundness*`/`*adversarial*` must have
  zero proved functions. The bounded/exhaustive prover is skipped: it runs every input through the
  interpreter, which enforces `requires`/`ensures`, so it is sound by construction.

## v0.51: prover soundness fixes

A review found that `prove` reported **"proved" for false contracts** that `test` immediately
refutes. All of these came from the v0.36–v0.40 proof extensions; each is fixed, and the cases are
kept in `examples/prove_soundness.axs` (every contract there is wrong; `prove` must not prove any).

- **Order theory** (`ordered_prove`): a sub-expression outside the fragment evaluated to `None`, and
  `not None` is `True`, so `if`-branches were skipped and unevaluable preconditions made every case
  vacuous. Evaluation is now strictly three-valued: anything undecidable fails the proof.
- **Induction** (`inductive_prove`): the hypothesis assumed the contract for the *caller's* values of
  the non-inducted parameters (`acc(tail, n + 1)` was treated as `acc(tail, n)`), and the recursive
  call's `requires` was never checked. The hypothesis is now the contract instantiated at the call's
  actual arguments, assumed only after proving they satisfy `requires`.
- **Partial operations**: the length fragment ignored `slice` bounds (proving functions that fail at
  runtime) and never evaluated `cons`/`push`/`list` elements. Slice bounds are now proof obligations
  discharged under the path condition, and untracked elements must be inert (literals or names).
- **Variadic `+`**: string/list length counted only the first two operands of `(+ a b c ...)`.
- **Counterexample search** built partial environments for non-`Int` parameters and crashed `prove`
  with `E_INTERNAL`; it now runs only for all-`Int` signatures, within a fixed budget.
- Symbolic lengths are now known to be `>= 0`, so a few more true length contracts are proved.

## v0.50: a JSON serializer + parser over a recursive sum type

Demonstrates that Axon's sum types are (mutually) recursive and can model self-referential data.

- **`examples/json.axs`**: a `Json` type (`JNull/JBool/JInt/JStr/JList/JObj`) with a `Pair` helper —
  mutually recursive, both type-check — plus `json_serialize` (correct `\"`/`\\`/`\n`/`\t`/`\r`/
  `\u00xx` escaping) and `json_parse` (a recursive-descent parser using a `Read(val, next)` sum type
  as the "value + rest" cursor, `Option` for errors, strict number grammar — no leading zeros).
  **0 mismatches** against Python's `json.dumps`/`json.loads` (compact separators, `ensure_ascii=False`,
  integer JSON only — no `Float`) over 300+400 random values, and it transpiles to Rust (150
  differential cases, 0 mismatches).

Note: this rewrite surfaced a real friction — the surface `match` has no catch-all arm and no nested
constructor patterns (`Some(R(v, n))`), so destructuring a `Some` of a sum type needs an extra
`match`. A nested-pattern or catch-all extension is a candidate language improvement.

## v0.49: a CSV (RFC 4180) parser + serializer

A fourth real rewrite, verified against Python's `csv` module.

- **`examples/csv.axs`**: `csv_parse` (Str → List<List<Str>>) and `csv_serialize` (inverse),
  handling quoted fields, escaped quotes (`""`), embedded commas/newlines, empty rows, and the
  single-empty-field quoting quirk — **0 mismatches** against `csv.reader`/`csv.writer` over random
  inputs. Transpiles to Rust and matches the interpreter (120 differential cases).

## v0.48: md4c link-destination parsing (nested parens, space rejection)

Closing two more of the documented md4c gaps:

- **Nested-paren link destinations**: `[t](a(x))` and `[t](a(b(c)))` now find the matching `)` instead
  of stopping at the first one.
- **Space-in-URL rejection**: `[t](a b)` is no longer parsed as a link (md4c rejects whitespace in a
  link destination).

The fuzz harness now reports **0 mismatches** on both the plain-text and URL-special-character
sections; the 83/83 construct corpus and the Rust backend still pass.

## v0.47: `codes`/`text` builtins + a UTF-8 codec

The fourth module to need a string↔code-point bridge made the DRY case decisive: `checksum`,
`sha256`, and `base64` each hand-rolled the same `codes` helper. Added it as builtins.

- **`codes`** (Str → List<Int>) and **`text`** (List<Int> → Str, validating Unicode scalars), added
  across checker, interpreter, Rust backend, and SPEC. The three crypto/encoding modules dropped
  their local `codes` copies.
- **`examples/utf8.axs`**: UTF-8 (RFC 3629) encode + decode — the byte-level bridge that completes
  the encoding thread (checksum → SHA-256 → base64 → UTF-8). **0 mismatches** against Python's
  `str.encode`/`bytes.decode` over random Unicode strings, and the fixed vectors for 2/3/4-byte
  sequences. The decode is total (best-effort) over any byte list.

## v0.46: md4c escaping fixes (found by differential fuzzing)

The md4c rewrite was verified "83/83" on its construct corpus, but that corpus never exercised
quotes, backslashes, or URL special characters. Fuzzing against the compiled `md2html` binary found
real bugs, all now fixed (83/83 corpus still passes):

- **Single quotes in text were not escaped** — `it's` rendered as `it's` instead of md4c's
  `it&#x27;s`. This is the most damaging: it affected *every apostrophe* in rendered text.
- **Backslashes were mishandled** — `a\b` lost the backslash (rendered `ab`); a backslash should
  only escape ASCII punctuation and otherwise stay literal.
- **URLs were HTML-escaped instead of percent-encoded** — link destinations like `a'b` rendered
  `href="a'b"` instead of `href="a%27b"`; special characters now use `%XX` (and `&` → `&amp;`).
- **Backslash-newline was not a hard break** — `\` at end of line now renders `<br>`.

Remaining fuzz gaps (documented, not yet implemented) are deeper CommonMark rules: nested-paren
link destinations, space-in-URL rejection, empty/nested code spans, and some list/emphasis
edge cases.

## v0.45: polymorphic `+`, and bitwise fixes the rewrites surfaced

Two real frictions came out of the crypto/encoding rewrites, both now fixed:

- **`+` now concatenates lists** (as well as Ints and strings), matching Python's semantics. The
  rewrites kept reaching for `xs + ys` and hitting `E_TYPE: expected Int, got (List Int)` — twice
  (SHA-256's padding, base64's decode loop). Checker, interpreter, and Rust backend (`ax_cat`).
- **Rust backend was missing `shl`/`shr`** — it handled `& | ^ << >>` but not the surface names,
  so transpiling any module that used them crashed with `callee_params` → `None`. Added.
- **Interpreter shifts now guard the shift count** (`0 <= shift < 64`, `E_REQUIRES`) instead of
  leaking Python's `ValueError: negative shift count` out of `shr`/`shl`/`<<`/`>>`.
- **`examples/resource.ax`**: its `cat` (file reader) collided with the `cat` builtin (v0.32);
  renamed to `read-file` so it loads again.

## v0.44: base64

Motivation: complete the encoding thread (checksum, SHA-256) with the last classic binary↔text codec.

- **`examples/base64.axs`**: RFC 4648 base64 encode + decode. **0 mismatches over 300 random byte
  strings** against Python's `base64`, plus the fixed vectors for `"hello"`/`"hi"`/the quick-brown-fox.

## v0.43: SHA-256

Motivation: continue the bitwise-rewrite thread with a real cryptographic hash.

- **`examples/sha256.axs`**: SHA-256 (FIPS 180-4) — message padding, 64-word schedule, 64 rounds —
  using the new bitwise operators and hex literals. **100/100 vs `hashlib.sha256`** (including
  multi-block inputs), and the NIST vectors for `""`, `"abc"`, and the two-block case.

## v0.42: hex literals + a checksum library (CRC-32, Adler-32, FNV-1a)

Motivation: the stb_ds rewrite surfaced that bit-twiddling code needs **hex literals** (I had to
write `18446744073709551615` instead of `0xffffffffffffffff`).

- **Hex integer literals** (`0x…`, `0X…`) in both the core and surface lexers.
- **`examples/checksum.axs`**: CRC-32 (reflected, poly `0xEDB88320`), Adler-32 (mod 65521), and
  FNV-1a 64-bit — three real checksums, rewritten using the new bitwise operators and hex literals.
  **0 mismatches over 500 random strings** against Python's `zlib.crc32`/`zlib.adler32`, and the
  published FNV vectors (`fnv1a("hello") == 0xa430d84680aabd0b`).

## v0.41: the stb_ds rewrite — bitwise operators + a real hash map

Motivation: "find something interesting to rewrite." **stb_ds** (Sean Barrett's single-header data
structure library) is the canonical *generic data-structure* library — exactly what the
introspection said Axon lacked. Rewriting its hash map required one new language feature first.

- **Bitwise operators** (`& | ^ ~` in surface, `shl`/`shr` plus core `<<`/`>>`), added across
  checker, interpreter, surface, and Rust backend. `<<`/`>>` are `shl`/`shr` in the surface, because
  `>>` collides with `List<List<Str>>` (nested generics) — the same C++ tokenization problem.
- **`examples/stbds_hash.axs`** rewrites `stbds_hash_string` (FNV-rotate accumulation + Thomas
  Wang's mix) with 64-bit wraparound: **500/500 bit-for-bit** against the compiled C.
- **`examples/stbds.axs`** rewrites the **open-addressing hash map** — the same hash, linear
  probing (the flattened form of stb_ds's stride probing), tombstones, grow-at-75% — as a
  *persistent* `List<Slot>` map: **0 mismatches** over 50 randomized trials vs a Python `dict`.
- The property tester caught the two edge cases that make a hash map *total* (an empty map and a
  full map), each fixed with a bounded probe.

## v0.40: the string-comparison theory + a deeper self-hoster

Motivation: the two remaining asks — a string-content theory for `prove`, and a fuller self-hosted
Axon.

- **A decision procedure for the theory of equality + linear order** (`ordered_prove`): `prove`
  now proves comparison contracts over `Str` (`max`/`min`/`clamp`-style `result >= a && result >= b`)
  by enumerating every total preorder of the finite set of string terms. Sound and complete for the
  order fragment — a wrong `max` is *not* proved. `examples/symbolic.axs` reports **11 proved**.
- **The self-hosted evaluator grows `let` and variables**: `examples/self.axs` now has a `Binding`
  environment (`lookup`), so `run("(let x 5 (+ x 1))") == 6` and nested `let` work — the evaluator
  is a real environment-passing interpreter, not just an arithmetic fold. 7/7 tests, transpiles to
  Rust.
- **Honest limits.** Full string *content* (substrings, membership, word equations) is a genuine
  string theory — Z3's own is incomplete — so `ordered_prove` deliberately covers only the
  comparison/order fragment. Full self-hosting of the *checker and hasher* (not just read+eval) is
  a separate, much larger effort.

## v0.39: self-hosting — Axon's reader and evaluator, in Axon

Motivation: the ultimate rewrite — the language reads and evaluates itself.

- **`examples/self.axs`**: Axon's **S-expression reader** (tokenizer + parser, with `Sexp` =
  `SNum | SSym | SList`) and a small **evaluator** (arithmetic, `if`, `min`/`max`), written in Axon
  surface syntax. `run("(+ 1 (* 2 3))") == 7`. This is the `read`/`eval` heart of a self-hosted Axon:
  the same code parses the language's own form.
- **Transpiles to Rust** (`ok: true`) — the recursive `Sexp` type, exhaustive `match`, and the
  reader all compile through the existing backend.
- Honest scope: this is **read + eval** (the classic Lisp self-hosting core), not the type checker
  or hasher — those remain a larger, separate effort.

## v0.38: string-length abstraction (friction #4, third step)

Motivation: the length abstraction covered lists; the same idea applies to strings.

- **A `Str` parameter is represented by its length** in `prove`, alongside `List<Int>`: `len`,
  string concatenation (`+`), and `slice` are affine length forms. `concat_len(s, t) = (s + t).len()`
  with `ensures result == s.len() + t.len()` is now **proved for all inputs**.
- `examples/symbolic.axs` reports **9 proved** (7 symbolic + 1 inductive + 1 string-length).
- What remains of friction #4 is genuinely out of reach without a real solver: **string *content*
  properties** (lexicographic comparison, substrings, membership) — that is a string *theory*, the
  kind only a full SMT backend (Z3) provides.

## v0.37: structural induction over list length (friction #4, second step)

Motivation: the length abstraction (v0.36) proved *non-recursive* length properties; the stdlib's
recursive `append` still needed induction.

- **Structural induction** for the pattern `f(xs, ...) = if len(xs) == 0 then BASE else
  STEP(f(xs.slice(1), ...))`: `prove` checks the base case directly and the step with the induction
  hypothesis (the tail call's `ensures`) as a constraint, both by Fourier–Motzkin. Sound by
  construction — a wrong step (`2 + …` instead of `1 + …`) is *not* proved.
- **Fixed a latent soundness bug in the symbolic prover**: `==` was encoded as a *disjunction*
  (`a ≤ b ∨ b ≤ a`) instead of a *conjunction* (`a ≤ b ∧ b ≤ a`). This made `result == …` contracts
  trivially satisfiable; the fix is essential before any `==`-using proof is trusted.
- `append_len_rec` (recursive) is now **proved by induction**; `examples/symbolic.axs` reports
  **8 proved** (7 symbolic + 1 inductive). The remaining part of friction #4 is a **string theory**.

## v0.36: list-length abstraction in the symbolic prover (friction #4, first step)

Motivation: the remaining friction was Str/List domains, where `prove` falls back to sampling. This
release narrows it for the *length* fragment of list reasoning.

- **A `List<Int>` parameter is represented by its length** (a fresh symbolic Int) in `prove`.
  `len`, `cons`/`push` (+1), `cat` (sum), `slice` (to−from), `[]`/`nil` are handled as affine
  length forms; anything element-inspecting (`get`, `member`, comparison) yields "unknown".
- **`double_len`, `append_len`, `cons_len`** are now **proved for all inputs** — e.g.
  `append_len(a, b) = (cat a b).len()` with `ensures result == a.len() + b.len()`.
- Still out of reach, honestly: **recursive list functions** (need induction) and **string
  properties** (need a string theory). Those are the remaining part of friction #4 — a real SMT
  solver's job.

## v0.35: the unblocked rewrite — a larger generic stdlib

Motivation: v0.31's findings said the 10k-line rewrite was blocked by no-generics and no-cons;
both are now fixed, so this is the larger rewrite they unblocked.

- **`examples/stdlib.axs` grows to 40 functions** across three libraries: 21 generic list
  algorithms (`sort`, `merge`, `insert`, `is_sorted`, `flatten`, `last`/`init`, `replicate`,
  `intersperse`, …), a string library (`contains`, `count_sub`, `replace`, `split_on`, `join`,
  `is_palindrome`, …), and a numeric library (`gcd`, `lcm`, `factorial`, `is_prime`,
  `primes_up_to`, `sum_range`, `collatz_steps`). 24/24 tests pass.
- **The `Comparable` constraint now propagates transitively** through generic calls: `sort<T>`
  calling `insert<T>` inherits the constraint, so `sort<Bool>` is rejected even though `sort` does
  not compare directly.
- **The property tester caught 3 real bugs** while writing the library (an empty-substring infinite
  loop in `count_sub`, an unguarded `slice` in `split_on`, an off-by-one in `sum_range`) — each
  fixed by stating the precondition the function already assumed.

## v0.34: the Comparable constraint (friction #3 fixed)

Motivation: generics (v0.33) unblocked the shape algorithms, but `max`/`min`/`is-sorted` still
needed to compare their type parameter, which bare generics cannot express.

- **An implicit `Comparable` constraint.** The checker records, while checking a generic function's
  body and contracts, which type parameters appear as operands of `<`/`>`/`<=`/`>=`. A call site
  that binds such a parameter to anything other than `Int` or `Str` is rejected
  (`E_TYPE: "…compares its type parameter 'T' (Bool); only Int and Str are comparable"`).
- **`examples/stdlib.axs` is now 14 generic functions** (down from 84): `max2`, `min2`, `clamp`,
  `max`, `min`, `sorted` are generic too, with the comparison constraint enforced at call sites.

## v0.33: generic functions (friction #1 fixed)

Motivation: the scale rewrite found no generics meant every template × type was near-duplicate
copy-paste. This release adds type parameters on functions.

- **`fn f<T>(xs: List<T>) -> List<T>`** (surface) / `(type-params T)` (core): a type variable
  `T` may appear in parameter and return types; at a call site the checker unifies the callee's
  signature with the argument types (with an occurs-check) and substitutes into the result type.
- **`examples/stdlib.axs` shrank from 84 to 20 functions**: the 8 shape algorithms (`reverse`,
  `member`, `count`, `take`, `drop`, `append`, `remove`, `dedup`) are now **one generic function
  each** instead of one per element type. Only the comparison algorithms stay monomorphic, pending
  a `Comparable` constraint (friction #3).
- Generic functions are skipped by property testing (tested through their concrete call sites).

## v0.32: list `cons` and `cat` builtins (introspection → action)

Motivation: the scale rewrite (v0.31) found "no list `cons`, only `push`" — forward list
construction needed a `reverse`-wrapped helper, and `dedup` kept the *last* occurrence by accident.
This is the first of the four frictions, now fixed.

- **`(cons x xs)`** — prepend `x` to a list (persistent), and **`(cat a b)`** — concatenate two
  lists. Added to the checker (generic element types), the interpreter, and the Rust backend
  (`ax_cons`/`ax_cat`).
- **`tools/gen_large.py`** now writes `append`/`dedup` as direct `cons`-recursions — no
  `reverse`-wrapped helper — and `dedup` correctly keeps the *first* occurrence.

## v0.31: the scale rewrite — introspection by doing

Motivation: the user's principle — *the next rewrite gives you the reasons for the introspection.*
This release attempts a large stdlib (`tools/gen_large.py` → `examples/stdlib.axs`, 84 functions,
14 templates × 10 types) and records what writing it surfaced.

- **Four frictions found** (see `INTROSPECTION.md`): (1) no generics → every template × type is
  near-duplicate copy-paste; (2) no list `cons`, only `push`, so forward list construction
  (`append`, `dedup`) needs a `reverse`-wrapped helper; (3) comparison isn't generic — `max`/`min`/
  `is_sorted` can't instantiate over Bool/List; (4) `prove` at this scale reports **3 proved, 39
  unbounded** — even trivially-correct `max2_str` can't be proved, because the symbolic prover
  handles only Int.
- **The conclusion it forces**: generics + `cons` must precede the real 10k-line rewrite, and the
  SMT backend needs Str/List theories before `prove` can cover a stdlib.

## v0.30: a symbolic prover for linear integer arithmetic (the first SMT step)

Motivation: the module study made the proof gap concrete — `prove` reported 6 functions "unbounded"
(Str/List), and even Int functions without a `(domain ...)` fell back to sampling.

- **A sound decision procedure for the linear-integer-arithmetic fragment.** `prove` now, when a
  function's Int parameters are unbounded (no `(domain ...)`), tries a symbolic check: it evaluates
  the body over affine forms (`k + Σ cᵢ·xᵢ`), derives the `requires ⇒ ensures` counterexample
  constraints, and decides them by **Fourier–Motzkin elimination**. Anything outside the fragment
  (non-linear `*`, `rem`, `quot`, `Str`, `List`) yields "unknown", never a false "proved"; a
  refutation is reported only with a concrete counterexample.
- **`examples/symbolic.axs`**: `clamp`, `abs`, `sign`, `max2` — with no domains — are **proved for
  all integers**. A planted wrong `ensures` (`result > 0` on `abs`) is **refuted** with `n = 0`.
- **Soundness by construction**: "proved" only when every counterexample constraint is
  unsatisfiable over the rational relaxation (which carries to integers); "refuted" only with a
  concrete failing input. This is the deterministic precursor to a full SMT backend — and it
  narrows the remaining gap to **non-linear arithmetic and Str/List theories**.

## v0.29: a heterogeneous module study (structure, not scale)

Motivation: the locality tools had only been exercised on a synthetic 720-function flat list.
This release adds a module with a *real* dependency DAG and measures `context`/`impact`/`verify`/
`prove` on it.

- **`tools/gen_module.py` + `examples/toolkit.axs`**: a 57-function, 6-layer "text + number
  toolkit" (strings → lists → number/date → parsing → formatting → pipeline), weak-but-important
  contracts, and deliberately mixed bounded/unbounded domains.
- **Findings** (see `MODULE_STUDY.md`): property testing caught 4 partial functions (empty-input
  crashes); `prove` reports **9 proved, 6 unbounded** (the Str/List functions — the SMT gap made
  concrete); `impact digit-val` shows a 3-dependent blast radius; and `verify` re-verified **exactly
  4 functions** after a one-leaf edit.

## v0.28: introspection — the named-argument rule becomes a warning

Motivation: an honest review of where authoring time goes (see `INTROSPECTION.md`) showed the
single largest token sink was `E_NAMED_REQUIRED`: every internal helper with an accumulator
pattern triggered a fix → regenerate → re-check cycle.

- **`E_NAMED_REQUIRED` → `W_NAMED_REQUIRED`.** A positional call to a callee with same-typed
  parameters is now allowed but warned; the `fix` still carries the full named rewrite. The
  rationale that made it an error — "the author may not have both ends in view" — does not hold
  inside one module, where the author wrote the signature *and* every call site.
- **Net win, not a loss:** in `buggy.ax`, the swapped-bounds bug that the rule used to block is now
  caught by property testing as a concrete `clamp-score` counterexample — the value the call
  actually produces — which is strictly more useful than a syntax error.

## v0.27: reference links — the inline/block parser reaches the full common-case surface

Motivation: the one remaining common construct was link reference definitions (`[label]: url`) and
reference links (`[text][label]`, `[text][]`).

- **Reference links**: `md_to_html` now does a two-pass parse — `collect_refs` scans the source for
  `[label]: url` definitions (which `blocks` then skips, since they render nothing), and `link`
  resolves `[text][label]` / `[text][]` against them. Definitions are case-sensitive and stored as
  a plain list (linear `ref_url` lookup — there are never enough refs to justify a sorted map).
- **Threading**: the reference table is threaded through every inline function as a `refs`
  parameter, in place of the single-pass "decode then escape" of v0.23.
- **Verified against compiled md4c: 6/6** on the reference corpus (full, collapsed, missing-target,
  mid-sentence), and the construct corpus remains **83/83 exact**.

Remaining CommonMark long tail (documented, not implemented): indented code blocks, block-level
HTML, tables, and a few emphasis flanking edge cases.

## v0.26: the inline parser, complete (emphasis, links, images, autolinks, breaks, lists)

Motivation: the v0.25 inline parser handled the common cases; this release closes the remaining
inline gaps and adds the last common block features, all verified against the compiled md4c.

- **Images** `![alt](url)` → `<img src alt>`, **autolinks** `<http://x>` / `<mail@x>` → `<a href>`,
  **hard line breaks** (two trailing spaces → `<br>`), and **intraword `_`** (`foo_bar_baz` stays
  literal) — the four most common Markdown constructs missing from v0.25.
- **Triple emphasis** `***x***` → `<em><strong>x</strong></em>`.
- **Nested lists**: indented sub-items (`- a` / `  - b`) now nest recursively, driven by an
  indentation-aware `list_level` + `skip_sub` walk rather than the flat single-level pass.
- **Leading-whitespace stripping** on paragraph lines (spaces and tabs), matching CommonMark's
  soft-break continuation.
- **Verified 83/83 exact** against the compiled md4c on the construct corpus; every added construct
  is also covered by a unit test (24 total).

Remaining CommonMark long tail (documented, not yet implemented): link reference definitions and
reference links, indented code blocks, block-level HTML, tables, and a few emphasis flanking edge
cases.

## v0.25: the md4c rewrite, finished to the common-case surface

Motivation: close the md4c rewrite — the inline parser was the last missing slice — and, while
writing it, remove the one remaining named-argument friction (recursive self-calls).

- **Recursive self-calls are exempt from `E_NAMED_REQUIRED`.** When a function calls *itself*, the
  author wrote both the signature and the call, so a swapped same-typed argument is self-inflicted
  and immediately visible, not an API-boundary hazard. This removed the single most common friction
  in recursive helpers (`(bsearch-range m key mid hi)` and friends), while the rule still protects
  every cross-function boundary.
- **`md_to_html` (inline parser)**: backslash escapes (`\*` → `*`), code spans (`` `c` `` →
  `<code>`), emphasis (`*em*`, `_em_`, `**strong**`), inline links (`[t](u)` → `<a href>`), raw-HTML
  pass-through (`<x>`), and per-character entity resolution — interleaved in the correct CommonMark
  precedence order rather than the old single-pass "decode then escape".
- **`md_to_html` (block parser) additions**: fenced code blocks (```` ``` ```` and `~~~`, with
  content joined verbatim), setext headings (`text\n===` / `text\n---` — setext correctly takes
  precedence over a `---` thematic break when it follows a paragraph), multi-line block quotes with
  paragraph splitting on blank lines, and ordered/unordered lists.
- **Verified against the compiled md4c: 83/83 exact** on a corpus spanning every implemented
  construct; the entity table remains **2,125/2,125**.

Still out of scope (CommonMark's long tail): link reference definitions, reference links,
autolinks, hard line breaks, block-level HTML, nested/lazy lists, tables, images, and the full
emphasis flanking rules (intraword `_`, `***`, etc.).

## v0.24: a persistent map + the md4c block parser

Motivation: the md4c rewrite needed a map (the entity table is 2,000+ entries), and the next slice of
the parser itself.

- **A persistent string map** (`map_get`): a sorted list of `[key, value]` pairs with binary search —
  the functional form of a hash map, since Axon is immutable. Entity lookup goes from O(n) to O(log n);
  still **2,125/2,125** entities correct.
- **`md_to_html` (block parser)**: paragraphs, ATX headings, thematic breaks, and single-line block
  quotes, with inline content going through entity-decode + HTML-escape. Verified against the compiled
  md4c: **13/15 exact**; the 2 differences are raw-HTML tags (`<x>`) which CommonMark passes through
  unescaped and the slice (deliberately) escapes — the next inline-parser slice covers raw HTML,
  emphasis, links and code spans.

## v0.23: a second real rewrite (md4c's entity/escaping foundation)

- **`tools/gen_md4c_text.py` + `examples/md4c_text.axs`**: the HTML escaper + character-reference
  decoder from **md4c** (https://github.com/mity/md4c, ~10,914 lines), rewritten in Axon surface
  syntax. The full WHATWG HTML5 entity table (**2,125 named entities**) is generated from md4c's
  `entity.c`. Verified against Python's `html` module: **2,125/2,125 entities** and numeric
  references (`&#65;`, `&#x1F600;`) decode identically. The escaper follows CommonMark (`& < > "`,
  not `'`).
- Two honest, documented divergences: `&#0;` (the HTML spec maps null to U+FFFD; the port returns
  the raw code point), and `'` (md4c/CommonMark leaves it unescaped; Python's `html.escape` does not
  — the port correctly follows md4c).

## v0.22: surface-first (the S-expression lesson)

Motivation: hand-writing cJSON's parser in the core S-expression form cost real time — three
paren-balance errors in deeply nested recursive-descent code. The fix already existed (the v0.8
surface syntax) and was not used; this release nudges toward it and proves it.

- **`W_DEEP_NESTING`**: `check` now warns when a hand-written core body is deeper than 9 forms, with
  the fix "write it in the surface syntax (.axs), which uses { } blocks, or split it into helpers".
  Surface files are exempt (their nesting is machine-generated by the translator).
- **`examples/rewrite_json.axs`**: the same strict RFC 8259 JSON validator in surface syntax — `{ }`
  blocks, `else if` chains, `return`, and char literals instead of magic numbers. Verified against
  cJSON at 99.76% (identical to the core version); ~30% shorter and with no parenthesized nesting to
  lose. This is the demonstration of the lesson: the core is the *compiled* form, the surface is the
  *authored* form.

## v0.21: lessons from the JSON rewrite

Motivation: rewriting cJSON's parser in Axon exposed two authoring frictions; fix the language so they
are harder to repeat.

- **Precise paren diagnostics.** Unbalanced S-expressions now report the line of the unmatched `(`:
  "missing ')' to close '(' opened at line 2" or "extra ')' at line 4: every '(' before it is already
  closed", each with a fix. (Previously it said only "unexpected ')'" at the point where depth went
  negative, which pointed at the wrong place — the imbalance, not its cause.)
- **Clear reserved-name errors.** Using a builtin name (`code`, `len`, `get`, ...) as a `let` local or
  a parameter now gives `E_RESERVED` ("'code' is a reserved builtin and cannot be a local name") with a
  rename suggestion, instead of the opaque "(let NAME VALUE BODY) needs a non-reserved name". A
  duplicate parameter is also now reported distinctly from a reserved one.

## v0.20: a real rewrite (cJSON's parser core)

- **`examples/rewrite_json.ax` + `tools/json_diff.py` + `REWRITE.md`**: the parser core of the real
  cJSON library (~3,500 lines of C) rewritten as a strict RFC 8259 validator (20 pure functions over
  strings — the grammar: numbers, strings with `\uXXXX`/surrogate pairs, arrays, objects). Verified
  against the compiled cJSON over ~850 inputs: **99.65% agreement**, and the 3 disagreements are all
  cJSON being non-compliant (`01`, `09779`, `1.` accepted via `strtod`). The differential test also
  caught a real bug in the first draft (whitespace after an object comma) that unit tests missed.

## v0.19: the 5,000-line study (synthetic)

- **`tools/gen_study.py` + `STUDY.md`**: a generated 720-function / 5,132-line legacy library with a
  planted bug per function, measured across the toolchain: `check` (720/720), `test` (720/720),
  `prove` (720 proved, 2 s), `equivtest` (614→644 of 720 bugs caught by sampling), `mutate` (1.0),
  and `verify` (editing 1 of 720 re-verifies 1). Shows the toolchain scales linearly, that
  incremental verification is O(changed), and that the sampling→proof gap is real and closes by
  exhaustive proof.
- `tools/equivtest.py` now reports `bugs_caught` (distinct functions with a mismatch).

## v0.18: the rewrite case study

Motivation: the claim "an LLM should prefer Axon for a rewrite" needs a concrete demonstration of the
full workflow, and an honest account of what is still missing.

- **`examples/case.ax` + `examples/case_legacy.py` + `CASE_STUDY.md`**: a legacy date/text module
  (`is-leap`, `parse-int`, `valid-day`) with three planted bugs, rewritten with contracts and
  `(domain ...)`. `check` (3/3), `test` (11/11), `prove` (`is-leap` and `valid-day` proved exhaustively
  over their domains), `mutate` (0.9), and `equivtest` (reports each of the 3 legacy bugs as an exact
  divergence).
- **Finding:** `mutate`'s random property testing left 4 boundary survivors (`month=12`, `day=1`) that
  the exhaustive `prove` catches at exactly that boundary — the concrete gap between sampling and
  proof, and the remaining argument for an SMT backend.
- `tools/equivtest.py` now maps hyphenated Axon names to `ref_name` and deduplicates mismatches.

## v0.17: FFI (foreign functions as an explicit effect)

Motivation: a language with no libraries cannot be a rewrite target. FFI opens the Rust/crates.io
ecosystem while keeping the signature honest.

- **`(extern NAME (params ...) (returns T) (rust "path::to::fn") [(crate "name" "ver")])`** declares a
  foreign Rust function. Calling it is the **`ffi` effect**, which callers must declare (a missing
  `(effects ffi)` is `E_EFFECT`). The interpreter cannot run it (`E_FFI`); the Rust backend emits the
  real call, and `(crate ...)` clauses become Cargo `[dependencies]`.
- New example `examples/ffi.ax`: `fib-fast` calls a Rust `ax_fib` via FFI, with
  `(ensures (= result (fib-pure n)))` checked against a pure Axon reference — verified to compile and
  return correct results (`fib(20)=6765`).

## v0.16: equivalence oracle

Motivation: a rewrite's #1 risk is behavioral drift from the original. This tool makes "new ≡ old"
checkable.

- **`tools/equivtest.py FILE.ax REFERENCE.py [CASES]`** differential-tests every pure Axon function
  against a Python reference `ref_NAME(*args)` on the same generated inputs and reports exact
  mismatches (`axon` vs `reference`). The reference is the legacy code, so this is the rewrite
  workflow's equivalence oracle. Sum types pass to/from the reference as `(Ctor, [fields])` tuples.

## v0.15: proof (bounded exhaustive verification)

Motivation: property testing samples 300 random inputs; a legacy rewrite needs to *know* a contract
holds, not to suspect it. Z3 is not installed here, so this is the honest, deterministic precursor
to an SMT backend.

- **`prove` command** (`axon.py prove FILE [FN...]`): enumerates every input in a function's declared
  `(domain ...)` — `Int` over `LO..HI`, `Bool` over both values, `(List Int)` over lists up to length
  4 — and reports each contract **proved** (all inputs checked), **refuted** (a minimal
  counterexample, e.g. the single boundary value `n=2` that random sampling would likely miss), or
  **unbounded** (add `(domain ...)` or narrow it). Bounded model checking: a real step past testing
  toward SMT.

## v0.14: the verify loop

Motivation: the edit → check → test → mutate loop is where an LLM author spends its time, and
re-running every function on every edit is waste. This release makes re-verification incremental.

- **`verify` command** (`axon.py verify FILE [FN...]`): content hashing embeds callee hashes, so the
  set of functions whose hash changed since the last `verify` is exactly the edited functions plus
  their transitive callers. `verify` re-runs `check`, the unit tests that (transitively) reach a
  changed function, and property tests of changed functions only, then reports one compact summary
  and updates the baseline (`FILE.verify.json`, gitignored). "no changes since last verify" is
  instant.
- **`test FILE FN...`** now restricts property testing to the named functions, so a single function
  can be re-tested in isolation (`sort` in ~0.4s vs ~4s for the whole module).

## v0.13: resource lifetimes

Motivation: nothing in Axon stopped an author from opening a file and never closing it. This release
adds a scoped resource form so a leak is impossible by construction.

- **`(with-resource HANDLE ACQUIRE BODY RELEASE)`** binds HANDLE to the resource returned by ACQUIRE,
  runs BODY, and guarantees RELEASE runs after BODY — including when BODY `fail`s. The builtin
  resource type `File` is opened with `(open PATH)`, read with `(read HANDLE)` and closed with
  `(close HANDLE)`.
- **`open` is only accepted as the ACQUIRE and `close` only as the RELEASE** (`E_EFFECT` otherwise),
  so a file cannot be opened outside a guaranteed-close scope, and a handle cannot escape it.
- **Rust backend:** `File` → `Rc<AxFile>` (wrapping `std::fs::File`); `with-resource` becomes a block
  with an `AxGuard` whose `Drop` runs the release, so Rust's RAII guarantees the close even on `?`
  or panic.
- New example `examples/resource.ax` (`file-size`, `cat`) reading `examples/notes.txt`; the generated
  Rust produces identical output to the interpreter.

## v0.12: typed failure

Motivation: an untyped `fail` (a string) told the reader only "this can fail", and the Rust backend
erased everything into `AxFail(String)`, so callers could not handle specific errors. This release
types the failure.

- **`(effects (fail T))`** declares that a function fails with a value of declared sum type T;
  `(fail value)` must produce a value of exactly T. Untyped `(effects fail)` keeps the string payload
  (backwards compatible; `examples/basics.ax`'s `safe-div` is unchanged).
- **A function propagates one fail type.** Calling callees that fail with two different types is
  `E_EFFECT` with a fix ("introduce a sum type covering both"). Typed failure is part of the content
  hash, so changing the fail type changes the function's identity.
- **Rust backend:** `(effects (fail T))` → `Result<R, T>` with T as a real enum, `(fail v)` →
  `return Err(v)`, and calls get `?`. Unit tests that reach a typed-failing function become
  `Result<(), T>`.
- **Diagnostics:** `render`, `context` and `impact` print `(effects (fail T))`; `run` and failing
  tests show the typed payload.
- New examples `examples/fail.ax` (core) and `examples/fail.axs` (surface), both with mutation
  score 1.0 and passing Rust tests.

## v0.11: writing is cheaper (purity by default, impact, minimal counterexamples)

Motivation: the reviewer questions (README, "Questions for reviewers") asked an LLM author which features would
actually reduce its errors. Three answers became this release:

- **Purity by default.** `(effects ...)` is no longer mandatory: an omitted clause means pure. An impure body must
  still declare its effect, so a hidden `print` remains `E_EFFECT`, but the large majority of pure functions no
  longer pay the token cost. `render`, `context` and `impact` print the clause only when non-empty. New example
  `examples/purity.ax` (mutation score 1.0).
- **`impact` command** (`axon.py impact FILE [FN]`). The post-edit twin of `context`: given a function, it reports
  the transitive dependents (whose content hashes change along with it and whose contracts are at risk), the tests
  affected, and the transitive callees that form its interface. With no `FN`, it prints the whole call graph plus
  the entry points and isolated functions.
- **Minimal counterexamples.** Property-test failures are now *shrunk* (delta-debugged) before being reported:
  lists are shortened, integers moved toward 0, strings shortened, `Some` → `None`. The reported `error` is re-run
  on the minimal input, so `args`/`result` match the counterexample. `buggy.ax`'s `clamp` now fails on
  `x=1, lo=0, hi=0` instead of `x=2, lo=1, hi=1`.

## v0.10: round 2c, and the last friction points

- **Round 2c** (BENCHMARK.md): a fresh contestant with Axon v0.9 scored 100% with 14 tool runs (2 failed:
  one wrong test expectation, one mixed-argument call), against 24 runs (14 failed) with v0.8. Implementation
  tokens: 3,638 (Rust 3,332).
- **Mixed named and positional arguments:** `f(a: 1, x, y)`. Named arguments bind first and positional ones fill
  the rest in order, with the same swap protection.
- **`mutate` time budget** (240 s): partial results with a `W_SLOW` warning naming the functions whose mutants
  were not run, instead of no output at all (a brute-force test made `date_add` mutation testing exceed 10 min).
- `render` shows lambdas as `|x| ...`.

## v0.9: friction from the surface-syntax contestant

Motivation: round 2b (BENCHMARK.md). The surface syntax brought Axon within 9% of Rust's token count at 100%
correctness, but 11 of 24 tool runs failed because of tool bugs or language rules, not the contestant's logic.

- **Fix:** `mutate` and `render` crashed on inferred loop-variable types (`_`) produced by the surface
  translator. Every command is also wrapped so that unexpected failures become a JSON `E_INTERNAL` diagnostic,
  never a Python traceback.
- **No reserved identifiers in `.axs`:** names that collide with core builtins (`rem`, `len`, `max`, `set`, ...)
  are renamed internally, for variables, parameters, named arguments and functions.
- **Scoping as users expect:** redeclaring a name of the same or an enclosing *source* scope is still an
  error, but sibling scopes (match arms, separate loops, if/else branches) may reuse names. Scopes are tracked in
  the parser, so code the translator copies into branches no longer causes false conflicts.
- **`break`, `continue`, and `return` from nested loops**, translated with exit flags. `for` loops now increment
  at the start of each iteration, so `continue` can't skip the increment.
- A block-ending statement (`if c { ... }`) may be followed by another statement on the same line.
- **Quieter, more useful testing:**
  - property tests skip internal helpers without contracts (they are tested through their callers);
  - a failing `a == b` test reports `got`/`expected`, and the first failing part of an `&&` chain;
  - `test` and `mutate` print only what needs attention (`--full` for everything).
- `is_alnum`; SURFACE.md now states the string model (code points), the strict `parse_int` rules (leading zeros
  allowed) and ASCII-only predicates.
- New example `examples/control_flow.axs`. All examples pass in the interpreter, in differential tests against
  Rust, and as Rust test suites.
- Benchmark round 2b results archived in `benchmark/results/round2-surface/`; the benchmark scripts support an
  `axon-s` workspace.

## v0.8: easier to write (surface syntax)

Motivation: asked whether Axon was easier to write, the honest answer was no. Prefix syntax, no standard
library and per-loop ceremony cost about 2× the tokens of Rust. These changes target exactly those costs.

- **Surface syntax** (`axon_surface.py`, `.axs` files, guide in SURFACE.md):
  - `let`/`var`, assignment (`=`, `+=`, `xs[i] = e`, `xs.push(e)`), `if`/`else if`, `match` (statements or
    expressions), `while` (optional `invariant`/`decreases`), `for i in a..b`, `for x in xs`, `return`
    (also inside loops);
  - infix operators with `/ %` truncating like Rust, method calls `x.f(...)`, named arguments `f(a: 1)`;
  - lambdas `|x| ...`, list literals, character literals, records `type P { x: Int }` with `p.x`, `forall`/`exists`.
  - It translates to the unchanged core: SSA for variables, the verified `loop` for loops, and dependency slicing
    so each loop variable's next value only contains the statements it depends on.
  - Diagnostics carry surface line numbers, contracts are printed in surface notation, and fixes are written as
    surface code.
- **Core additions:**
  - `(Option T)` with `Some`/`None`;
  - unknown element types (`(nil ?)`, `(None)`) fixed by context;
  - inferred loop-variable types (`_`), refined from `next` values;
  - lambdas for `map`/`filter`/`fold`/`any`/`all`/`count`/`position` (effects flow to the call);
  - record field access and constructors named like their type;
  - a generic library: `contains`, `find`, `sort`, `reverse`, `sum`, `chars`, `split`, `join`, `trim`,
    `starts_with`, `ends_with`, `upper`, `lower`, `parse_int`, `is_digit`/`is_alpha`/..., `to_str`,
    `unwrap_or`, `is_some`, `is_none`, `abs`, `range(a, b)`;
  - `len`/`get`/`slice`/`+`/`<` on strings.
- **Relaxed named arguments:** positional calls are allowed when same-typed arguments are variables named like
  their parameters, or literal constructor values in tests.
- **Inferred ceremony:** `while` termination measures from the condition; element types of `var xs = []` from
  `push`/`set`.
- **Rust backend:** all of the above (closures for lambdas, `Option<T>`, string overloads). A last assignment
  becomes the loop's next value directly, and `let` values count as borrows in the move analysis, so the
  surface insertion sort runs in Vec mode, **on par with C** (0.25 s vs 0.33 s at N=50,000).
- **Verified:** the new examples `surface.axs` and `surface_more.axs`; all 8 example files pass in the
  interpreter, in differential tests against compiled Rust (1,675 cases, 0 mismatches), and as Rust test suites.

## v0.7: benchmark, round 2 and conclusions

- **Round 2**: 7 novel, specification-dense tasks (dates, CSV, SemVer, glob, FIFO accounting, strict Roman
  numerals, word wrapping), 1,078 hidden cases, references cross-checked against Python's `csv` and `fnmatch`.
  Result: **100% for plain Rust, Rust + tools and Axon v0.6** again. Plain Rust: 8 tool runs and 78 s. Axon:
  21 runs and about 2× the implementation tokens. The rust-tools contestant was interrupted by a session restart
  after finishing its solutions (scored as they stood).
- **Hidden-test strength** (`benchmark/test_strength.py`): 92% of single-point mutants of the round-2 solutions are
  rejected by the hidden tests, so the perfect scores are not an artifact of weak tests.
- **Conclusion** (BENCHMARK.md): on small, well-specified tasks this model makes no bugs in any setup, so
  verification is pure cost and Axon is the most expensive option. The case for Axon now rests on maintenance at
  scale (large codebases, refactoring, ambiguous specs), which needs a different benchmark before further
  investment in the language.
- The benchmark scripts select the task set via `BENCH_TASKS=tasks2`; contestant workspaces include
  `examples/v06.ax`.

## v0.6: the first user's feedback

Motivation: the Axon contestant in benchmark round 1, a model writing Axon for the first time, reported concrete
friction and a bug (see BENCHMARK.md). Its top requests are implemented:

- **Bug fix:** `test` ran unit tests that called functions which had failed type checking, so the interpreter
  crashed with a Python traceback. Such tests are now reported as `skipped`, with the broken callee named. Any
  unexpected interpreter failure becomes `E_INTERNAL`, never a traceback.
- **Syntax sugar:** `(let ((a x) (b y)) body)` (sequential bindings), and `(cond (c e)... (else e))` with a
  mandatory `else`. Both are desugared at load time, so every backend supports them.
- **Variadic** `+`, `*`, `and`, `or`.
- **Builtins:** `pop`, `last`, `slice`, `quot`/`rem` (truncating division), `code` (character code),
  `str-index-of`, `str-trim`. All are in the Rust backend; `pop` also works in Vec mode.
- **Controllable property testing:**
  - a `(domain (param LO HI))` clause;
  - a time limit per case (2 s) and per function (30 s), with `W_SLOW` naming the slow input;
  - progress on stderr.
- **Actionable output:**
  - every JSON result starts with a one-line `summary`;
  - mutation survivors are source snippets (`(< n 0) -> (<= n 0)`); literal mutations show the enclosing form;
  - named arguments are not required for all-literal calls inside `(test ...)`.
- New example `examples/v06.ax`. Verified: 480 differential cases, all examples pass in the interpreter and as
  compiled Rust.

## v0.5: benchmark, round 1

Motivation: the recommendation from the "is Axon worth it?" discussion: measure, rather than speculate, whether
an LLM writes better code in Axon than in Rust or Rust with verification tools.

- **Benchmark infrastructure** in `benchmark/`:
  - `tasks.py`: 12 tasks, each with a specification, signatures, a Python reference implementation and an
    edge-case-heavy generator.
  - `setup_workspaces.py`: contestant workspaces, with a logging `./check` wrapper.
  - `harness.py`: hidden-test scoring. Both languages are compiled to Rust, with assertions and overflow
    checks on and per-case isolation.
  - `analyze.py`: the metrics.
- **Round 1 results** (see BENCHMARK.md): plain Rust, Rust + proptest/clippy/cargo-mutants, and Axon (learned
  from SPEC.md only) all scored **100%** of 1,698 hidden cases. That's a ceiling effect, so correctness can't
  discriminate on classic tasks. Cost differed strongly: plain Rust 70 s and 12 tool runs; Rust + tools 447 s;
  Axon 888 s with 2.2× the implementation tokens.
- **First-hand feedback** from the Axon contestant is recorded in BENCHMARK.md and drives v0.6.
- Raw data (solutions, attempt logs, confidence, scores, hidden cases) in `benchmark/results/round1/`.

## v0.4: strings, quantifiers, min/max

Motivation: preparing a benchmark of logic-heavy tasks (parsers, text processing) showed that Axon could not even read a character from a string, and that contracts over lists needed hand-written helper loops.

- **String builtins** (Unicode code points, never bytes; every partial operation has a checked precondition): `str-len`, `str-code`, `str-char`, `str-from-code`, `str-sub`, `str-split`, `str-join`, `str-to-int` (strict: returns `(List Int)`, empty when invalid), `str-lt`.
- **`forall` / `exists`** over an integer range, `(forall (i LO HI) BODY)`, with a pure body. Contracts like "sorted" are now one line instead of a helper function.
- **`min`, `max`.**
- **Quoting fix:** diagnostics and `show` printed non-ASCII characters as JSON escapes (`\u00e9`), which the Axon lexer reads differently, so a pasted fix would silently change the string. A single `ax_quote` now matches the lexer exactly (only `\\ \" \n \t` are escapes), and the Rust runtime quotes strings the same way.
- The property-test string generator now includes non-ASCII text, quotes, backslashes, tabs and numeric strings.
- All of it is supported by the Rust backend (O(1) indexing for ASCII strings, `(lo..hi).all(..)` / `.any(..)` for quantifiers).
- New example `examples/strings.ax`. Verified: 600 differential cases (interpreter vs Rust), 0 mismatches; all earlier examples still pass.

## v0.3.1: generated sort on par with C

Motivation: the v0.3 benchmark showed the generated insertion sort 10× slower than C.

- **`set` builtin**, `(set xs i v)`: a persistent update, in place in Rust when the list is uniquely owned. `binsearch.ax`'s `sort` is now the same shifting insertion sort as the C version (and the interpreter's sort got 30× faster too: 337 s → 10.8 s).
- **Sharper move analysis:** a nested loop's initial values count as a single use, and moves are decided per statement within a loop iteration (`with`/`next`).
- **Vec mode:** list loop variables that are only borrowed (`get`/`len`) or threaded through `set`/`push` become plain `Vec<T>` inside the loop, unwrapped once on entry and wrapped once on exit. This removed the last 5× (refcount checks and double indirection per access).
- **Helpers** `#[inline(always)]`, with panic paths in a `#[cold]` function.
- **Result:** sort at N=5000: 0.036 s → 0.0022 s (C: 0.0032 s; hand-written safe Rust: 0.0026 s). At N=50,000: generated 0.229 s, hand-written Rust 0.239 s, C 0.306 s.
- **Verified:** 700 new adversarial differential cases for Vec mode (2,900 total, 0 mismatches); all Rust tests pass.
- **Mutation testing caught regressions from the rewrite:** removing `insert` silently left `contains`, `is-sorted` (pairs at odd positions) and the new `is-sorted-prefix` unchecked (score 0.96 → 0.91). Seven new tests restored 0.96; the 5 remaining survivors are equivalent.

## v0.3: Rust backend

Motivation: discussion of why so many people use AI to rewrite code in Rust. The conclusion: Rust's strict compiler acts as a verifier for AI-written code, and Rust brings performance and an ecosystem. Axon is stricter where it matters for LLMs but slow and isolated, so it should **target** Rust rather than compete with it.

- **`axon.py rust FILE OUTDIR`** ([axon_rust.py](./axon_rust.py)) generates a Cargo crate: `Int` → `i64` with overflow checks in release, lists → `Rc<Vec<T>>`, sum types → enums, `fail` → `Result` + `?`, contracts → `ax_check!` (debug / `--features contracts`), `(test ...)` → `#[test]`, a content hash in every doc comment, and `rustfmt` formatting.
- **Ownership:** last-use moves plus `Rc::make_mut` make `push` update in place ("functional but in place"). No `unsafe`, no lifetimes.
- **Differential tester** [tools/difftest.py](./tools/difftest.py): 2,200 random cases interpreter vs Rust, 0 mismatches.
- **Benchmark** [bench/](./bench): the generated binary search matched C (0.032 s vs 0.059 s for 1M searches); the sort is 10× slower than C because of how the Axon algorithm is written; compiled Rust is about 19,000× faster than the interpreter at equal workload.
- **Fix:** running `axon.py` as a script now registers itself as module `axon`, so the backend shares the loaded type tables.
- The C bug that silently returns `5` now panics in generated Rust with the `get` precondition message.

## v0.2: "make the author less error-prone"

Motivation: after the binary-search case study, the question was *"what would still make an LLM write wrong code in Axon?"* The answer, ranked by impact, became items 1–5 below.

### 1. Mutation testing: `axon.py mutate`
- **Why:** contracts that check almost nothing look exactly like contracts that check everything. `gcd`'s only postcondition was `(>= result 0)`.
- **What:** single-point mutants of each function body (arithmetic, comparison, logic, equality, literals, branch swap). Each mutant is judged by the contracts, the unit tests and the property tests of all transitive callers. Survivors are reported with path and description.
- **Found:** `fizz` at 0.33 (fixed with 4 tests → 1.0), and `is-permutation` never tested on inputs it should reject (fixed with negative tests). The remaining survivors in `binsearch.ax` are all equivalent mutants. Overall: 0.96.

### 2. Coverage warning: `W_WEAK_COVERAGE`
- **Why:** in v0.1, `bsearch` property tests "passed" while rejecting most random inputs (random lists are rarely sorted). I noticed by accident.
- **What:** `test` warns when > 90% of generated inputs are rejected by `requires`, or fewer than 300 valid cases are found.
- **Found:** `bsearch-range` in the recursive port.

### 3. Named arguments, required for same-typed parameters
- **Why:** swapping two arguments of the same type (`lo`/`hi`, `xs`/`ys`) type-checks, and it is one of the most frequent LLM bugs.
- **What:** `(f :name value ...)` in any order. `E_NAMED_REQUIRED` for positional calls to callees with two or more parameters of the same type; the `fix` contains the full rewritten call. Hashing is call-style independent.
- **Impact:** 23 call sites in the examples needed fixing. The new `buggy.ax` BUG 5 shows how the rewrite exposes a swapped `lo`/`hi`.

### 4. Sum types and exhaustive `match`
- **Why:** `bsearch` returned `-1` for "not found", a sentinel nothing forces callers to check.
- **What:** `(type Name (Ctor (field Type)...)...)`, constructors called like functions, and `match` that must cover every constructor exactly once, with **no catch-all**. New codes: `E_NONEXHAUSTIVE`, `E_REDUNDANT_CASE`. Recursive types and property-test generators are supported.
- **Impact:** `bsearch` now returns `(type Found (At (index Int)) (Missing))`. The new `buggy.ax` BUG 6 shows a missing case.

### 5. `axon.py context FILE FN`
- **Why:** before editing a function, I need its callees' contracts, not their bodies or the whole file.
- **What:** prints the types involved, the callee headers (transitively through contracts), FN's full definition and its callers, as Axon text. Callees without `ensures` include their body, because the body is then their only spec.
- **Measured:** `sort` 257 lexemes vs 1,327 for the file (5.2×); `bsearch` 470 (2.8×).

### Other
- The renderer shows types, `match` and named calls.
- `run` still takes positional CLI arguments.
- `E_INTERNAL` replaces a silent fall-through in the interpreter.

## v0.1.2: verified loops (binary-search case study, round 2)
- **Why:** recursion limited inputs to the stack depth (`sum` failed at 5,000 elements), and hangs were detected only after 3,000 calls.
- **What:** `(loop (vars ...) (invariant ...) (decreases ...) (until ...) (with ...) (next ...) (result ...))`, running in constant stack. A mandatory measure gives `E_DECREASES` at the first stuck iteration; invariant failures give `E_INVARIANT`. The `with` clause was added because binary search otherwise repeats `mid` three times.
- Also: the `range` builtin; values truncated in diagnostics (a depth error once contained three copies of a 5,000-element list); a clearer `E_DEPTH` message ("non-terminating or too deep").
- **Finding:** loops did not shorten the code (546 vs 450 lexemes). They buy safety, not brevity.

## v0.1.1: binary-search case study, round 1
- Ported binary search and insertion sort from C, with both classic C bugs planted.
- `E_DEPTH` now blames the function that dominates the call stack, with `recent_calls`, instead of whichever function hit the limit.

## v0.1: initial prototype
- S-expression syntax; mandatory types, effects and contracts in function headers.
- Type and effect checker with JSON diagnostics (code, AST path, fix).
- Interpreter with runtime contract checks; property testing of every function.
- Content hashing with names excluded; duplicate detection.
- Optional human-readable renderer.
