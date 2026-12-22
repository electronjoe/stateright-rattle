# Benchmarks

Measured on 22 December 2026 on a cloud machine with 4 virtual CPUs and 15 GB of memory, against Stateright-TL `v0.4` and
Stateright Frontends `v0.4.0` built with `cargo build --release` (Rust 1.97.0). Rattle programs were built with
`tools/build.py -O`. One program ran at a time. Memory is the peak resident size. Both versions run the same model.

## Large models, 4 threads

| Model | Distinct states | Rust | Rattle | Rust memory | Rattle memory | Runs |
|---|---|---|---|---|---|---|
| Two-phase commit, 9 managers, depth-first | 10,340,352 | 15.0 s | 10.4 s | 153 MB | 182 MB | 3, median |
| Two-phase commit, 10 managers, depth-first | 61,515,776 | 104.1 s | 75.4 s | 1,193 MB | 1,236 MB | 1 |
| Paxos, 4 clients, breadth-first | 2,372,188 | 15.5 s | 4.2 s | 1,747 MB | 1,457 MB | 2, mean |
| Paxos, 4 clients, depth-first | 2,372,188 | 5.6 s | 3.1 s | 44 MB | 61 MB | 2, mean |
| Raft, 3 servers, depth 11, breadth-first | about 4,127,000 | 33.6 s | 5.0 s | 4,486 MB | 3,452 MB | 2, mean |
| Raft, 3 servers, depth 12, breadth-first | 16,288,656 | out of memory | 21.5 s | over 12,866 MB | 12,137 MB | 1 |

With a depth limit and several threads, both versions visit slightly different numbers of states from run to run.
The Rust programs' times are rounded up to whole seconds, since their reporter polls once a second.

## One CPU

Here all counts are equal. Each time is the mean of 2 runs.

| Model | Distinct states | Rust | Rattle | Rust memory | Rattle memory |
|---|---|---|---|---|---|
| Two-phase commit, 9 managers | 10,340,352 | 29.1 s | 23.8 s | 165 MB | 165 MB |
| Paxos, 4 clients, breadth-first | 2,372,188 | 21.5 s | 10.2 s | 1,758 MB | 1,400 MB |
| Raft, 3 servers, depth 10 | 1,062,112 | 6.1 s | 3.9 s | 2,195 MB | 1,565 MB |

## Temporal logic

F G p with strong fairness on a binary tree, from the original's `examples/scale.rs`, on one thread. The last row
is CPU time of `stateright-engine` for four queries, where the Rattle engine also certifies each verdict.

| Input | Rust | Rattle | Rust memory | Rattle memory |
|---|---|---|---|---|
| 2,000,000 states (mean of 2) | 11.3 s | 1.4 s | 2,467 MB | 819 MB |
| 10,000,000 states (1 run) | 52.8 s | 9.0 s | 11,996 MB | 4,087 MB |
| `stateright/1`, 1,500,000 states (1 run) | 14.6 s | 4.7 s | 1,835 MB | 1,210 MB |

## Why they differ

These are differences in data structures more than in languages.

- *Depth-first.* Both keep only an 8-byte fingerprint of each visited state. Rust copies the path into each pending state.
  Here each thread has one path, since the parent of every pending state is on it (`Spine` in `checker/src/table.rt`).
- *Breadth-first.* Rust copies paths here too, and many states are pending at once. Rattle keeps the step that led to each
  visited state instead, 24 bytes with the fingerprint. With 4 threads the Rust programs also use about twice the CPU
  time that they need on one, so their threads get in each other's way.
- *Temporal logic.* Rust expands the formula again for each edge of the product and allocates each node by itself. Rattle
  keeps the expansions and uses flat arrays.

## Depth-first search with and without steps

Until 22 December 2026 the depth-first search kept those steps as well. Dropping them, on the same machine:

| Model | Time before | Time now | Memory before | Memory now |
|---|---|---|---|---|
| Two-phase commit, 10 managers, 4 threads (1 run) | 83.5 s | 75.4 s | 3,288 MB | 1,236 MB |
| Two-phase commit, 9 managers, 4 threads (median of 3) | 10.1 s | 10.4 s | 441 MB | 182 MB |
| Two-phase commit, 9 managers, 1 CPU (mean of 2) | 25.4 s | 23.8 s | 421 MB | 165 MB |
| Paxos, 4 clients, 4 threads (mean of 2) | 3.4 s | 3.1 s | 131 MB | 61 MB |

Times of the same program vary by up to about 25% between runs, so only the memory differs for certain.

## Reproduce

```sh
tools/build.py -O
bin/two-phase check 10            # cargo run --release --example 2pc check 10
bin/paxos check 4                 # cargo run --release --example paxos check 4, and check-dfs
bin/raft check 3 11               # cargo run --release --example raft check 3 11
bin/temporal-bench 10000000 1     # scale.rs: 10000000 ram 1 1 ltl
```

Use `taskset -c 0` for one CPU. Raft at its default depth of 12 takes more than 12 GB.
