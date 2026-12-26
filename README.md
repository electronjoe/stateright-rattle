# Stateright in Rattle

A model checker for distributed systems, written in [Rattle](https://github.com/anthropics/rattle), a language
with Rust's syntax and machine-checked proofs. You describe a protocol as states and actions. The checker
explores every reachable state and returns either a verdict or a counterexample that you can replay.

This is a port of [Stateright-TL](https://github.com/ANRGUSC/stateright-tl) and of the engine side
of [Stateright Frontends](https://github.com/ANRGUSC/stateright-frontends) `v0.4.0`. The Go, C, C++, Java,
Python and JavaScript clients of the latter work with these engines unchanged.

**How much does the kernel check?** On the 2,000-case regression workload it confirms all 19,713
decisive engine verdicts, including 5,301 CTL\* verdicts. The other 2,287 are inconclusive. A
certificate that exceeds its budget leaves the verdict out of the `certified` count. A rejected
certificate is an error. [Proofs](docs/proofs.md) explains the limits, the checks for history reports,
the optional checks for classic reports and disk graphs, and which code remains trusted.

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
| Threads, symmetry, simulation or progress reports | [Classic checkers](docs/checker.md), which identify states by 64-bit fingerprints |
| Actors that exchange messages | [Actor models](actors/src/lib.rt) and the [UDP runtime](docs/actors.md) |
| A model to explore interactively | [Explorer](docs/explorer.md) with actor diagrams and trace import |
| More reachable states than fit in RAM | [Restartable disk search](docs/disk.md) |
| An independent LTL result | [Lean Lasso and dual-backend checks](docs/lasso.md) |
| Evidence for a branching-time result | [CTL and CTL* examples](docs/temporal-examples.md) |
| A recorded history to check for linearizability or transaction anomalies | [`semantics/`](semantics/src/lib.rt) or `bin/stateright-history` |

[`examples/`](examples/) has two-phase commit, Paxos, Raft, registers and more, such as `bin/paxos check 2`.

`Terminal` mode stutters only at dead ends. `Tlc` mode adds a stutter at every state.
An exact search interrupted by a limit reports `Inconclusive`. A [partial graph](docs/semantics.md)
can still supply a witness or a counterexample. For a classic search, use the report's
`verdict(name)` and `status()` to distinguish resolved properties from unknown ones.

## How it is checked

The [comparison baseline](tests/stateright-tl.rev) is a specific commit on
[Stateright-TL’s temporal branch](https://github.com/ANRGUSC/stateright-tl/tree/temporal).
The six frontend clients stay at 0.4.0. [Parity and reproduction](docs/parity.md) explains
how to advance the baseline and run both repositories with the same Lean worker.

The [test inventory](tests/parity.tsv) covers all 322 Rust tests, eight fault groups
and 42 documentation tests at this revision. Nine panic cases have partial coverage.
Rattle terminates on panic, so a child process can verify the diagnostic but cannot
test unwinding, recovery of typed payloads or post-panic joins.

```sh
tools/test.py         # Rattle programs, expected failures, mock worker and inventory
tests/temporal_examples.py
tests/reference.sh    # Build the reference engines and frontend clients
tests/clients.py
tests/differential.py --reference .reference/frontends/engine/target/release/stateright-engine --count 2000
tests/differential.py --certification-only    # Coverage by query kind without a Rust build
tools/proof_inventory.py                     # Declared contracts by kernel at HEAD
tools/prove.sh                               # Machine-check the proofs, see docs/toolchain.md
```

## Speed and memory

In the [second serial comparison](docs/benchmarks-round-2.md), the same 16 workloads
took **28.7% less time** than the first optimized build. The sum of the medians
fell from 12.098 to 8.625 seconds. Peak RSS fell **16.6%**, from 536.8
to 447.5 MiB. Each build ran five times per workload on one CPU.
A direct comparison against `62372cc`, the baseline before the
[first round](docs/benchmarks.md), measured **53.6% less time** and
**28.7% lower peak RSS** across both rounds.

The following historical measurements used Stateright-TL v0.4, 4 CPUs and 15 GB of memory.

| Model | Distinct states | Rust | This port | Rust memory | Port's memory |
|---|---|---|---|---|---|
| Two-phase commit, depth-first | 61.5 million | 104 s | 75 s | 1.19 GB | 1.24 GB |
| Raft, breadth-first | 4.1 million | 34 s | 5.0 s | 4.5 GB | 3.5 GB |
| Paxos, breadth-first | 2.4 million | 15.5 s | 4.2 s | 1.7 GB | 1.5 GB |
| LTL with strong fairness, 1 thread | 10 million | 53 s | 9.0 s | 12.0 GB | 4.1 GB |

These are one or two runs each, and times vary by up to about 25%. On one CPU the searches are 1.2 to 2.1 times as fast as
in Rust. The gains come mostly from different data structures and not from the language.
[Benchmarks](docs/benchmarks.md) has all results, the reasons and the commands.

## Compatibility

Use fresh checkpoint files for Rattle's disk format. The Rust SQLite format is incompatible.
The [proof scopes](docs/proofs.md) differ between implementations. The upstream Rust-to-Lean
proof does not cover this port. The [parity notes](docs/parity.md) also track callback,
runtime and external integration differences.

## License

[MIT](LICENSE). The port follows Stateright and Stateright-TL (MIT) and Stateright Frontends (BSD-3-Clause), whose
notices are in [licenses/](licenses/).
