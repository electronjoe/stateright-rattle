# Restartable exact exploration

`stateright::temporal::DiskGraph` provides the BFS, invariant, eventuality,
fair LTL, replay and audit operations of Stateright-TL's disk backend. Its
Rattle log has a different format from the Rust SQLite database. Use a fresh
private local file. No SQLite dependency is required.

```rust
use stateright::temporal::{DiskGraph, Limits, Mode, Verdict};

let g = DiskGraph::explore(&model, Mode::Terminal, Limits::none(),
    "retry.srd", "retry/v1", 4096)?;
let verdict = g.eventually(|s| *s == 1);
if let Verdict::Violated(t) = verdict {
    assert!(g.replay(&t)?);
}
g.audit()?;
```

States need `Hash`, `Eq` and `DiskState`. The crate supplies codecs for
booleans, signed and unsigned 8–64 bit integers, `usize`, `isize`,
`String` and `Vec<u8>`. Custom codecs implement
`encode(&self) -> Vec<u8>` and `decode(data: &[u8]) -> Option<Self>`.
Return `None` for malformed input. Use a deterministic encoding. Every new
state has to survive a round trip. Hash collisions are resolved by decoding
and comparing full states. As with other exact checks, equal states must have
equal observations and behavior. Actions need `Clone`.

## Checkpoints

The revision binds the run to your model, configuration, action order,
toolchain and codec. Change it and start a new file whenever they change.
It provides no authentication. Keep the file private and use a filesystem
that supports advisory locks, positional reads and writes and sync. The
checker takes an exclusive nonblocking lock for the graph's lifetime.

The first checkpoint records the roots. Each subsequent one includes a batch
of whole BFS rows, newly discovered states, parent hops and the first
unexpanded ID. The checker syncs the data before publishing one of two
alternating headers. An incomplete batch leaves the prior committed prefix
intact. If the process dies before committing even the roots, use a new file.
On reopen the checker rebuilds its disk indexes and re-enumerates the model,
checking every committed byte before extending the file. This audit costs a
full traversal of the saved prefix. Reopening with a lower limit can fail.
`audit()` performs the same check on a completed graph without writing.

A positive batch size trades sync frequency against how much progress a
failed attempt can lose. Errors, cancellation, and limits never expose a
partial graph. The byte limit counts encoded payload plus 40 bytes per
state and 32 per edge, independently of physical storage.

## Validate a verdict

Use the [kernel](proofs.md#other-entry-points) to check an invariant or an eventuality
without fairness. On a completed graph, a conclusive claim can be checked as follows.

```rust
let claim = g.eventually(|s| *s == 1);
let budget = g.validation_bytes()?;
assert!(g.validate_eventually(|s| *s == 1, &claim, budget)?);
```

For an invariant, pass the predicate and its invariant verdict to `validate_invariant`. A true result
confirms the supplied verdict, including a supported violation. A false result rejects it.
A storage failure, interruption or insufficient budget returns an error. The check audits
the checkpoint, builds an in-memory table for the kernel and audits again before success.
The memory estimate covers that table, ranks and traversal stack. Reserve additional
space for one row, callbacks, codecs and allocator overhead. Ordinary disk queries
do not allocate this table.

## Query costs

`":memory:"` requests an ephemeral, unlinked file. Work files also use
`std::env::temp_dir()`. Set `TMPDIR` to a private disk-backed directory
with room for the hash index, state metadata, DFS frames and LTL product.
Work files close at the end of use. Queries restart from scratch.

Invariant checks scan states in BFS order. Eventuality uses a file-backed
three-color DFS. Fair LTL stores the negated tableau product and both
directions of its arcs on disk. Iterative Kosaraju passes find components
and remove sources enabling an unsatisfied strong class. A returned tour is
replayed and checked again on its states and all their immediate successors.
Both the fairness-feasibility search and formula search honor the product
caps. Output traces, callback results, a single row, the working tableau and
the witness neighborhood still consume RAM. No physical disk quota or hard
process memory limit is imposed.

[Disk tests](../tests/temporal/src/disk.rt) exercise recovery, collisions,
corruption, limits, multiple acceptance goals and differential checks against
the in-memory engine.
