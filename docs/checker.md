# Classic checkers

The `sr_checker` crate offers breadth-first search, depth-first search and simulation.
It identifies states by 64-bit fingerprints. Collisions can hide a violation. Use
`stateright::temporal` for exact graphs. A finished classic report also supports a
separate [kernel check](proofs.md#other-entry-points) on a bounded concrete graph.

## Check a borrowed model

This example uses the two-state clock in [the test models](../tests/checker_models/src/lib.rt).

```rust
use checker_models::BinaryClock;
use sr_checker::{Check, DfsChecker, Simulator, Specification, UniformChooser};
use sr_checker::report::WriteReporter;
use stateright::Property;

let clock = BinaryClock;
let target = 1;
let spec = Specification::new(&[
    Property::always("binary", |_, state| *state == 0 || *state == 1),
    Property::sometimes("high", move |_, state| *state == target),
]);
let report = clock.check(&spec).unwrap();
report.assert_properties();
report.assert_exhaustive();
assert_eq!(report.unique_state_count(), 2);
let certified = report.certify_all(2).unwrap();
assert_eq!(certified.len(), 2);

let dfs = DfsChecker::default().threads(2);
let mut writer = WriteReporter::stdout();
let report = dfs.check_with_reporter(&clock, &spec, &mut writer).unwrap();
report.assert_properties();

let sample = Simulator::default().target_state_count(20)
    .check(&clock, &spec, 42, UniformChooser).unwrap();
assert!(sample.verify_properties().is_err());
```

`Check::check` uses `BfsChecker::default()`. Each reusable checker borrows the model,
starts scoped workers and waits for them to finish. You can run several checks on
the same model, even when it contains a reference to a local variable. Each report
keeps the chosen specification and a model reference for replay.

Property and fairness constructors accept functions and closures taking the model
and a state or action. Use `move` to capture owned settings as in the clock example.
Workers and reports share each callback, so it must be `Send + Sync + 'static`.
For settings borrowed from a local variable, put the reference in the model and
read it through the first argument. An explicit `Specification::new` starts with
no fairness assumptions. Add them with `.assuming` or use `Specification::from_model`
for both lists from the model.

The blocking calls return `Err` for duplicate property names, zero workers and
`always_reachable` in simulation. They check the specification before visiting a
state or invoking a reporter.

## Certify a report

Use `report.certify("binary", 2)` for one verdict or `report.certify_all(2)` for the
whole specification. The second argument limits distinct in-bound states, including
the roots. All properties in a batch use one reconstructed graph. Rebuilding it calls
the model again, so callbacks must give consistent results. The check uses full state
equality even if the original search used fingerprints or symmetry.

Both `Satisfied` and `Violated` can pass. Inspect the returned verdict to see
which one the certificate supports. An unsupported property, unknown answer, unfinished
search, invalid discovery or state limit returns an error. A batch fails as a whole.
Eventuality and leads-to checks currently require an empty fairness list. See the
[tests with altered reports and colliding states](../tests/checker_basics/src/certify.rt).

## Read the report

| Result | Meaning |
|---|---|
| `Status::Running` | Workers are active. A discovery may already settle a property. |
| `Status::Exhaustive` | The search covered the state space within the model boundary. |
| `Status::Conclusive` | Some work was skipped and every property has a verdict. |
| `Status::Incomplete(reason)` | Some verdicts remain unknown, or an empty specification stopped before exhaustion. |

Inspect `report.verdict(name)` for `Satisfied`, `Violated` or `Unknown`.
A missing name returns `Err`. Each temporal property has a separate search, so a
depth limit may leave an invariant unknown even after a temporal verdict is settled.
`report.verify_properties()` rejects violations and unknown verdicts. An empty
specification requests exhaustive traversal. `report.verify_no_discovery(name)`
also rejects an unknown verdict. The corresponding `assert_` methods panic on failure.

Single-worker BFS finds shortest discoveries for state predicates. DFS uses less
frontier memory on many models. Only DFS and simulation accept symmetry reduction.
The representative must preserve the properties and fairness classes in the
specification. The separate temporal searches retain concrete states.

A state target counts generated states including repeats. Workers can overshoot it.
BFS and DFS count the initial state at depth one and skip expansion at the depth limit.
Simulation starts at zero, counts ignored actions and can find examples and
counterexamples. A sampled path alone cannot establish an invariant. Use a state
target or timeout when a simulation may keep searching for a discovery.

## Progress and background checks

`check_with_reporter` accepts a mutable `ProgressReporter` or progress closure.
Callbacks run on the calling thread. Returning `ControlFlow::Break(())` requests
cancellation. A reporter receives one `finish` after all workers have joined, even
when they finish before the first update. Its default interval is one second.
Return `None` to disable periodic updates. A `ProgressWaker` received in `set_waker`
can request updates from any thread. Repeated requests can share one callback.

For a background check use `model.checker().spawn_bfs()` or `.spawn_dfs()`.
These calls own the model. `CheckerBuilder::shared` accepts an `Arc` for sharing.
Use `.with_specification(&spec)?` to override the model defaults. For simulation,
`.try_spawn_simulation(seed, chooser)?` validates the specification. The older
`.spawn_simulation` leaves unsupported reachability properties unknown.
`Checker::cancel` requests a stop and `join` waits for all workers.

Use `checker.snapshot()` to obtain the strict report above. The older assertion
helpers directly on `Checker` retain their previous behavior and can accept absence
after a cutoff. [Explorer](explorer.md) displays the per-property verdicts.
The on-demand worker expands requested fingerprints and supports only a subset
of the temporal checks.

Rattle terminates the process when a model, assertion or callback panics. It has no
Rust-style panic unwinding or recovery of a typed panic payload. The test harness
runs panic cases in child processes and checks their messages. Run
`tools/test.py tests/checker_basics tests/checker_liveness tests/checker_simulation`
to exercise the classic searches, reporting and these failure cases.
