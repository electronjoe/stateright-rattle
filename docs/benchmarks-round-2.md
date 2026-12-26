# Second serial performance comparison

On 26 December 2026, the 16 workloads from the [first comparison](benchmarks.md)
took **28.7% less wall time** on the new build. The sum of the medians
fell from 12.098 to 8.625 seconds. Peak resident memory (RSS) fell **16.6%**
from 536.8 to 447.5 MiB. The largest individual RSS increase was 292 KiB
on `paxos-dfs`.

The comparison uses fresh builds of [99bac56](https://github.com/electronjoe/stateright-rattle/commit/99bac562673f125b7f1738c98955af32b15c6703)
and [2b1504f](https://github.com/electronjoe/stateright-rattle/commit/2b1504fc106d693f1d3a548302f2a37fc3f84180).
Both are Rattle versions. The baseline already contains the first round of
optimizations. Rebuilding and rerunning it accounts for differences from
the times reported in the first round.

## Results

The goal was a further 20% reduction across the suite. Summing times
across workloads for each repetition gives savings of 27.7% to 32.5%.
All five repetitions cleared the target.
Twelve of the 16 workload medians fell, five by at least 20%. Giving each
workload equal weight by ratio yields a 19.3% reduction in the geometric
mean. The primary metric gives longer tasks more weight, as in the
[first comparison](benchmarks.md#method-and-limits).

| Workload | Baseline ms | Optimized ms | Change | Baseline KiB | Optimized KiB |
|---|---:|---:|---:|---:|---:|
| `two-phase-bfs` | 275.47 | 283.12 | +2.8% | 38,328 | 38,328 |
| `two-phase-dfs` | 1,374.76 | 443.02 | -67.8% | 22,416 | 22,540 |
| `paxos-bfs` | 4,311.81 | 3,039.13 | -29.5% | 549,712 | 362,364 |
| `paxos-dfs` | 2,716.73 | 2,016.45 | -25.8% | 23,656 | 23,948 |
| `raft` | 942.39 | 821.70 | -12.8% | 437,388 | 400,720 |
| `ring-safety` | 277.28 | 269.45 | -2.8% | 116,764 | 116,768 |
| `ring-dfs` | 124.68 | 121.21 | -2.8% | 227,984 | 227,988 |
| `ring-fair` | 558.62 | 396.43 | -29.0% | 190,884 | 190,632 |
| `ring-ltl` | 357.87 | 131.86 | -63.2% | 198,692 | 178,856 |
| `tree-ram` | 128.16 | 125.45 | -2.1% | 227,484 | 227,420 |
| `tree-dense` | 187.20 | 185.65 | -0.8% | 3,328 | 3,392 |
| `tree-disk` | 270.40 | 270.89 | +0.2% | 528 | 448 |
| `tree-fair-ltl` | 455.71 | 403.48 | -11.5% | 470,928 | 458,192 |
| `ctl-recovery` | 11.12 | 11.02 | -0.8% | 1,848 | 1,920 |
| `ctl-stability` | 3.10 | 3.13 | +0.8% | 1,976 | 2,048 |
| `histories` | 102.88 | 103.17 | +0.3% | 2,736 | 2,740 |
| **Suite** | **12,098.17** | **8,625.15** | **-28.7%** | **549,712** | **458,192** |

[Raw samples](benchmark-samples-round-2.json) store two arrays per workload,
baseline first. Each entry is wall time in nanoseconds and peak RSS in KiB.
The table uses the median elapsed time and maximum RSS of five processes
per build. It adds times and takes the largest peak across workloads.
Summing all 80 processes per build gives 61.650 and 43.496
seconds, a 29.4% reduction.

Two-phase DFS and the two Paxos checks saved 2.905 of the 3.473 seconds.
Paxos BFS used 183 MiB less memory, moving the suite peak to `tree-fair-ltl`.
Four medians rose by 0.2% to 2.8%. The largest increase was 7.65 ms in
the independent two-phase BFS fixture. That binary and the history binary
each had byte-identical `.text` sections across builds. These small
differences are consistent with timing variation.

## Combined effect of both rounds

A separate five-round comparison paired the current build directly with
[62372cc](https://github.com/electronjoe/stateright-rattle/commit/62372cc973ef14b65bb4bd4a899d263bc07ad463),
the baseline before either round of optimization. The same 16 workloads
took **53.6% less time**, from 18.345 to 8.513 seconds by sum of medians.
Peak RSS fell **28.7%**, from 627.4 to 447.5 MiB. These figures come
from the [direct comparison samples](benchmark-samples-cumulative.json).
All 16 medians improved against the original build. Each comparison
has its own measurements of the current build.

## Implementation and correctness

- **Paxos** uses a compact model for reliable, unordered delivery. Its sorted
  messages keep their copy counts. History and the receiving actor change
  before the visited check, so only accepted states copy the actor vector.
  A cache hint routes cheap cases to the original message handler. Ordered
  and duplicating networks continue to use the general model. Tests compare
  all 16,668 states of the two-client graph with the uncached model, including
  actors, histories, messages, edges, replay indices and predicates.
- **Two-phase commit** packs each resource manager into four bits and reserves
  four bits for the transaction manager. The ordinary and packed models share
  the action effects and properties. The check command uses one 64-bit word
  for up to 15 resource managers and the ordinary representation above that. The
  3- and 5-manager graphs give 9,120 states for exhaustive comparisons.
  The BFS fixture remains independent.
- **Raft** reuses deterministic timeout reactions in a bounded table.
  Checking each applied log against the longest applied log seen so far detects
  the same disagreements as checking every pair. Regression tests include
  conflicting entries beyond the shortest log and duplicate leader terms.
- **Temporal checks** label edges while flattening adjacency lists. A finite
  total graph with enabling derived from transitions has a fair tour through a
  reachable bottom strongly connected component. Explicit enabling predicates
  still require a feasibility search. A scan can also reject a product when a
  class is always enabled but never taken, or when edges never go backward and
  no state can meet its obligations by repeating its self-loops. Other
  cases use the existing search.

All 23 test programs and ten frontend suites passed. Both engine comparisons
matched their Rust references on 2,000 cases each. The temporal run certified
all 19,713 decisive answers and left 2,287 inconclusive. All 5,000 history
cases agreed. The unchanged kernel targets passed with cached results.
The [proof boundary](proofs.md) excludes these search optimizations.

The runner removed progress and timing data before comparing outputs.
It checked all 8,000 history answers and both CTL* queries. The ring
programs report timing and memory only. A separate untimed check compared
the full graph statistics, verdicts and traces of ring DFS, fair eventuality
and LTL between builds. Both counterexamples replayed and the fair one
satisfied its fairness constraint.

## Reproduce

Run on x86-64 Linux from the candidate revision with a C compiler, Python 3
and the pinned toolchain. Both builds used Rattle `3237c1496` and `--unproved -O3`.
Measurements used logical CPU 1 of an AMD EPYC 9V74. The runner starts
one child at a time and alternates the build order between repetitions.
Compilation and input generation are excluded. The timer includes startup
and exit. The Linux parent process measures elapsed time with `CLOCK_MONOTONIC` and
peak RSS with `wait4`. This measures process memory. It omits temporary
disk usage and the system page cache outside the process.

```sh
tools/setup.sh
old=$(mktemp -d)
git archive 99bac562673f125b7f1738c98955af32b15c6703 | tar -x -C "$old"
ln -s "$PWD/.toolchain" "$old/.toolchain"
targets="examples/temporal_bench examples/scale tests/temporal_bench tests/checker_bench"
targets="$targets examples/two_phase examples/paxos examples/raft engine history"
(cd "$old" && tools/build.py -O --jobs 1 $targets) || exit 1
tools/build.py -O --jobs 1 $targets
tools/benchmark.py "$old/bin" bin --rounds 5 --check --min-reduction 20 --save samples.json
```

Pass `--cpu 1` if CPU 1 is available. The default uses the first available
CPU. The [runner](../tools/benchmark.py) keeps the original 30% target when
`--min-reduction` is omitted. The per-workload RSS tolerance is unchanged
at the larger of 1 MiB and 5%. Run `tools/test.py --jobs 1` after measuring
because it recompiles test binaries without optimization.

For the combined comparison use the [first comparison's build commands](benchmarks.md#reproduce-the-paired-run)
from the current candidate checkout. Those commands compile the older
baseline one target at a time because it predates `--jobs`.
