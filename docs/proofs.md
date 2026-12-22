# What is proved

`kernel/` holds small checkers. Untrusted code searches for a verdict and hands over a certificate or a
trace, and a checker says whether it is right. Rattle proves for each public function what an answer of
`true` (or `Some`) means. No proof uses an axiom, `proved = False` or `unproved`.

| Crate | Folder | Subject |
|---|---|---|
| `sr_kernel` | `kernel/` | Invariants, traces, "eventually" and "can always recover" on finite graphs |
| `sr_kernel_word` | `kernel/word/` | Temporal logic and fairness on a lasso |
| `sr_kernel_fair` | `kernel/fair/` | Absence of fair paths, for weak and strong fairness |

Check them with `tools/prove.sh //kernel:sr_kernel //kernel/word:sr_kernel_word //kernel/fair:sr_kernel_fair`.
The claims themselves are short. Read `specs/Claims.antt` of a crate and the `ensures` clauses in its
`src/lib.rt`. `specs/Parts.antt`, `lemmas/` and `proofs/` can be skipped, since the compiler checks them.

## Which verdicts are certified

`certify/` wraps the engines and `frontend/`. It rebuilds the graph from the client's rows, asks the kernel about each
verdict of the final report, and turns a refusal into an error. The report's `certified` says how many verdicts the
kernel confirmed.

| Query | `Verified`, `Unreachable` | `Violated`, `Witness` |
|---|---|---|
| `invariant`, `reach` | certified | certified |
| `recover` | certified | certified |
| `ltl`, with or without fairness | certified for G p, F p, G F p, F G p, G (p → F q) and "p leads to q", where p and q have no temporal operators | certified for every formula |
| `ctlstar` | not certified | not certified |

Verdicts of `bin/stateright-both` that only one checker reaches are `Inconclusive`, so they aren't certified either. The
library crates `stateright/` and `checker/` return their verdicts without this check, and history reports have none.

## Terms

A graph is `out`, where `out[s]` lists the target states of the slots of state `s`, and `roots`. A state
is an index. A set of states is a `&[bool]`, and lacks the states beyond its end. A path has a state and a
slot at each position. `Reachable`, `Run` (an infinite path from a root), `In` and the other words below
are definitions in `Claims.antt`. A column holds a bit for each position of a lasso.

## Claims

### `sr_kernel`

| Function | Clause | Meaning of `true` |
|---|---|---|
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

### `sr_kernel_word`

A lasso has `size` positions, and the last one is followed by position `knot`. `endless` and `repeated`
turn columns into infinite words. `Truth` is the usual meaning of temporal logic at a position of an
infinite word, by recursion over the formula. `Spells table i formula` says that row `i` of the table is
that formula, with the rows that it refers to.

| Function | Clause | Meaning of `Some(answer)` |
|---|---|---|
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

| Function | Clause | Meaning of `true` |
|---|---|---|
| `unfair` | `sound` | No infinite path that is fair to every class stays in `live` from some point on. |
| `no_fair_run` | `sound` | No infinite path from a root is fair to every class. |
| `leads_to` | `sound` | On every fair path from a root, `trigger` is followed by `goal`. |

A generalized Büchi condition is a weak class that is always enabled, so `no_fair_run` also shows that a
product automaton has no accepting run.

## How to read them

- *Only one direction.* `false` and `None` promise nothing. A checker may refuse a correct verdict, for
  example if its certificate is malformed. Only `satisfies`, `weakly_fair` and `strongly_fair` decide.
- *Infinite paths.* `eventually`, `no_fair_run` and `leads_to` speak of infinite paths only. A state without
  successors ends every path into it, so a behavior that stops there would go unnoticed. Callers have to
  complete the graph first, and `complete` checks that they did.
- *No classical axiom.* `Often` ("infinitely often") and `LeadsTo` are stated as "it isn't the case that it
  never happens after `i`". A classical reader can take that for "it happens at some `j ≥ i`". Nothing here
  computes such a `j`.
