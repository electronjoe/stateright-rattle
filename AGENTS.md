# Working notes

A port of [Stateright-TL](https://github.com/ANRGUSC/stateright-tl) (the `temporal` commit in `tests/stateright-tl.rev`) and
[Stateright Frontends](https://github.com/ANRGUSC/stateright-frontends) `v0.4.0` to
[Rattle](https://github.com/anthropics/rattle), for x86-64 Linux.

## Commands

- `tools/setup.sh` puts Rattle's sources and a pinned compiler in `.toolchain/`.
- `tools/build.py [-O] [FOLDER..]` builds programs into `bin/` without running proofs.
- `tools/test.py [FOLDER..]` builds and runs the tests in `tests/*/`.
- `tests/parity.py --reference ../stateright-tl` checks the pin and the entire upstream test list.
  See `docs/parity.md` for the full paired run and the meaning of partial coverage.
- `tests/reference.sh` builds the original Rust engines and clients in `.reference/`. Then `tests/clients.py` runs
  the original clients on `bin/`, and `tests/differential.py`, `tests/differential_upstream.py` and
  `tests/differential_history.py` compare with the original engines on random input. `ci.yml` has the arguments.
- `tools/proof_inventory.py [REVISION]` counts declared clauses. `tests/differential.py --certification-only`
  measures decisive verdict coverage. `tools/mutants.py evidence` exercises the newer contracts.
- `tools/prove.sh [TARGET..]` checks proofs. One run at a time, several GiB each. `--dev TARGET` is faster.

## Rules

- Source files are `.rt`. The proved kernel is plain Rattle. Everything else starts with
  `#![dialect(Rust)]`, where overflow and bad indices panic, and a panic kills the process.
- Bad input is an `Err`, never a panic. The engine must never turn a failed callback into a dead end.
- Search code is untrusted. `certify/` checks engine and frontend evidence within explicit budgets.
  A rejection is an error. Count only confirmed verdicts. History checks are automatic for the claims
  in `docs/proofs.md`. Classic reports and disk graphs have opt-in kernel checks.
- Never weaken a contract or a spec, or add `proved = False`, `unproved` or `axioms`, to get a pass
  without recording it in `docs/proofs.md` with the reason.
- `stateright/1` has to stay compatible with the unmodified 0.4.0 clients.
- Keep credits: ported algorithms name their origin, and `NOTICE` lists licenses.

## Layout

| Folder | Crate | Contents |
|---|---|---|
| `json/` | `sr_json` | JSON reader and writer |
| `kernel/` | `sr_kernel` | Proved checkers of certificates and traces |
| `kernel/word/` | `sr_kernel_word` | Proved evaluation of a formula and of fairness on a lasso |
| `kernel/fair/`, `kernel/ltl/` | `sr_kernel_fair`, `sr_kernel_ltl` | Proved checkers of claims about every fair path |
| `kernel/history/` | `sr_kernel_history` | Proved session checks and transaction version comparisons |
| `stateright/` | `stateright` | `Model`, complete, partial and disk graphs, temporal logic, certificates and the Lasso client |
| `checker/` | `sr_checker` | Classic checkers, reusable specifications, progress and Explorer |
| `semantics/` | `sr_semantics` | Consistency testers and history checkers |
| `util/` | `sr_util` | Hashable collections, `DenseNatMap`, `VectorClock` |
| `actors/` | `sr_actors` | Actor models, networks, registers, timers and UDP |
| `protocol/` | `sr_protocol` | `stateright/1` |
| `backend/`, `backend-upstream/`, `backend-both/` | `sr_engine`, `sr_upstream`, `sr_both` | What the engines do |
| `certify/` | `sr_certify` | Has the kernel confirm a report |
| `frontend/` | `sr_frontend` | The client library for Rattle |
| `engine*/`, `history/` | programs | The executables |
| `tests/*/` | programs | Tests: a program that exits with 0. Run `tools/test.py` |
