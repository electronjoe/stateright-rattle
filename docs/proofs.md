# What is proved

`kernel/` holds small checkers. Untrusted code searches for a verdict and hands over a certificate or a
trace, and a checker says whether it is right. Contracts also specify how to construct the graph rows,
state labels and words used as inputs to these checks. The five project kernels use no axiom, `proved = False` or `unproved`.

| Crate | Folder | Subject |
|---|---|---|
| `sr_kernel` | `kernel/` | Finite graphs, stutters, state labels, traces, invariants, recovery, eventualities and quantifier evidence |
| `sr_kernel_word` | `kernel/word/` | Temporal logic and fairness on a lasso |
| `sr_kernel_fair` | `kernel/fair/` | Absence of fair paths, for weak and strong fairness |
| `sr_kernel_ltl` | `kernel/ltl/` | Any formula of linear temporal logic on every fair path |
| `sr_kernel_history` | `kernel/history/` | Monotonic reads, read-your-writes and transaction version comparisons |

Check them with `tools/prove.sh //kernel/...`.
The claims themselves are short. Read `specs/Claims.antt` of a crate and the `ensures` clauses in its
`src/lib.rt`. `specs/Parts.antt`, `lemmas/` and `proofs/` can be skipped, since the compiler checks them.

## Search and evidence in the temporal library

The Rust-to-Lean proof of the upstream serial checker applies to the Rust implementation
at its documented revisions. Rattle's signed tableau and shared product are search code.
Names such as `check_kernel_ctl_star` identify the corresponding search strategy. They
do not establish a proof of that implementation. The optional Lean Lasso worker has its
own scope, beginning with its decoded problem. Comparing two answers tests agreement.

An exported [Lean CTL instance](temporal-examples.md) can separately prove a claim about
its concrete tables. It leaves model extraction and translation outside the claim.

## Which verdicts are certified

`certify/` wraps the engines and `frontend/`. It rebuilds the graph from recorded client rows and
checks each decisive verdict. A rejected certificate is an error. If a check exceeds its budget,
the engine retains the verdict and leaves it out of the report's `certified` count. Inconclusive
answers, including one-sided results in `stateright-both`, never count.

| Query | `Verified`, `Unreachable` | `Violated`, `Witness` |
|---|---|---|
| `invariant`, `reach`, `recover` | certified | certified |
| `ltl`, with or without fairness | certified within budget | certified |
| `ctlstar` | certified within budget | certified within budget |

For verified LTL, G p, F p, G F p, F G p, G (p → F q) and "p leads to q" with propositional p and q
can be checked on the graph itself. Other formulas use the product of `sr_kernel_ltl`. Its cost
estimate is edges × rows × 2^aims. The limits are 50 million row evaluations per pass and
200 million including certificate rounds. There can be at most 14 distinct aims. At 13 or 14,
edges × 2^aims must also fit within 262,144. The node count must fit below the reserved u32 sentinel.

For CTL\*, the protocol supports state atoms and no fairness. `certify/src/branch.rt` processes the
needed quantifiers from the inside out, once per shared node. For A f it asks whether every path
satisfies f. For E f it asks the same question about ¬f. A counterexample establishes a false A
or a true E at its start. Each such lasso is checked on the concrete graph, projected into a word
and evaluated. For all other states a single all-path certificate proves the opposite result.
`quantified` checks that every state has the right kind of evidence. The remaining Boolean rows
are evaluated across all states, then the checker requires every root to be true or the reported
refuting root to be false.

For each quantifier the search builds one product and computes its accepting region once.
It selects a first step separately for each source. A short tour can supply a witness when
its cycle meets all obligations. Otherwise the fair search starts at the selected product
node. Each witness still has to pass the kernel checks. The joint proof restricts the
same product to the remaining roots.

The CTL\* cost estimate still charges one search per state plus a joint check against the 50 million
limit per quantifier. The formula traversal, label and atom tables also have limits of four million
entries each. A skipped inner quantifier leaves the whole verdict uncertified.

### Other entry points

These checks are separate from the engine counter.

- Classic reports support `report.certify(name, max_states)` and `report.certify_all(max_states)`.
  They rebuild the concrete in-bound graph using full state equality and check safety, reachability,
  recovery, eventuality and leads-to results. They refuse unfinished reports, missing verdicts,
  fair eventualities and exhausted state budgets. Search performs this extra pass only on request.