- *Extreme values.* `s >= usize::MAX` can't be an index, and ranks are below `usize::MAX`, so nothing
  overflows. `#![total]` makes the compiler check that no function panics or loops forever.
- *Time.* Each check is linear in the graph and its certificate. `unfair` is linear for each level, and
  `satisfies` for each row of the table.

## What is trusted

- Rattle's checker and its model of x86-64, as its own documentation describes. The compiler in
  `.toolchain/` is a community build, pinned by hash in `tools/setup.sh`.
- `specs/Claims.antt` of each crate, which has to say what we mean.
- The caller. A checker can't know whether `out`, the roots and the sets describe the user's model.
  `certify/` builds them from the client's rows, adds the stutters, translates the protocol's operators to
  the kernel's and matches the shapes above. That code isn't proved to be right.
- The search itself, for verdicts that aren't certified. For "Verified" of any other linear formula, the kernel could
  show that the product automaton has no accepting run, but nobody has proved that the tableau accepts every word
  that violates the formula.
- Everything outside `kernel/`. The compiler proves only that this code is memory-safe. It could still panic, run
  forever or give a wrong answer.

## Planted bugs

A theorem can be true and say nothing. So `tools/mutants.py` plants one bug at a time in a checker and
builds its crate. The build must refuse each one, and on 22 December 2026 it refused all 51:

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

## Roadmap

The most valuable first.

1. **Soundness of the tableau.** Goal: if a word violates formula `f`, then the product of its path with the
   tableau of `¬f` has a run that satisfies every until class. With `no_fair_run` this proves "Verified" for
   every formula. Check the finished product instead of verifying its construction. For each node (a state
   and a set `O` of obligations) and each edge below it, the checker recomputes the expansion of `O` by the
   edge's letter, and tests that each branch has a product edge whose target holds the branch's obligations
   and whose `taken` bits are right. Lemmas:
   - *One step*, by induction over the work list of `expand`: if all of `O` are true at position `i`, then
     some branch has all its `next` obligations true at `i + 1`, and postpones an until only if its right
     side is false at `i`. The two branches of an until are `until_step` in `kernel/word/lemmas/Words.antt`,
     and those of a release are its dual.
   - *Run*: iterate it from the initial node. A choice of branch needs `Truth` at `i`, which is undecidable,
     so the run is a relation and not a function. `Sketch` in `kernel/fair/lemmas/Peeling.antt` is such a
     relation, and `peeled_dooms` is already stated for it.
   - *Acceptance*: if an until is postponed from `i` on, then its right side is never true from `i` on, so the
     until is false at `i`, although it is an obligation there.
2. **Terminal states.** Prove the completion that adds a self-loop to each state without successors: the
   infinite paths of the completed graph are exactly the infinite paths of the original and the finite ones
   that end in a terminal state, with the last state repeated. Then "Verified" can speak of the client's own
   graph. The lemma is a case split on whether some position has a completed edge.
3. **From rows to the graph.** Move the part of `certify/` that turns the client's rows into `out`, `roots`
   and the sets into a proved crate: `out[s][k]` is the target of row `s`, slot `k`, and a set holds `s` if
   and only if the row's bit does. The proofs are loop invariants like `So_far` in
   `kernel/word/specs/Parts.antt`.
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
8. **History checkers.** `semantics/` decides linearizability by search. A proved check of a serialization
   would certify positive answers: it is a permutation of the operations that respects the real-time order,
   and each result follows from the specification. Negative answers need a proof of the search itself.
9. **Branching time.** No `ctlstar` verdict is certified yet. For CTL, a certificate is a set of states for each
   subformula. E f until g needs a rank that some edge lowers, as in `recovers`, and A f until g one that every
   edge lowers, as in `eventually`. The complement of each is checked in the same way. For CTL\*, each quantifier
   becomes a linear question from every state, so it waits for item 1.
