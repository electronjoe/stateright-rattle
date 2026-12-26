# Comparing Rattle with Stateright-TL

The reference is [ANRGUSC/stateright-tl at aec3f37](https://github.com/ANRGUSC/stateright-tl/tree/aec3f37f855e4c0eaf4dab2739e4c3b596d1f308),
the tip of `temporal` checked on 26 December 2026. Both the reference build
and the [test inventory](../tests/parity.tsv) use [the full commit ID](../tests/stateright-tl.rev).
A moving branch name would make historical comparisons hard to reproduce.

## What the inventory measures

| Upstream entry | Count | How it is checked |
|---|---:|---|
| Library tests | 187 | Rattle programs, including child processes for expected failures |
| Integration tests | 128 | Graph, temporal, history, checker and real-worker suites |
| Example tests | 7 | Protocol outcomes, counts and witnesses |
| Custom Lasso fault groups | 8 | Mock workers, malformed replies, interruptions and recovery |
| Documentation tests | 42 | 34 executable, six compile-only and two expected compilation failures |
| **Total** | **372** | **316 ported, 47 adapted, 9 partial, 0 missing** |

A row marked `ported` identifies the corresponding test logic. An `adapted` row
records a change such as separate kernel interfaces, a different generator or a
launcher for an external process. Several rows can point to distinct assertions
in the same test function. A row does not count as a run. The offline check
verifies mappings and function names. The paired run builds and executes both
suites. A green run still leaves the following partial results.

Rattle aborts the process on panic. The harness starts a child for each such
case and requires a failure with the expected message. Nine tests also rely
on propagation to a Rust caller, typed payloads or cleanup during unwinding.
These cover BFS, DFS, parallel liveness, four worker-group cases, Explorer
startup and a reporter failure. The process boundary cannot recover a Rust
payload or observe a sibling join after the abort. Use
`tests/parity.py --strict` to fail while these gaps remain.

## Results for 26 December 2026

The complete paired run passed on x86-64 Linux. The Rust harness ran all 322
tests plus 42 documentation cases with zero ignored. The eight fault groups
also passed. Rattle ran 23 test programs, both expected compilation failures
and the mock and real worker suites. The strict inventory check exited with
status 1 for the nine cases above.

| Comparison | Result |
|---|---|
| Temporal engine against the pinned Rust library | 2,000 cases agreed, including 800 product-edge and 800 product-node limit checks |
| [Engine certification](proofs.md#reproducing-verdict-coverage) | 19,713 of 19,713 decisive verdicts confirmed, with 2,287 inconclusives tracked separately |
| Separate upstream engine and history controls | 2,000 upstream cases and 5,000 histories agreed |
| Additional inputs | 8,000 temporal cases starting at seed 2,000 and 20,000 histories with seed 271828 agreed |
| Frontend integration | All ten suites passed, including 50,000 decisive oracle verdicts and 4,000 CTL* verdicts |
| Finite graphs | 2,024 queries agreed across Rust and Rattle's serial, parallel and disk modes |
| Subset oracle | 6,912 exhaustive and 10,000 generated queries agreed, including a rerun with disk and four parallel workers |
| Leader and heartbeat | Rattle and the real Lean worker agreed on all 132 paired queries |
| Protocol examples | 112 mutation groups matched. Both wireless traces passed the independent validator. |
| Live interfaces | Four UDP examples passed against both trees. Chromium passed the Explorer browser tests. |

These suites overlap and use different units. Adding the row counts would
overstate independent coverage. The initial temporal comparison had 168
disagreements. Resolving local subformulas before branching and retaining
signed obligations brought serial product limits into agreement without
changing the differential test or the client wire protocol.

## Reproduce the comparison

Use x86-64 Linux with the [Rattle toolchain](toolchain.md), Python 3.10 or
newer, Rust with Cargo, git and the [Lean worker prerequisites](lasso.md).
Run the following in the Rattle repository. The full comparison uses local UDP
ports 3000 through 3002. Keep them free for the examples.

```sh
tools/setup.sh
git clone --branch temporal https://github.com/ANRGUSC/stateright-tl ../stateright-tl
git -C ../stateright-tl checkout --detach "$(cat tests/stateright-tl.rev)"
tests/parity.py --reference ../stateright-tl
../stateright-tl/integration/lasso-worker/setup.sh --prefix "$PWD/.toolchain/lasso"
tests/parity.py --reference ../stateright-tl --run --worker "$PWD/.toolchain/lasso/stateright-lasso"
```

The first comparison lists Cargo and rustdoc tests at the pinned revision.
The harness-free Lasso fault executable runs even under `--list`.
The full comparison includes ignored tests, builds the examples in both
languages, runs Rattle's test programs, checks the worker's source digest,
compares [temporal examples](temporal-examples.md) and [UDP examples](actors.md),
then runs the upstream subset and wireless-trace validators on Rattle output.
To repeat the extra disk and parallel comparison, run the following command.

```sh
FINITE="$PWD/bin/finite" COMPARE_DISK=1 COMPARE_PARALLEL=4 python3 ../stateright-tl/validation/oracle.py
```

A normal `tools/test.py` run works offline after setup. It includes the inventory,
the two negative compilation checks and the mock worker suite. For the optional
live [Explorer](explorer.md) checks, run `tests/checker_explorer/browser.py`
after building the examples and installing Playwright and Chromium.

The frontend comparison is separate. It requires a JDK, Go, Node with TypeScript,
C and C++ compilers and development headers for json-c and zlib.
`tests/reference.sh` keeps the six Stateright Frontends 0.4.0 clients unchanged.
It updates the temporal engine's Cargo manifest and lock file in the ignored
reference checkout. The separate Stateright engine keeps the revision selected
by the frontend release. It serves as a control for the upstream backend.

```sh
tests/reference.sh
tests/clients.py
tests/differential.py --reference .reference/frontends/engine/target/release/stateright-engine --count 2000
tests/differential_upstream.py --oracle .reference/frontends/engine-upstream/target/release/stateright-upstream --cases 2000
tests/differential_history.py .reference/frontends/engine/target/release/stateright-history
```

When advancing the baseline, resolve `refs/heads/temporal` to a full commit,
review the source changes and update the pin and manifest header together.
Run the inventory against a clean checkout. Add counterparts for new cases
and review removed or renamed tests. Repeat both comparisons. A passing
inventory cannot establish equivalence of the predicates or assertions.

## Feature coverage and limits

| Area | Available in Rattle | Compatibility considerations |
|---|---|---|
| [Classic checkers](checker.md) | Reusable BFS, DFS, simulation, scoped models, per-property verdicts, progress and cancellation | Constructors take model-aware callbacks. Captures must be owned, thread-safe and static. Migrate raw function-pointer fields in property and fairness literals to constructors. |
| [Explorer](explorer.md) | HTTP service, branching, actor diagrams, progress and trace import | Uses a background checker handle. The UI and callback API are Rattle implementations. |
| [Actors](actors.md) | Model exploration, timers, random choices, UDP and persisted snapshots | Codecs are explicit. Local encoding, storage and send errors stop the worker. |
| [Temporal checks](semantics.md) | Complete and partial graphs, fair LTL, CTL, fair CTL*, audited labels, evidence and grouped violations | Search order can select a different valid witness. Generated Rattle tests use local seeded generators. Paired comparisons supply identical inputs. |
| [Disk](disk.md) | Restartable BFS, exact collision resolution, invariant, eventuality and fair LTL queries | Native checkpoint log and state codecs. Rust SQLite checkpoints cannot be resumed in Rattle. |
| [Lasso](lasso.md) | Lean-only or consensus checks, replay and disagreement bundles | The optional Python launcher starts the pinned Lean executable. |
| [Proofs](proofs.md) | Graph, word, fairness, LTL and session kernels. CTL\* evidence, independent CTL validation, classic and disk checks and Lean instance export. | Certification is bounded. Model extraction and translation remain trusted. Upstream proofs about the Rust serial kernel do not extend to the port. |

The inventory covers the root Cargo package with all features, its examples,
documentation and the custom fault binary. It does not measure replication of
the upstream research tree, separate Lean proof developments, TLC campaigns,
external event-handler and token-ring adapters or the Malachite case study.
Those projects have separate dependencies and are outside the 372 entries.
There is no single feature-equivalence percentage derived from this inventory.
