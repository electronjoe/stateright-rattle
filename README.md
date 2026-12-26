# Stateright in Rattle

A model checker for distributed systems, written in [Rattle](https://github.com/anthropics/rattle), a language
with Rust's syntax and machine-checked proofs. You describe a protocol as states and actions. The checker
explores every reachable state and returns either a verdict or a counterexample that you can replay.

This is a from-scratch port of [Stateright-TL](https://github.com/ANRGUSC/stateright-tl) and of the engine side
of [Stateright Frontends](https://github.com/ANRGUSC/stateright-frontends) `v0.4.0`. The Go, C, C++, Java,
Python and JavaScript clients of the latter work with these engines unchanged.

**What the port adds is proof.** The search is ordinary code and isn't trusted. Before one of the engines or `frontend/` reports
a verdict of a supported kind, a small [proved kernel](kernel/) checks it against the client's own transitions, and
refuses it if it doesn't hold. [Proofs](docs/proofs.md) says exactly which verdicts that covers, and what you still trust.

## Start

You need x86-64 Linux, git, curl, zstd and Python 3.

```sh
tools/setup.sh        # Rattle and Bazel, into .toolchain/ (about a minute)
tools/build.py -O     # programs, into bin/ (about a minute)
bin/retry
```

`examples/retry` asks whether a sender always delivers over a link that can drop packets:

```rust
let sender = Model::new(vec![false], |done| {
    if *done { vec![] } else { vec![("lose".to_string(), false), ("deliver".to_string(), true)] }
});
let done = atom("received", |s| *s);
let send = step("delivery", |_, action, _| action == "deliver");
let properties = vec![
    ltl("always arrives", done.eventually(), &[]),
    ltl("fair delivery", done.eventually(), &[weak(&send)]),
    ctlstar("can always arrive", done.eventually().exists().always().forall()),
];
let report = sender.check(&properties, &Options::new()).unwrap();
```

```text
always arrives: Violated
    then forever: [Hop { slot: 0, action: "lose", to: false }]
fair delivery: Verified
can always arrive: Verified
```

## From another language

Install a client of [Stateright Frontends 0.4.0](https://github.com/ANRGUSC/stateright-frontends/tree/v0.4.0) and put
this repository's `bin/` first on `PATH`. See [the protocol](docs/protocol.md).

## Pick a checker

| You have | Use |
|---|---|
| A model as closures, and temporal properties | [`frontend/`](frontend/src/lib.rt) |
| A `Model` type, with exact graphs, LTL, CTL, CTL\*, fairness, refinement | [`stateright/`](stateright/src/temporal.rt) |
| A large state space, threads, symmetry or simulation | [`checker/`](checker/src/lib.rt), which tells states apart by a 64-bit fingerprint |
| Actors that exchange messages | [`actors/`](actors/src/lib.rt) |
| A recorded history to check for linearizability or transaction anomalies | [`semantics/`](semantics/src/lib.rt) or `bin/stateright-history` |

[`examples/`](examples/) has two-phase commit, Paxos, Raft, registers and more, such as `bin/paxos check 2`.

`Terminal` mode stutters only at dead ends, and `Tlc` mode at every state, as TLC does. In the engines and exact
graphs, a run that hits a limit gives `Inconclusive`, never a pass. The checkers in `checker/` follow the original
instead: after a limit you set, their assertions cover only what was explored. Ask `is_exhaustive()`.

## How it is checked

The Rust comparison engine uses the [pinned commit](tests/stateright-tl.rev) on
[Stateright-TL’s development branch](https://github.com/ANRGUSC/stateright-tl/tree/temporal).
To advance the comparison, update that file with the full commit ID and rerun `tests/reference.sh`.
The six clients still come from Stateright Frontends 0.4.0.

- Every verdict of the engines agrees with the Rust originals on thousands of random graphs, formulas and histories, and
  each counterexample is checked independently. The scripts are `tests/differential*.py`.
- The originals' own client suites run unmodified (`tests/clients.py`), with Rattle as a seventh language.
- State counts of the examples equal the published ones, such as 16,668 for Paxos with two clients.

```sh
tools/test.py         # this repository's tests
tests/reference.sh    # fetches and builds the originals, for the two kinds below
tests/clients.py
tests/differential.py --reference .reference/frontends/engine/target/release/stateright-engine
tools/prove.sh        # every proof: slow the first time, see docs/toolchain.md
```

## Speed and memory

Compared with the Rust originals on the same models, with 4 CPUs and 15 GB of memory:

| Model | Distinct states | Rust | This port | Rust memory | Port's memory |
|---|---|---|---|---|---|
| Two-phase commit, depth-first | 61.5 million | 104 s | 75 s | 1.19 GB | 1.24 GB |
| Raft, breadth-first | 4.1 million | 34 s | 5.0 s | 4.5 GB | 3.5 GB |
| Paxos, breadth-first | 2.4 million | 15.5 s | 4.2 s | 1.7 GB | 1.5 GB |
| LTL with strong fairness, 1 thread | 10 million | 53 s | 9.0 s | 12.0 GB | 4.1 GB |

These are one or two runs each, and times vary by up to about 25%. On one CPU the searches are 1.2 to 2.1 times as fast as
in Rust. The gains come mostly from different data structures and not from the language.
[Benchmarks](docs/benchmarks.md) has all results, the reasons and the commands.

## Not ported

The Explorer web UI and the UDP actor runtime are planned next. Disk-backed search, the Lean certificates, the
Malachite case study and the papers aren't planned. In Rattle a panic ends the process, so a model that panics takes
its checker with it.

## License

[MIT](LICENSE). The port follows Stateright and Stateright-TL (MIT) and Stateright Frontends (BSD-3-Clause), whose
notices are in [licenses/](licenses/).
