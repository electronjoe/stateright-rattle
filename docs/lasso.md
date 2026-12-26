# Checking temporal properties with Lean Lasso

An explored graph supports three backends for linear temporal properties.
`Backend::Rattle` runs the native checker. `Backend::Lasso` sends the graph,
predicate values and formula to a local Lean worker. `Backend::Both` runs
both engines and requires agreement. The default is Rattle. The parser
also accepts `rust` for the native checker when given a Stateright-TL
command line.

## Installing the worker

Use the worker from the Stateright-TL revision recorded in
[`tests/stateright-tl.rev`](../tests/stateright-tl.rev). The upstream
installer builds its pinned Lean dependencies and installs an executable
in the user's data directory. Only the installation needs network access.

```sh
git clone https://github.com/ANRGUSC/stateright-tl ../stateright-tl
git -C ../stateright-tl checkout "$(cat tests/stateright-tl.rev)"
../stateright-tl/integration/lasso-worker/setup.sh --prefix "$PWD/.toolchain/lasso"
export STATERIGHT_LASSO="$PWD/.toolchain/lasso/stateright-lasso"
tools/build.py examples/backends
tools/lasso.py -- bin/backends --backend both --fairness strong --json
```

The example above selects an explicit prefix under the local toolchain.
Without `--prefix`, the installer and launcher use
`$XDG_DATA_HOME/stateright-lasso/1241742721-43961/stateright-lasso`,
falling back to `$HOME/.local/share` for an unset or relative data directory.
`tools/lasso.py --worker PATH -- PROGRAM` takes precedence over
`STATERIGHT_LASSO`, which takes precedence over that installation.

## Running a query

Rattle's standard library lacks a subprocess command API. The Python
launcher starts the application and supplies a private, authenticated
loopback connection to one worker per active session. It only executes
the selected worker. `LassoOptions::executable(path)` requires that same
file, so select it with the launcher as well. A native-only query needs
no launcher. The application handles the [worker protocol](https://github.com/ANRGUSC/stateright-tl/blob/aec3f37f855e4c0eaf4dab2739e4c3b596d1f308/integration/lasso-worker/PROTOCOL.md)
and validates the protocol version, Lasso revision and source digest.

```rust
use stateright::temporal::{Backend, LassoOptions};
use std::time::Duration;

let options = LassoOptions::default()
    .timeout(Duration::from_secs(10))
    .bundles("records");
let mut session = graph.assuming(&assumptions)
    .with_backend(Backend::Both, options)
    .replaying();
let report = session.check(&property);
println!("{}", report.to_json().render());
```

Use `session.warm_up()` to load the graph before the first query.
`session.check_with(&property, Backend::Lasso)` switches the backend
for one check. For a single query with default options, call
`graph.check_with_backend(&property, &assumptions, Backend::Both)`.

A session caches predicate columns and fairness results. Predicates must
be deterministic. Each Lasso violation must start at a root, use existing
edge slots, close a nonempty cycle, satisfy fairness and refute the property.
`replaying()` also checks those steps against the original model.
When a property holds under assumptions the worker must establish that
a fair run exists. No fair behavior gives an inconclusive verdict.
Disagreement, failed validation, missing workers and transport failures
also give inconclusive verdicts. The report retains both engines'
answers under `rattle` and `lasso`, plus timing, diagnostics and consensus.

The graph's deadline and cancellation flag apply to the worker. A session
timeout covers startup, transport, search and validation for one Lasso
query. Deadline checks are cooperative during local evaluation.
The worker cannot enforce the native product-node, product-edge or
logical-byte budgets, so it declines queries with any of those limits.
The protocol caps formula depth at 256 and expanded size at 16,384 nodes.

With `bundles(directory)`, disagreement or an invalid counterexample writes
a unique directory containing `bundle.json` and `request.bin`. These retain
graph topology, predicate names and bit columns. Treat them as model data.
Run `stateright-lasso < request.bin > response.bin` inside the record to
repeat the worker query directly. A write failure appears in
`report.bundle_error` and leaves the verdict unchanged.

## Tests

```sh
tools/test.py tests/lasso
tests/lasso/run.py
tests/lasso/run.py --worker "$STATERIGHT_LASSO" --reference ../stateright-tl
```

The first command checks backend selection, verdict combinations, limits
and unavailable workers. The second adds subprocess fault tests, including
timeouts, malformed frames, replay, cache eviction and restart. The third
checks the pinned worker sources, repeats a saved query on Lean, tests
worker shutdown during a search and runs the real-worker suite. The real
suite requires a usable worker. It includes 3,200 independent word checks,
6,000 paired queries on branching models by default, and 100 graphs for
grouping counterexamples. The seeded generators use SplitMix64 and the
same distributions as the upstream tests. Set `LASSO_SEED` or
`LASSO_MODELS` to vary the branching cases.

See the [heartbeat and leader comparison](../integration/lasso-worker/)
for larger examples with multiple fairness groups.
