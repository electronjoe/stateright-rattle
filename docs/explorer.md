# Stateright Explorer

Run `tools/build.py examples/increment` and `bin/increment explore 2`, then open
[127.0.0.1:3000](http://127.0.0.1:3000). Select **Counterexample** under `fin`. Both threads
can read the same value before either writes, leaving the shared counter at one after both finish.
Move up the path with K or ↑, then select another action to branch. J and ↓ move forward along
the selected path. Exiting the program closes the server.

The examples listen on loopback by default. Set the address to `127.0.0.1:0` to choose a free
port and print the URL. Use Explorer only on trusted interfaces. Anyone with access can see
the model's debug data and request an expensive path.

| Command | Arguments after `explore`, in order |
|---|---|
| `increment`, `increment-lock` | thread count, address |
| `two-phase` | resource manager count, address |
| `interaction` | address |
| `linearizable-register`, `single-copy-register`, `paxos` | client count, address, network |
| `lww-register` | client count, address |
| `raft` | server count, address, network |
| `timers` | address, network, depth |

Each argument is optional. The `timers` state space is unbounded. To try actor sequence diagrams,
use `bin/timers explore 127.0.0.1:3000 unordered_nonduplicating 3`. **Complete state** switches
from the actor's commands and state change to the entire system. **Import temporal trace** displays
a `stateright.trace/1` file locally. To validate it use the exact graph's replay API.

## Library

```rust
use sr_checker::{Check, explorer};
use stateright::Model;

// Run one of these calls. Each serves requests until shutdown or a listener error.
model.explore("127.0.0.1:3000")?;
explorer::serve_with_spec("127.0.0.1:3000", &model, &sr_checker::Specification::from_model(&model))?;
explorer::serve_with_check("127.0.0.1:3000", || model.checker().spawn_dfs())?;
```

The first call browses without running the checker or evaluating predicates. The second evaluates
only state predicates. An invariant violation or a witnessed `sometimes` is decisive at a state.
Every other local verdict is `Unknown`. Once a path leaves the boundary, local verdicts stay
hidden on that branch. Ignored actions retain their slot and have no resulting state.

The third call binds first and then starts workers. Worker status is read on request. A short check
can finish before the first request. The report and all discoveries stay available in either case.
A search limit can leave some properties `Unknown` while others have a definitive verdict.
`Checker::status()` and `Checker::verdict(name)` provide the same results in code.
For explicit shutdown use `explorer::Server::bind` and `Server::shutdown` from another thread.
`Server::serve_with_check` cancels and joins workers before returning. For an existing
background checker, `Server::serve_check(&checker)` requests cancellation on shutdown.
Call `checker.join().snapshot()` afterwards to inspect the [final report](checker.md).
A controlling task can call `Server::shutdown_with_error` to return an error from the
serving call after requesting cancellation.

Override `Model::format_action`, `Model::format_step` and `Model::as_svg` to customize a view.
The last argument of `as_svg` is a slice of states paired with their outgoing actions, ending
in `None`. A borrowed model can use `View::named` with `Server::serve`.

## HTTP and tests

As in [Stateright-TL](https://github.com/ANRGUSC/stateright-tl/blob/temporal/src/explorer.rs),
`GET /.status` reports the model and any check, `GET /.states` lists initial states, and
`GET /.states/0/1` returns the choices following action 1 from initial state 0. Discovery paths
use these same indices. A cycle's `loopStart` is a zero-based state position. The visible list
numbers Pre-init as step one, so position zero is step two. Invalid paths return 404.

The UI uses the browser's native DOM API with no external assets. The local server handles
one request per connection with a 64 KiB header limit, a five-second header deadline and
at most 32 pending clients. Like the Rust original, it renders one response at a time.

`tools/test.py tests/checker_explorer` covers the API and concurrent clients. For the optional
browser tests build `examples/increment` and `examples/timers`, install Playwright for Python
and its Chromium browser, then run `tests/checker_explorer/browser.py`. The `CHROMIUM` environment
variable can name another Chromium executable.
