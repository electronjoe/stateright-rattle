# Semantics

What the exact graphs and temporal checks of [`stateright/`](../stateright/src/temporal.rt) mean. The engines
and [`frontend/`](../frontend/src/lib.rt) use the same definitions. The reference is [pinned here](../tests/stateright-tl.rev).

## The graph

`Graph::explore` starts at the initial states and follows every action. States are equal if `Eq` says so,
not if their hashes agree. The result is always the whole reachable graph: a limit, a timeout, a state
outside `within_boundary` or an empty set of initial states is an error with a `Reason`, and the engines
report it as `Inconclusive`.

A run is an infinite path from an initial state. So that every state has a next one, a stutter, which is a
step from a state to itself without an action, is added

- in `Mode::Terminal` at the states without transitions, so a finished system rests forever, and
- in `Mode::Tlc` at every state, as in TLA+'s `[Next]_vars`, so nothing is live without fairness.

An action whose `next_state` is `None` is no transition. A state atom looks at the current state. A step atom looks at
the step that is taken from it, and in the engines is false on a stutter.

## Questions

| Question | Verdict |
|---|---|
| `invariant(p)` | `Verified` if p holds in every reachable state, or else `Violated` with a shortest path |
| `reach(p)` | `Witness` with a shortest path, or `Unreachable` |
| `always_reachable(p)` | `Verified` if every reachable state has a path to p (AG EF p), or else `Violated` with a path to a state that has none |
| `check(f, fairness)` | `Verified` if every fair run satisfies the linear formula f, or else `Violated` with one that doesn't |
| `check_ctl`, `check_ctl_star` | `Verified` if every initial state satisfies the formula, or else `Violated` with one that doesn't and no path. For a CTL formula AG f, the path leads to a state without f |

`Inconclusive` means that there is no answer. Its `Reason` says why.

## Linear formulas

A run is a sequence of positions 0, 1, 2 and so on, and a formula holds of a run if it holds at position 0.

| Formula | Holds at position i if |
|---|---|
| `f.next()` | f holds at i + 1 |
| `f.until(g)` | g holds at some j ≥ i, and f at each position from i up to j - 1 |
| `f.release(g)` | g holds from i up to and including the first position where f holds, or forever |
| `f.weak_until(g)` | `f.until(g)` holds, or f holds from i on |
| `f.eventually()` | f holds at some j ≥ i |
| `f.always()` | f holds at every j ≥ i |
| `f.leads_to(g)` | at every j ≥ i where f holds, `g.eventually()` holds |

## Fairness

An assumption names a set of steps. It is enabled in a state if a real transition from there belongs to the set, unless
you say otherwise with `Fairness::enabled`.

- Weak: if it is enabled from some position on, then it is taken infinitely often.
- Strong: if it is enabled infinitely often, then it is taken infinitely often.

A check looks only at runs that meet every assumption. If there is no such run, any formula would hold, so
the answer is `Inconclusive` with `NoFairBehavior` instead.

## Counterexamples

A `Trace` has a start, a prefix and a cycle that repeats forever. Each hop is a state and the position of
an edge in its row. A linear counterexample always has a cycle, and the others never do. Engines may pick different
runs for one violated formula, and only direct queries promise a shortest path.
