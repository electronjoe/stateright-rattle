# Comparing Rattle with Lean Lasso

The heartbeat and leader examples use the fairness groups and queries in
Stateright-TL's [comparison suite](https://github.com/ANRGUSC/stateright-tl/blob/aec3f37f855e4c0eaf4dab2739e4c3b596d1f308/integration/lasso-worker/suite.rs).
Build the worker with [the pinned upstream installer](https://github.com/ANRGUSC/stateright-tl/blob/aec3f37f855e4c0eaf4dab2739e4c3b596d1f308/integration/lasso-worker/setup.sh).
Use its default installation or pass the executable to the launcher.

```sh
tools/build.py -O examples/heartbeat examples/leader examples/backends
tools/lasso.py --worker /path/to/stateright-lasso -- bin/heartbeat compare
tools/lasso.py --worker /path/to/stateright-lasso -- bin/leader compare
tools/lasso.py --worker /path/to/stateright-lasso -- bin/backends --backend both --fairness strong --json
```

`compare` emits one JSON record for each model's statistics, each trial and
query, and the process peak memory. Each trial starts a new worker session
per fairness group. Set `LASSO_BACKEND` to `rattle`, `lasso` or `both`
(default). Set `LASSO_TRIALS` to repeat the experiment. A native-only run
such as `LASSO_BACKEND=rattle bin/leader compare` needs no worker.

The native report is in `report.rattle`. The comparison stream also supplies
`report.rust` as an alias for compatibility with Stateright-TL's
`compare.py`. Both contain the Rattle result and the stream identifies the
native engine explicitly. Use `tests/temporal_examples.py --worker PATH`
after a full build to check all 132 paired results and every violation's
replay flag. It also tests the sender's weak and strong fairness cases
through each backend and checks finite graphs with Lasso.
