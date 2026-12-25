"""The outside world as a value the tools control (v0.96, SPEC §5.1).

A program reaches the clock, randomness, files and the network only through the operations in
`axon.WORLD`. Who answers them depends on who runs the program:

- `Calm`: unit tests. An empty file system, a clock that ticks 1 ms per call, a fixed random sequence, no
  network. The compiled Rust tests use the same one.
- `Seeded`: property tests and `diff`. Answers are arbitrary but a function of the seed, the operation, its
  arguments and how often it was made, so one more call of one kind does not change the others.
- `Real`: `axon.py run`, with `fs` and `net` only if `--allow` names them.
- `Recorder` keeps what another world answered; `Replay` gives exactly those answers again.
"""
import json, random, time

import axon as A
from axon import AxError

M64 = 2**64 - 1


def show_call(op, args, result):
    return f"{op}({', '.join(A.dshow(a) for a in args)}) -> {A.dshow(result)}"


class World:
    def __init__(self): self.log = []

    def call(self, op, args, path):
        r = self.answer(op, args, path)
        self.log.append((op, list(args), r))
        return r

    def end(self): pass

    def shown(self, limit=20):
        out = [show_call(*c) for c in self.log[:limit]]
        return out + ([f"... {len(self.log) - limit} more"] if len(self.log) > limit else [])

    def changes(self):
        """What the program did to the outside, as opposed to what it asked."""
        return tuple(show_call(*c) for c in self.log if c[0] == "write_file")


def option(x): return A.NONE() if x is None else A.SOME(x)


class Calm(World):
    def __init__(self):
        super().__init__()
        self.clock, self.state, self.files = 0, 0, {}

    def answer(self, op, args, path):
        if op == "now_ms": self.clock += 1; return self.clock
        if op == "random_int": return args[0] + self.next64() % (args[1] - args[0] + 1)
        if op == "read_file": return option(self.files.get(args[0]))
        if op == "write_file": self.files[args[0]] = args[1]; return True
        return option(None)

    def next64(self):  # splitmix64, as in the Rust runtime
        self.state = (self.state + 0x9E3779B97F4A7C15) & M64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)


class Seeded(World):
    def __init__(self, seed):
        super().__init__()
        self.seed, self.count, self.files, self.clock = seed, {}, {}, None

    def answer(self, op, args, path):
        key = (op, *args) if op in ("read_file", "http_get") else (op,)
        k = self.count[key] = self.count.get(key, 0) + 1
        r = random.Random(repr((self.seed, key, k)))
        text = lambda p_none: None if r.random() < p_none else A.gen("Str", r)
        if op == "now_ms":
            if self.clock is None: self.clock = r.choice([0, 1, 1_700_000_000_000, r.randint(0, 2**41)])
            else: self.clock += r.choice([0, 1, 17, 1000, 60_000, 86_400_000])
            return self.clock
        if op == "random_int": return r.choice([args[0], args[1], r.randint(*args), r.randint(*args)])
        if op == "read_file":
            if args[0] not in self.files: self.files[args[0]] = text(0.4)
            return option(self.files[args[0]])
        if op == "write_file":
            if r.random() < 0.2: return False
            self.files[args[0]] = args[1]
            return True
        return option(text(0.4))


def for_input(args):
    """The world of one property-test case: the same input always meets the same world."""
    return Seeded(" ".join(A.vshow(a) for a in args))


class Real(World):
    def __init__(self, allow=()):
        super().__init__()
        self.allow = {"clock", "random", *allow}

    def answer(self, op, args, path):
        effect = A.WORLD[op][2]
        if effect not in self.allow:
            raise AxError("E_CAPABILITY", f"'{op}' needs the capability '{effect}', which this run does not have", path,
                          fix=f"axon.py run ... --allow {effect}")
        if op == "now_ms": return time.time_ns() // 1_000_000
        if op == "random_int": return random.SystemRandom().randint(*args)
        try:
            if op == "read_file":
                with open(args[0], encoding="utf-8", newline="") as fh: return option(fh.read())
            if op == "write_file":
                with open(args[0], "w", encoding="utf-8", newline="") as fh: fh.write(args[1])
                return True
        except (OSError, ValueError): return False if op == "write_file" else option(None)
        return option(http_get(args[0]))


def http_get(url, limit=10_000_000):
    import urllib.request
    if not url.startswith(("http://", "https://")): return None
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            body = r.read(limit + 1)
            return None if len(body) > limit else body.decode("utf-8", "replace")
    except (OSError, ValueError): return None


class Recorder(World):
    def __init__(self, inner):
        super().__init__()
        self.inner = inner

    def answer(self, op, args, path): return self.inner.call(op, args, path)

    def save(self, path, **about):
        plain = lambda v: (v.fields[0] if v.fields else None) if isinstance(v, A.Con) else v
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, **about, "calls": [{"op": o, "args": a, "result": plain(r)} for o, a, r in self.log]},
                      fh, indent=1, ensure_ascii=False)
            fh.write("\n")


class Replay(World):
    """Fails on the first call that differs from the recording, and at the end if calls are missing."""

    def __init__(self, path):
        super().__init__()
        self.path, self.at = path, 0
        try:
            with open(path, encoding="utf-8") as fh: d = json.load(fh)
            self.calls = [self.checked(c) for c in d["calls"]]
            if d["version"] != 1: raise ValueError("unknown version")
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise AxError("E_REPLAY", f"cannot use the recording '{path}': {e}", fix="record it with `axon.py run ... --record FILE`") from None

    @staticmethod
    def checked(c):
        op, args, r = c["op"], c["args"], c["result"]
        argt, ret, _ = A.WORLD[op]
        ok = {"Int": lambda v: type(v) is int and A.I64_MIN <= v <= A.I64_MAX, "Str": lambda v: isinstance(v, str),
              "Bool": lambda v: isinstance(v, bool), ("Option", "Str"): lambda v: v is None or isinstance(v, str)}
        if len(args) != len(argt) or not all(ok[t](a) for t, a in zip(argt, args)) or not ok[ret](r):
            raise ValueError(f"a call of '{op}' does not fit its type")
        return op, args, option(r) if ret == ("Option", "Str") else r

    def answer(self, op, args, path):
        want = self.calls[self.at] if self.at < len(self.calls) else None
        made = f"{op}({', '.join(A.dshow(a) for a in args)})"
        if want is None or (want[0], want[1]) != (op, list(args)):
            was = f"{want[0]}({', '.join(A.dshow(a) for a in want[1])})" if want else "the end of the recording"
            raise AxError("E_REPLAY", f"call {self.at + 1} to the outside is {made}, but the recording has {was}", path,
                          fix="the program talks to the outside differently than when it was recorded: a bug, or record it again")
        self.at += 1
        return want[2]

    def end(self):
        if self.at < len(self.calls):
            raise AxError("E_REPLAY", f"the program made {self.at} of the {len(self.calls)} recorded calls; the next one is "
                          + show_call(*self.calls[self.at]), fix="a call was lost, or record it again")
