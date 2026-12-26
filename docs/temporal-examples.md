# Temporal examples and regression checks

Build the programs with `tools/build.py -O` and run
`tests/temporal_examples.py`. The runner uses a temporary directory for
generated evidence and checkpoints. Its default checks require only Rattle.
To add the Rust comparisons, build the examples from the revision in
`tests/stateright-tl.rev` and supply their location.

```sh
(cd ../stateright-tl && cargo build --examples --features temporal-disk)
tests/temporal_examples.py --reference ../stateright-tl/target/debug/examples
```

The optional [Lasso comparison](../integration/lasso-worker/) adds a
second engine and checks agreement on all 132 paired queries.

| Command | What to inspect |
|---|---|
| `bin/heartbeat` | A timeout of one slot allows repeated promotion after reconnection. |
| `bin/leader` | Only fair branching time separates the two proposer policies. |
| `bin/ctl-certificate` | A Lean module for a checked CTL instance. |
| `bin/backends --backend rattle --fairness strong --json` | Delivery under weak or strong scheduling. Exit codes 0, 1 and 2 mean verified, violated and inconclusive. |
| `bin/finite` | JSON lines in the Stateright-TL `validation/compare.py` format. |
| `bin/mutations` | Fifteen delivery, decision and election cases, each with safety and two stabilization outcomes. |
| `bin/commit` | Ninety-seven two-phase commit cases. Use `--product` or `--evidence` for independent checks. |
| `bin/wireless` | Graph, goals and replayable failure traces under `target/` in the current directory. |
| `bin/scale 100000 tree.srd ltl` | Fair LTL on a [persistent tree](disk.md). Use `dense` or `ram 2` in place of the file for an eventuality check. |
| `bin/matched 10000 GF wf` | Compare `special`, `F` and `GF` on an even-sized ring, with `wf` or `none`. |
| `bin/tl-bench fair 10000` | Stateright-TL's ring workloads `safety`, `dfs`, `parallel`, `fair`, `ltl`. The existing `bin/temporal-bench` uses a binary tree. |

## Checking a CTL result independently

Generate a certificate with `g.ctl_certificate(&f)?` and independently
obtain the intended tables with `g.ctl_problem(&f)?`. Each has `to_json()`
and `from_json(&value)` methods using the upstream JSON shapes. The problem
stores the completed edges, roots and postorder formula nodes, including
atomic truth values. The certificate stores a label row per distinct node and
discovery ranks for until and dualized globally rows.

`problem.validate(&cert)?` checks all rows against the forward edges and
returns the root labels. `problem.satisfies(&cert)?` checks all initial
states. Both a pass and a failure can have valid certificates. Use
`f.as_ctl_star()?` to cross-check the same formula on a completed graph
without fairness. Build a fresh problem for third-party evidence. Accepting
a problem supplied alongside the certificate only establishes a result
about those supplied tables.

For a small instance `problem.lean_source(&cert)?` emits a module importing
Stateright-TL's `BranchCTL`. The following uses the upstream Lean toolchain.
The theorem concerns the emitted instance and does not verify the Rattle
implementation or the model.

```sh
(
  set -e
  check=$(mktemp -d)
  bin/ctl-certificate > "$check/Instance.lean"
  cp ../stateright-tl/verification/BranchCTL.lean "$check/"
  cd "$check"
  lean -o BranchCTL.olean BranchCTL.lean
  LEAN_PATH=. lean Instance.lean
)
```

## Differential finite models

Each input line names initial states, edges as triples of source, action
label and target, and a set of states satisfying `p`. Optional fields include
`q`, `op`, `terminal`, `label`, `impossible` and `fair`. Each fairness pair
contains a strong/weak boolean and an action label.

```sh
echo '{"init":[0],"edges":[[0,1,1]],"p":[1],"op":"F","fair":[[false,1]]}' |
  COMPARE_DISK=1 COMPARE_PARALLEL=2 bin/finite
```

Set `EMIT_WORD=1` to print the state/action word of each violation. Set
`COMPARE_LASSO=1` and use `tools/lasso.py` to check Lasso as well. The
adapter groups adjacent queries sharing the graph and fairness assumptions,
checks every counterexample on the original model and exits unsuccessfully
on disagreements.