- A disk checkpoint supports `validate_invariant(predicate, &claim, max_bytes)` and
  `validate_eventually(predicate, &claim, max_bytes)` without fairness. The graph is audited and
  projected into memory on demand. `validation_bytes()` estimates the larger logical budget including
  ranks and the traversal stack. It excludes allocator overhead, a temporary row and codec or callback
  storage. A rejected claim returns `Ok(false)`. A budget or storage failure is an error.
- `history::check` rechecks conclusive register, session and transaction reports.
  `certify_register` checks a valid serialization as a path through permitted real-time transitions.
  For a violation it checks an invariant excluding any complete serialization, with at most 100,000
  reachable configurations. `certify_session` checks each cited pair and rules out every omitted
  anomaly kind. A witness need not be the first. `certify_transaction_cycles` covers presence and
  absence of G1c, G-single and G2-item on the constructed dependency graph. `certify_transactions`
  also checks G1a, P4 and Long Fork against a separate grouping of versions by item. These checks
  preserve the history JSON format.

### Reproducing verdict coverage

The standard workload uses seeds 0 through 1,999 and 11 queries per seed. Its denominator is
every decisive verdict, including any that exceeded a certificate budget. Inconclusives are
reported separately. The baseline is [ae1dd8c](https://github.com/electronjoe/stateright-rattle/commit/ae1dd8c323d2425b19ef052e594f48adf245cd1d).

| Kind | Baseline certified | Now certified | Decisive | Inconclusive |
|---|---:|---:|---:|---:|
| Invariant | 1,853 | 1,853 | 1,853 | 147 |
| Reach | 1,853 | 1,853 | 1,853 | 147 |
| Recover | 1,853 | 1,853 | 1,853 | 147 |
| LTL | 8,851 | 8,853 | 8,853 | 1,147 |
| CTL\* | 0 | 5,301 | 5,301 | 699 |
| Total | 14,410 (73.10%) | 19,713 (100%) | 19,713 | 2,287 |

```sh
tools/build.py -O
tests/differential.py --certification-only --count 2000
# With the Rust reference built by tests/reference.sh
tests/differential.py --reference .reference/frontends/engine/target/release/stateright-engine --count 2000
```

Use the current script with `--engine PATH` to measure a different binary. The reference run
also compares answers and fails on a certification gap for this fixed workload. Larger inputs
can still exceed the budgets above. The five rows measure engine verdicts only.

A separate run with `--seed 2000 --count 8000 --sizes 0` agreed with the Rust reference on
all 8,000 additional cases. The kernel confirmed all 78,524 decisive verdicts. There were
9,476 inconclusives. This run omits the extra product size comparisons.

### Comparing declared contracts

`tools/proof_inventory.py ae1dd8c` and `tools/proof_inventory.py 62372cc` read the
baseline and the proof coverage update directly from Git. Each named or unnamed `ensures` clause counts once,
including clauses on private helpers. Public clauses form a subset. They express
postconditions on the functions a caller can use.

| Kernel | Baseline clauses | At `62372cc` | Baseline public clauses | Public at `62372cc` |
|---|---:|---:|---:|---:|
| Graph | 33 | 46 | 15 | 30 |
| Word | 27 | 30 | 5 | 8 |
| Fairness | 18 | 20 | 4 | 6 |
| LTL | 39 | 41 | 2 | 4 |
| History | 0 | 7 | 0 | 6 |
| Total | 117 | 144 | 26 | 54 |

The kernel grew from 1,439 to 1,680 physical `.rt` lines. That gives **12.30 to 11.67
kernel lines per clause**. Using all production `.rt` lines (22,988 to 24,473) gives
196.48 to 169.95 lines per kernel clause. Both counts include blanks and comments.
Production excludes `tests/`, `examples/` and `integration/`. The inventory reports
AnTT lines separately.

The [first performance changes](benchmarks.md) brought the production count
to 25,151 lines, or 174.66 lines per kernel clause. The
[second round](benchmarks-round-2.md) brought it to 25,385 lines, or 176.28
lines per kernel clause. Both rounds left the kernel, its 144 clauses and its
11.67 lines per clause unchanged. The search optimizations are outside the
proof boundary.

One clause can require several proofs or follow immediately from the code.
Use these counts to inspect changes in scope. Evaluate the strength of each claim
by reading its specification, checking it with the prover and testing whether a
relevant mistake is detected.

## Terms

A graph is `out`, where `out[s]` lists the target states of the slots of state `s`, and `roots`. A state
is an index. A set of states is a `&[bool]`, and lacks the states beyond its end. A path has a state and a
slot at each position. `Reachable`, `Run` (an infinite path from a root), `In` and the other words below
are definitions in `Claims.antt`. A column holds a bit for each position of a lasso.

## Claims

### `sr_kernel`

| Function | Clause | Guarantee |
|---|---|---|
| `complete_row` | `when`, `stutter`, `unchanged` | Append just the self-loop for TLC mode or an empty row. All original slots keep their order and targets. |
| `state_column` | `size`, `each` | The bit at each state equals the requested polarity exactly when the truth list contains the atom. |
| `disjoint` | `sound`, `overlap` | No shared element if true, a common element if false. |
| `all_roots` | `sound` | Every initial state has a true label. |
| `false_root` | `initial`, `present`, `refutes` | The cited initial state has an explicit false label. |
| `quantified` | `shape`, `sound` | Every state is covered by a witness or a remaining root with the appropriate polarity. |
| `invariant` | `sound` | Every reachable state is in `holds`. |
| `closed` | `sound` | `inside` has the roots, and no edge leaves it. |
| `reaches` | `walk`, `sound` | The hops are edges from the root `start` to `end`, so `end` is reachable. |
| `complete` | `sound` | Every reachable state has a successor. |
| `eventually` | `sound` | Every infinite path from a root visits `goal`. |
| `lasso` | `path`, `some`, `slots` | Following `prefix` and then `cycle` forever is an infinite path from a root. |
| `escapes` | `sound` | An infinite path from a root avoids `goal`. |
| | `refutes` | So not every one visits it. |
| `recovers` | `sound` | From every reachable state, some path leads to `goal`. |
| `trapped` | `reached`, `stuck` | The hops lead to `end`, and no path leads from there to `goal`. |
| | `refutes` | So `recovers` is false. |

The lemma `quantifier_correct` in `kernel/lemmas/Paths.antt` connects this coverage to existence
of a path conditional on the witnessed states having such a path and the remaining states having
none. Matching the evidence to the same translated subformula is still the caller's responsibility.

### `sr_kernel_word`

A lasso has `size` positions, and the last one is followed by position `knot`. `endless` and `repeated`
turn columns into infinite words. `Truth` is the usual meaning of temporal logic at a position of an
infinite word, by recursion over the formula. `Spells table i formula` says that row `i` of the table is
that formula, with the rows that it refers to.

| Function | Clause | Guarantee for `Some` |
|---|---|---|
| `evaluate` | `shape`, `rows`, `each` | The lasso is well shaped and each row gives the formula's truth at every represented position. |
| `satisfies` | `spells` | Row `root` does spell a formula. |
| | `sound` | `answer` is `true` if and only if the infinite word satisfies it at position 0. |
| | `shape` | `knot < size`, and each atom's column has length `size`. |
| `weakly_fair` | `sound` | `answer` is `true` if and only if FG enabled → GF taken. |
| `strongly_fair` | `sound` | `answer` is `true` if and only if GF enabled → GF taken. |

### `sr_kernel_fair`

A class of actions is weak or strong, and it has a bit `enabled` for each state and `taken` for each edge.
The certificate is a list of levels. A level numbers the components of a set of states, and names for each
component a class that no edge within it takes. That is the format of `stateright/src/temporal/streett.rt`,
where `Missing::Cycle` becomes any number that isn't a class.

| Function | Clause | Guarantee |
|---|---|---|
| `marked` | `present`, `absent` | An action atom occurs at the specified slot, or at any slot if none was specified. A false answer excludes every eligible pair. |
| `unfair` | `sound` | No infinite path that is fair to every class stays in `live` from some point on. |
| `no_fair_run` | `sound` | No infinite path from a root is fair to every class. |
| `leads_to` | `sound` | On every fair path from a root, `trigger` is followed by `goal`. |

### `sr_kernel_ltl`

A `Problem` is a table of rows with its `root`, a graph with roots, the truth of each atom by state and slot,
and classes of actions. `AllSatisfy` says that every infinite path from a root that is fair to every class
satisfies the formula at position 0 (`Meets`).

| Function | Clause | Guarantee |
|---|---|---|
| `project` | `size`, `values` | One letter per hop from the indicated atom at the source and slot. A missing bit is false. |
| `verified` | `spells` | Row `root` does spell a formula. |
| | `sound` | Every fair path from a root satisfies the formula that row `root` spells. |

No tableau has to be trusted, because the kernel defines a product of its own and checks the certificate against
it. A node is a state with a guess: one bit for each row whose truth at the next position matters, which are the
operand of each next, and each until and release. A step of the graph and a guess for its target determine the
truth of all rows at its source. The certificate has a set of nodes that contains every violating path after
its first step, and rounds as in `sr_kernel_fair`. An until that is true and a release that is false act as
weak classes, which their second operand fulfils.

`tests/kernel_ltl/src/search.rt` builds such certificates with the search of `stateright/`.

### `sr_kernel_history`

`regression` proves both `sound` and `absent` for two positions. A read regresses when a previous
access by the same client ended by its start and has a larger version. The earlier access must
be a read for monotonic reads or a write for read-your-writes. `consistent` proves that no pair
regresses for the requested kind. Input position need not agree with time order.

For reads by committed transactions the following three predicates give an equivalence
(`exact`) over versions of a single item.

- `dirty` recognizes an aborted source of a non-initial read from a different writer (G1a).
- `intervenes` recognizes an update by a different writer strictly between a clean read and
  the reader's own update (P4). The search reports the nearest committed successor. The checker
  accepts any intervening committed write.
- `newer` checks one side of a Long Fork. Distinct readers must observe different clean versions
  and the newer writer must be distinct from both. The caller looks for the opposite observation
  between the same two readers and checks disjointness of the writers' full write sets.

The grouping by item, writer lookup, filtering of aborted transactions, enumeration of candidates
and joining the two sides of a fork remain outside the proofs.

## How to read them

- *Direction.* A checker may refuse a correct verdict, for example if its certificate is malformed.
  A negative answer has a guarantee only where the contract explicitly gives one, as in `regression`
  or `marked`. For `Option` results the claims apply to `Some`.
- *Infinite paths.* `eventually`, `no_fair_run`, `leads_to` and `verified` speak of infinite paths only. A state
  without successors ends every path into it, so a behavior that stops there would go unnoticed. Callers have
  to complete the graph first, and `complete` checks that they did.
- *No classical axiom.* `Often` ("infinitely often") and `LeadsTo` are stated as "it isn't the case that it
  never happens after `i`". A classical reader can take that for "it happens at some `j ≥ i`". Nothing here
  computes such a `j`. For the same reason `Meets` of `sr_kernel_ltl` states or, until and release by double
  negation, while `Truth` of `sr_kernel_word` states them directly. `same_meaning` in
  `kernel/ltl/lemmas/Meaning.antt` proves that the two agree if the law of excluded middle holds.
- *Extreme values.* `s >= usize::MAX` can't be an index, and ranks are below `usize::MAX`, so nothing
  overflows. `#![total]` makes the compiler check that no function panics or loops forever.
- *Time.* Session consistency compares every pair. Graph checks are linear in the graph and its
  certificate per pass. `unfair` is linear for each level, and
  `satisfies` for each row of the table. `verified` tries every guess on every edge, so a round takes time in
  proportion to edges × rows × 2^aims. Its caller has to limit the aims.

## What is trusted

- Rattle's checker and its model of x86-64, as its own documentation describes. The compiler in
  `.toolchain/` is a community build, pinned by hash in `tools/setup.sh`.
- `specs/Claims.antt` of each crate, which has to say what we mean.
- The caller. A checker can't know whether `out`, the roots and the sets describe the user's model.
  The kernel checks individual row completion, label extraction, action marks and word projection.
  Protocol decoding, dense ID remapping, table assembly, operator translation, quantifier dispatch,
  model callbacks, conversion of histories into graphs and disk I/O remain trusted.
- The search itself, for verdicts that aren't certified.
- Everything outside `kernel/`. The compiler proves only that this code is memory-safe. It could still panic, run
  forever or give a wrong answer.

## Planted bugs

`tools/mutants.py` plants one bug at a time in a checker and builds its crate.
It also checks the clean crate before and after each group. Run it in a clean checkout
without other builds reading the same files.

`tools/mutants.py evidence` selects the 28 mutations that exercise the added contracts.
On 26 December 2026 the prover refused all 28 and accepted the clean builds of all five kernels.

| Kernel | Mutations | Examples |
|---|---:|---|
| Graph | 11 | Incorrect stutter, omitted witness, reversed quantifier, spurious overlap |
| Word | 2 | Missing result rows or inverted columns |
| Fairness | 2 | Wrong action slot or missed enabled action |
| LTL | 2 | Reading a different source or slot during word projection |
| History | 11 | Merging clients, ignoring endpoint ties, accepting an update at the observed version |

The original suite covered 73 mutations. All 73 were refused on 22 December 2026.

- `sr_kernel` (22): invariant skips the predicate, invariant skips the certificate, closed skips the roots,
  closed skips the edges, reaches skips the root, a trace may jump, a trace may end elsewhere, complete allows
  a dead end, complete allows a missing state, a rank may stay the same, a path may leave the ranked states,
  eventually skips the roots, a lasso needs no root, a lasso may have an empty cycle, a cycle may stay open,
  escapes skips the prefix, escapes skips the cycle, recovers accepts any successor, recovers may leave the
  ranked states, recovers skips the roots, trapped skips the goal, trapped skips the closed set.
- `sr_kernel_word` (15): the answer is another position's, the answer is another row's, the knot may be past
  the end, a row may refer to itself, and is or, until swaps its operands, next stops at the last position,
  until lacks the first sweep, until starts from true, until ignores its first operand, release forgets a
  negation, weak fairness needs a step, weak fairness looks at the prefix, strong fairness looks at the
  prefix, strong fairness always needs a step.
- `sr_kernel_fair` (14): a run may start outside, levels may leave states over, levels aren't checked, all
  states go on to no level, a weak class may be disabled, weak classes pass states on, a component may rise, a
  component without a class may have edges, an edge within a component may take the class, a missing class
  permits every edge, pending may lack a trigger, a path may leave pending, leads_to skips the certificate,
  leads_to skips the closed set.
- `sr_kernel_ltl` (22): the root may be missing, the table isn't checked, starts may lack a root, the live set
  may stay open, rounds aren't checked, nodes may be left over, a row may refer to itself, an until may take
  any aim, a guess is always false, a start is one where the formula holds, what live nodes lead to may be
  dead, a component may rise, a component may have edges without a reason, a weak class may be disabled, the
  class may be taken, an until may be fulfilled, a true release may be blamed, until ignores its first
  operand, release ends without its second operand, next reads the present, guesses share a code, strong
  classes pass no states on.

## Roadmap

The most valuable first.

1. **Larger products.** `sr_kernel_ltl` tries all 2^aims guesses on every edge, although few of them are ever
   reached, so `certify/` leaves large products uncertified. To avoid that limit, check a certificate over the sets of
   obligations of the engine's own tableau. The missing step is by induction over the work list of `expand`: if all
   obligations are true at position `i`, then some branch has all its `next` obligations true at `i + 1`, and it
   postpones an until only if the right side is false at `i`. `settle` in `kernel/ltl/lemmas/Settling.antt` handles
   the rest, since it speaks of positions whose node nobody can compute.
2. **Terminal states.** Lift the single-row stutter contract to a theorem about paths in deadlock mode.
   Show that the
   infinite paths of the completed graph are exactly the infinite paths of the original and the finite ones
   that end in a terminal state, with the last state repeated. Then "Verified" can speak of the client's own
   graph. The lemma is a case split on whether some position has a completed edge.
3. **From rows to the graph.** Prove that dense state numbering preserves initial states and
   transitions, then compose it with the row, state column and action mark contracts.
4. **Exploration.** Prove a breadth-first search: every state that it returns is reachable, and the returned
   set is closed. Then no certificate is needed for invariants. Loop invariant: visited states are
   reachable, and every edge from a processed state leads to a visited one. The visited set can be a
   `&mut [bool]`, since states are indices.
5. **Certificates from the kernel.** Prove that the checkers accept what a correct search finds, so a refusal
   always means a bug. For `eventually`: if every path visits `goal`, then the longest distance to it is a
   rank that `falls_at` accepts. This needs a proof that a finite graph without a cycle outside `goal` bounds
   its paths, by the pigeonhole principle. For `satisfies`: a well-formed table and word never give `None`.
6. **Shortest counterexamples.** `reaches` accepts any path. With a distance for each state that grows by at
   most 1 along edges, no path to a violation is shorter than the least distance of one. By induction over
   `Leads`.
7. **Symmetry and partial orders.** If a permutation of the states maps edges to edges and keeps a set, then
   it keeps `Reachable`. By induction over `Leads`. Representatives of symmetric states then suffice for
   invariants.
8. **History checkers.** Prove the translation from register operations to prefix configurations
   and from transactions to dependency edges and observations. Prove that the enumeration covers
   every matching version pair and fork.
9. **Branching time.** Prove the recursive translation of CTL\* syntax and the composition of
   quantifier evidence with the all-path and word semantics. That would remove the remaining trust
   in the code that dispatches each subformula and connects the checks.
