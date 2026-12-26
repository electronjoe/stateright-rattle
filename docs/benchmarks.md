# Benchmarks

In the [second serial comparison](benchmarks-round-2.md), the same 16 workloads
took **28.7% less time** than the first optimized build. The sum of the medians
fell from 12.098 to 8.625 seconds. Peak RSS fell **16.6%**, from 536.8
to 447.5 MiB.

## Serial performance comparison on 26 December 2026

The baseline is [62372cc](https://github.com/electronjoe/stateright-rattle/commit/62372cc973ef14b65bb4bd4a899d263bc07ad463).
The candidate is [00d6d02](https://github.com/electronjoe/stateright-rattle/commit/00d6d02bf4f83e34e987a810694b220e88ed8db4).
Both are Rattle builds of this repository. The older comparisons with Rust follow below.

**Wall time fell 34.7%**, from 18.086 to 11.808 seconds using the sum of the
16 medians. **Peak RSS fell 14.4%**, from 627.5 to 537.0 MiB. Paxos BFS set
both peaks. The largest individual RSS increase was 192 KiB for Paxos DFS.

Ten of 16 time medians fell by at least 30%. Raft changed least at 2.1%,
small enough to be timing noise. Across all 80 invocations of each build,
total elapsed time fell 35.0% from 91.751 to 59.619 seconds. The geometric
mean of the paired workload ratios was 0.406. The short CTL* cases have
more influence on this last measure.

### Results

Each time is the median of five fresh processes in milliseconds. RSS is the
highest resident set size of any of the five runs, in KiB. The final row adds
the medians and takes the maximum RSS across the suite. A negative change is faster.

| Workload | Baseline ms | Optimized ms | Change | Baseline KiB | Optimized KiB |
|---|---:|---:|---:|---:|---:|
| `two-phase-bfs` | 410.32 | 276.89 | -32.5% | 38,300 | 38,328 |
| `two-phase-dfs` | 2,698.07 | 1,395.77 | -48.3% | 22,332 | 22,416 |
| `paxos-bfs` | 5,436.43 | 4,187.02 | -23.0% | 642,516 | 549,904 |
| `paxos-dfs` | 3,947.50 | 2,640.17 | -33.1% | 23,528 | 23,720 |
| `raft` | 990.55 | 969.26 | -2.1% | 441,460 | 437,456 |
| `ring-safety` | 360.95 | 272.71 | -24.4% | 116,732 | 116,696 |
| `ring-dfs` | 449.96 | 118.41 | -73.7% | 391,676 | 227,980 |
| `ring-fair` | 647.03 | 522.52 | -19.2% | 270,476 | 190,880 |
| `ring-ltl` | 487.95 | 336.98 | -30.9% | 280,972 | 198,692 |
| `tree-ram` | 362.54 | 123.11 | -66.0% | 391,360 | 227,484 |
| `tree-dense` | 249.40 | 189.80 | -23.9% | 3,364 | 3,456 |
| `tree-disk` | 499.36 | 272.11 | -45.5% | 420 | 512 |
| `tree-fair-ltl` | 970.12 | 388.68 | -59.9% | 636,412 | 469,064 |
| `ctl-recovery` | 237.81 | 10.53 | -95.6% | 2,100 | 1,912 |
| `ctl-stability` | 212.64 | 2.90 | -98.6% | 2,100 | 2,040 |
| `histories` | 125.29 | 101.07 | -19.3% | 2,736 | 2,732 |
| **Suite** | **18,085.92** | **11,807.93** | **-34.7%** | **642,516** | **549,904** |

[All samples](benchmark-samples.json) give the baseline and candidate arrays
in that order for each workload. Each pair is elapsed nanoseconds and maximum
RSS in KiB. This makes it possible to check variation and apply other weightings.

### Method and limits

- The 16 workloads were chosen before optimization. The runner ran one child
  at a time on logical CPU 1 of an AMD EPYC 9V74 Linux host. The classic CLI
  obtains its worker count from CPU affinity. Both builds used Rattle
  `3237c1496` with `--unproved -O3`, the repository's optimized local build.
  Compilation and input generation are excluded. The proof run is separate.
- The runner alternated baseline first and candidate first on successive rounds.
  Each process included startup, model checking, output and exit. The small C
  parent measures elapsed time with `CLOCK_MONOTONIC` and peak RSS with
  `wait4`. Disk runs use temporary files. RSS excludes filesystem cache and
  temporary storage. The numbers describe warm runs on this host.
- The primary target is a 30% reduction in the sum of median times. Each case
  contributes one run at its stated size. Longer cases therefore matter more.
  As a second measure the geometric mean gives each case equal weight by ratio.
  The optional `--check` also rejects any workload whose peak RSS grows by
  more than the larger of 5% and 1 MiB. Small binaries can differ by several
  mapped pages. These limits apply to this comparison only.
- The harness compares output across builds and repetitions after removing
  progress and timings. It checks all 8,000 history results, the exact sequence
  of CTL* expansions and both certified verdicts. Ring programs expose timings
  and RSS only. They check state counts and reject inconclusive answers
  internally. The safety and LTL modes also assert the expected property result.
  A separate untimed run on both source trees also compared the complete
  printed graph statistics, verdicts and traces for ring DFS, fair eventuality
  and LTL. Both counterexamples replayed, and the fair one met its fairness
  constraint.

The [workload definitions](../tools/benchmark.py) include BFS and DFS with
seven and eight resource managers respectively, Paxos with three clients and
Raft with three servers to depth nine. The exact ring and tree graphs use
0.8 to 1.6 million states. Dense DFS uses 12 million. The disk tree uses
80,000. Both CTL* inputs have 1,000 states with advance and wait edges.
One query is verified and one refuted.

### What changed

- In single-worker searches the worker owns its visited index and publishes live counts.
  Multiple workers still share sharded indexes. Recognition of self-loops and
  rejection of duplicate successors preserve the count and index of each action.
- Two-phase commit applies and rolls back small state changes. The independent
  BFS fixture also recognizes repeated receipts. When a delivery only emits
  sends, the actor model delays copying the per-actor arrays until the search
  accepts the successor. Paxos check commands cache up to 64 deterministic
  local reactions per actor and reuse consistency results while the history
  is unchanged. The uncached model remains
  available. Both are tested across three network types.
- Exact exploration reuses scratch buffers and skips the second state table
  while hashes follow BFS numbers. A candidate slot is checked by equality.
  A collision or gap rebuilds the regular index. The disk backend also avoids
  rereading state metadata. Dense DFS uses a spare color for back-edge targets.
  If they all satisfy the goal, every cycle contains a goal state.
- LTL shares state-only letters and directly indexes small alphabets and
  dense pairs. CTL* reuses a product for all source states of a quantifier.
  Each concrete witness and the joint proof still go through the kernel.
  History and protocol parsing format errors only on failure.

### Correctness checks

All 23 Rattle test programs and ten frontend suites passed. Two differential
runs each agreed with their reference engine on all 2,000 cases. The temporal
comparison certified all 19,713 decisive answers and left 2,287 inconclusive.
All 5,000 history cases matched. The unchanged kernel targets passed
`tools/prove.sh --jobs=1 //kernel/...` using cached results. The
[proof boundary](proofs.md) excludes the optimized search code.

### Reproduce the paired run

Use a Linux checkout at the candidate revision with Git history, a C compiler,
Python 3 and the pinned Rattle toolchain. Run from the repository root.
The baseline predates `--jobs`, so build one folder per command there.

```sh
tools/setup.sh
old=$(mktemp -d)
git archive 62372cc973ef14b65bb4bd4a899d263bc07ad463 | tar -x -C "$old"
ln -s "$PWD/.toolchain" "$old/.toolchain"
targets="examples/temporal_bench examples/scale tests/temporal_bench tests/checker_bench"
targets="$targets examples/two_phase examples/paxos examples/raft engine history"
for target in $targets
do
    (cd "$old" && tools/build.py -O "$target") || exit 1
done
tools/build.py -O --jobs 1 $targets
tools/benchmark.py "$old/bin" bin --rounds 5 --check --save samples.json
```

The benchmark defaults to the first CPU available to the process. Use `--cpu 1`
when that CPU is available. The runner supports `--only` for investigations.
Run `tools/test.py --jobs 1` after measuring, since it rebuilds the two test
benchmarks without optimization.

## Historical comparison with Rust

Measured on 22 December 2026 on a cloud machine with 4 virtual CPUs and 15 GB of memory, against Stateright-TL `v0.4` and
Stateright Frontends `v0.4.0` built with `cargo build --release` (Rust 1.97.0). Rattle programs were built with
`tools/build.py -O`. One program ran at a time. Memory is the peak resident size. Both versions run the same model.

### Large models, 4 threads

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

### One CPU

Here all counts are equal. Each time is the mean of 2 runs.

| Model | Distinct states | Rust | Rattle | Rust memory | Rattle memory |
|---|---|---|---|---|---|
| Two-phase commit, 9 managers | 10,340,352 | 29.1 s | 23.8 s | 165 MB | 165 MB |
| Paxos, 4 clients, breadth-first | 2,372,188 | 21.5 s | 10.2 s | 1,758 MB | 1,400 MB |
| Raft, 3 servers, depth 10 | 1,062,112 | 6.1 s | 3.9 s | 2,195 MB | 1,565 MB |

### Temporal logic

F G p with strong fairness on a binary tree, from the original's `examples/scale.rs`, on one thread. The last row
is CPU time of `stateright-engine` for four queries, where the Rattle engine also certifies each verdict.

| Input | Rust | Rattle | Rust memory | Rattle memory |
|---|---|---|---|---|
| 2,000,000 states (mean of 2) | 11.3 s | 1.4 s | 2,467 MB | 819 MB |
| 10,000,000 states (1 run) | 52.8 s | 9.0 s | 11,996 MB | 4,087 MB |
| `stateright/1`, 1,500,000 states (1 run) | 14.6 s | 4.7 s | 1,835 MB | 1,210 MB |

### Why they differ

These are differences in data structures more than in languages.

- *Depth-first.* Both keep only an 8-byte fingerprint of each visited state. Rust copies the path into each pending state.
  Here each thread has one path, since the parent of every pending state is on it (`Spine` in `checker/src/table.rt`).
- *Breadth-first.* Rust copies paths here too, and many states are pending at once. Rattle keeps the step that led to each
  visited state instead, 24 bytes with the fingerprint. With 4 threads the Rust programs also use about twice the CPU
  time that they need on one, so their threads get in each other's way.
- *Temporal logic.* Rust expands the formula again for each edge of the product and allocates each node by itself. Rattle
  keeps the expansions and uses flat arrays.

### Depth-first search with and without steps

Until 22 December 2026 the depth-first search kept those steps as well. Dropping them, on the same machine:

| Model | Time before | Time now | Memory before | Memory now |
|---|---|---|---|---|
| Two-phase commit, 10 managers, 4 threads (1 run) | 83.5 s | 75.4 s | 3,288 MB | 1,236 MB |
| Two-phase commit, 9 managers, 4 threads (median of 3) | 10.1 s | 10.4 s | 441 MB | 182 MB |
| Two-phase commit, 9 managers, 1 CPU (mean of 2) | 25.4 s | 23.8 s | 421 MB | 165 MB |
| Paxos, 4 clients, 4 threads (mean of 2) | 3.4 s | 3.1 s | 131 MB | 61 MB |

Times of the same program vary by up to about 25% between runs, so only the memory differs for certain.

### Reproduce the historical workloads

```sh
tools/build.py -O
bin/two-phase check 10            # cargo run --release --example 2pc check 10
bin/paxos check 4                 # cargo run --release --example paxos check 4, and check-dfs
bin/raft check 3 11               # cargo run --release --example raft check 3 11
bin/temporal-bench 10000000 1     # scale.rs: 10000000 ram 1 1 ltl
```

Use `taskset -c 0` for one CPU. Raft at its default depth of 12 takes more than 12 GB.
