#!/usr/bin/env python3
"""Compares an engine with a reference engine on random graphs, formulas and fairness.

    tests/differential.py --reference PATH/stateright-engine --count 2000 [--seed 0] [--engine PATH]
    tests/differential.py --certification-only [--count 2000] [--seed 0] [--engine PATH]

Verdicts and graph statistics have to agree. Engines may choose different counterexamples to a
linear property, so those are checked here, on the lasso alone. Other traces have to be equal, since
both search breadth first. Some cases also look for the least product limits that suffice, which
compares the sizes of the products.

The reference comparison on seeds 0 through 1999 also requires the kernel to confirm every
decisive verdict on that workload. Other workloads and --certification-only measure coverage
without imposing a threshold, since certification has independent resource limits.
"""

import argparse
import json
import random
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UNARY = ["not", "next", "always", "eventually"]
BINARY = ["and", "or", "implies", "until", "weak_until", "release", "leads_to"]
REGRESSION_CASES = 2000


def case(seed):
    r = random.Random(seed)
    n = r.randrange(1, 9)
    states, steps = r.randrange(1, 4), r.randrange(1, 4)
    nodes = [dict(op="state", name=f"p{i}", left=0, right=0) for i in range(states)]
    nodes += [dict(op="step", name=f"a{i}", left=0, right=0) for i in range(steps)]

    def add(op, left=0, right=0):
        nodes.append(dict(op=op, name="", left=left, right=right))
        return len(nodes) - 1

    def linear(depth, atoms):
        if depth == 0 or r.random() < 0.15:
            return r.choice(atoms)
        if r.random() < 0.5:
            return add(r.choice(UNARY), linear(depth - 1, atoms))
        left = linear(depth - 1, atoms)
        # Sharing an operand is common in the table and matters to the size of the product.
        right = left if r.random() < 0.1 else linear(depth - 1, atoms)
        return add(r.choice(BINARY), left, right)

    def branching(depth):
        if depth == 0:
            return r.randrange(states)
        k = r.random()
        if k < 0.6:
            atoms = list(range(states)) + [branching(depth - 1) for _ in range(r.randrange(1, 3))]
            return add(r.choice(["exists", "forall"]), linear(r.randrange(1, 4), atoms))
        if k < 0.75:
            return add("not", branching(depth - 1))
        return add(r.choice(["and", "or", "implies"]), branching(depth - 1), branching(depth - 1))

    queries = []
    atoms = list(range(states + steps))
    for _ in range(5):
        fair = [
            dict(id=r.randrange(states, states + steps), strong=r.random() < 0.5)
            for _ in range(r.choice([0, 0, 1, 1, 2, 3]))
        ]
        queries.append(dict(kind="ltl", root=linear(r.randrange(0, 5), atoms), fair=fair))
    for _ in range(3):
        queries.append(dict(kind="ctlstar", root=branching(r.randrange(0, 4)), fair=[]))
    for kind in ("invariant", "reach", "recover"):
        queries.append(dict(kind=kind, root=r.randrange(states), fair=[]))
    r.shuffle(queries)

    density = r.choice([0.5, 1, 1.5, 3])
    graph = []
    for _ in range(n):
        actions = []
        for _ in range(min(6, int(r.expovariate(1 / density) + r.random()))):
            truth = [i for i in range(states, states + steps) if r.random() < 0.4]
            actions.append([f"e{r.randrange(3)}", r.randrange(n), truth])
        graph.append(dict(truth=[i for i in range(states) if r.random() < 0.5], actions=actions))
    initial = [0] + [1] * (n > 1 and r.random() < 0.3) + [0] * (r.random() < 0.1)
    # The engines don't insist on dense numbers for later states.
    names = list(range(n))
    if r.random() < 0.1:
        names = [i if i in initial else r.randrange(10**6) * 10 + i + 20 for i in range(n)]
    rows = {
        names[i]: dict(
            truth=row["truth"],
            actions=[dict(name=a, to=names[t], truth=truth) for a, t, truth in row["actions"]],
        )
        for i, row in enumerate(graph)
    }
    limits = {}
    if r.random() < 0.25:
        limits[r.choice(["states", "edges", "depth"])] = r.randrange(0, 9)
        if r.random() < 0.3:
            limits[r.choice(["states", "edges", "depth"])] = r.randrange(0, 9)
    limits["product_nodes"] = r.randrange(0, 60) if r.random() < 0.3 else 20000
    limits["product_edges"] = r.randrange(0, 120) if r.random() < 0.3 else 100000
    request = dict(
        version="stateright/1",
        mode=r.choice(["Terminal", "Tlc"]),
        initial=initial,
        limits=limits,
        nodes=nodes,
        queries=queries,
    )
    return request, rows


def run(engine, request, rows):
    with subprocess.Popen(
        [engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    ) as child:
        try:
            child.stdin.write(json.dumps(request) + "\n")
            child.stdin.flush()
            for line in child.stdout:
                message = json.loads(line)
                if "expand" not in message:
                    child.stdin.close()
                    assert child.wait(20) == 0, child.stderr.read()
                    return message
                child.stdin.write(json.dumps(rows[message["expand"]]) + "\n")
                child.stdin.flush()
            raise AssertionError("no report: " + child.stderr.read())
        finally:
            if child.poll() is None:
                child.kill()


def value(nodes, letters, entry, root):
    """The formula's value at each position of a lasso, by its plain fixed points."""
    n = len(letters)
    after = [i + 1 if i + 1 < n else entry for i in range(n)]
    memo = {}

    def fix(start, step):
        now = [start] * n
        while True:
            new = [step(i, now[after[i]]) for i in range(n)]
            if new == now:
                return now
            now = new

    def ev(i):
        if i in memo:
            return memo[i]
        node = nodes[i]
        op = node["op"]
        if op in ("state", "step"):
            out = [i in x for x in letters]
        else:
            a = ev(node["left"])
            b = ev(node["right"]) if op in BINARY else None
            if op == "not":
                out = [not x for x in a]
            elif op == "next":
                out = [a[j] for j in after]
            elif op == "always":
                out = fix(True, lambda j, v: a[j] and v)
            elif op == "eventually":
                out = fix(False, lambda j, v: a[j] or v)
            elif op == "and":
                out = [x and y for x, y in zip(a, b)]
            elif op == "or":
                out = [x or y for x, y in zip(a, b)]
            elif op == "implies":
                out = [not x or y for x, y in zip(a, b)]
            elif op == "until":
                out = fix(False, lambda j, v: b[j] or (a[j] and v))
            elif op == "weak_until":
                out = fix(True, lambda j, v: b[j] or (a[j] and v))
            elif op == "release":
                out = fix(True, lambda j, v: b[j] and (a[j] or v))
            elif op == "leads_to":
                goal = fix(False, lambda j, v: b[j] or v)
                out = fix(True, lambda j, v: (not a[j] or goal[j]) and v)
            else:
                raise AssertionError(op)
        memo[i] = out
        return out

    return ev(root)


def check_lasso(request, rows, query, trace):
    assert trace["start"] in request["initial"], "start"
    at = trace["start"]
    letters, sources, taken = [], [], []
    for part in ("prefix", "cycle"):
        entry = at
        for hop in trace[part]:
            row = rows[at]
            if hop["slot"] == -1:
                assert hop["action"] == "" and hop["to"] == at, "stutter"
                assert request["mode"] == "Tlc" or not row["actions"], "stutter at a live state"
                truth = []
            else:
                action = row["actions"][hop["slot"]]
                assert (hop["action"], hop["to"]) == (action["name"], action["to"]), "edge"
                truth = action["truth"]
            letters.append(set(row["truth"]) | set(truth))
            if part == "cycle":
                sources.append(at)
                taken.append(set(truth))
            at = hop["to"]
        if part == "cycle":
            assert trace["cycle"] and at == entry, "the cycle isn't closed"
    for f in query["fair"]:
        enabled = [any(f["id"] in a["truth"] for a in rows[s]["actions"]) for s in sources]
        if (any if f["strong"] else all)(enabled):
            assert any(f["id"] in t for t in taken), "unfair"
    assert not value(request["nodes"], letters, len(trace["prefix"]), query["root"])[0], "formula holds"


def compare(engine, reference, request, rows, tally):
    ours, theirs = run(engine, request, rows), run(reference, request, rows)
    assert ours["backend"] == theirs["backend"] and ours["version"] == theirs["version"]
    # The original has no proved checker to count for.
    stats = ours.get("complete")
    if stats is not None:
        stats = {k: v for k, v in stats.items() if k != "certified"}
    assert stats == theirs.get("complete"), (stats, theirs.get("complete"))
    assert len(ours["results"]) == len(theirs["results"]) == len(request["queries"])
    for query, a, b in zip(request["queries"], ours["results"], theirs["results"]):
        assert a["verdict"] == b["verdict"], (query, a, b)
        assert a.get("reason") == b.get("reason"), (query, a, b)
        if query["kind"] == "ltl" and a["verdict"] == "Violated":
            check_lasso(request, rows, query, a["trace"])
            check_lasso(request, rows, query, b["trace"])
        else:
            assert a == b, (query, a, b)
        tally[query["kind"], a["verdict"], a.get("reason", "")] += 1
    return ours


def certified(report, decisive):
    """A graph cut short by a limit has no complete record and no decisive results."""
    if "complete" not in report and not decisive:
        return 0
    count = report["complete"]["certified"]
    if type(count) is not int or not 0 <= count <= decisive:
        raise AssertionError(f"invalid certified count {count!r} for {decisive} decisive results")
    return count


def coverage(engine, request, rows, report):
    """Return certified, decisive and inconclusive counts per kind from the wire report."""
    groups = {}
    for q, result in zip(request["queries"], report["results"], strict=True):
        verdict = result["verdict"]
        if verdict not in ("Verified", "Violated", "Unreachable", "Witness", "Inconclusive"):
            raise AssertionError(f"unknown verdict {verdict!r}")
        groups.setdefault(q["kind"], []).append((q, verdict))
    decisive = {kind: sum(v != "Inconclusive" for _, v in group) for kind, group in groups.items()}
    total = sum(decisive.values())
    confirmed = certified(report, total)
    counts = {}
    for kind, group in groups.items():
        n = decisive[kind]
        # Only a partially confirmed mixed batch leaves the per-kind counts ambiguous.
        if not n or not confirmed:
            count = 0
        elif confirmed == total:
            count = n
        elif n == total:
            count = confirmed
        else:
            split = run(engine, {**request, "queries": [q for q, _ in group]}, rows)
            if [r["verdict"] for r in split["results"]] != [v for _, v in group]:
                raise AssertionError(f"verdict changed when measuring {kind} separately")
            count = certified(split, n)
        counts[kind] = count, n, len(group) - n
    if sum(c for c, _, _ in counts.values()) != confirmed:
        raise AssertionError(f"per-kind certification counts {counts} disagree with total {confirmed}")
    return counts


def show_coverage(totals, gaps):
    print("kind       certified   decisive  inconclusive  coverage")
    for kind in [*sorted(totals), "total"]:
        row = sum(totals.values(), Counter()) if kind == "total" else totals[kind]
        confirmed, decisive = row["certified"], row["decisive"]
        ratio = f"{confirmed / decisive:.2%}" if decisive else "n/a"
        print(f"{kind:10} {confirmed:9} {decisive:10} {row['inconclusive']:13} {ratio:>9}")
    for kind in sorted(gaps):
        print(f"{kind} had uncertified verdicts in {len(gaps[kind])} cases, first seeds {gaps[kind][:10]}")


def sizes(engine, reference, request, rows, tally):
    """Finds the least limit that suffices for each query, and checks it with the reference."""
    for query in request["queries"]:
        if query["kind"] not in ("ltl", "ctlstar"):
            continue
        for name in ("product_nodes", "product_edges"):

            def exceeded(who, limit):
                bounded = {**request, "limits": {name: limit}, "queries": [query]}
                return run(who, bounded, rows)["results"][0].get("reason") == "Product"

            high = 1
            while high < 4096 and exceeded(engine, high):
                high *= 2
            low = 0
            while low < high:
                mid = (low + high) // 2
                if exceeded(engine, mid):
                    low = mid + 1
                else:
                    high = mid
            assert exceeded(reference, high) == exceeded(engine, high), (query, name, high)
            if high:
                assert exceeded(reference, high - 1), (query, name, high)
            tally["size", name, ""] += 1


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    args.add_argument("--engine", default=str(Path(__file__).resolve().parents[1] / "bin/stateright-engine"))
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument("--reference")
    mode.add_argument("--certification-only", action="store_true", help="measure without a reference engine")
    args.add_argument("--count", type=int)
    args.add_argument("--seed", type=int, default=0)
    args.add_argument("--jobs", type=int, default=2)
    args.add_argument("--sizes", type=int, default=20, help="measure the products of one case in this many")
    args = args.parse_args()
    if args.count is None:
        args.count = REGRESSION_CASES if args.certification_only else 500
    tally, failed, totals, gaps = Counter(), [], {}, {}

    def one(seed):
        request, rows = case(seed)
        local = Counter()
        try:
            if args.certification_only:
                report = run(args.engine, request, rows)
            else:
                report = compare(args.engine, args.reference, request, rows, local)
                if args.sizes and seed % args.sizes == 0:
                    sizes(args.engine, args.reference, request, rows, local)
            return seed, local, coverage(args.engine, request, rows, report)
        except (AssertionError, KeyError, IndexError, ValueError, subprocess.TimeoutExpired) as e:
            print(f"seed {seed}: {type(e).__name__}: {str(e)[:600]}", file=sys.stderr)
            return seed, local, None

    with ThreadPoolExecutor(args.jobs) as pool:
        for seed, local, counts in pool.map(one, range(args.seed, args.seed + args.count)):
            tally.update(local)
            if counts is None:
                failed.append(seed)
                continue
            for kind, (confirmed, decisive, inconclusive) in counts.items():
                totals.setdefault(kind, Counter()).update(
                    certified=confirmed, decisive=decisive, inconclusive=inconclusive
                )
                if confirmed < decisive:
                    gaps.setdefault(kind, []).append(seed)
    for key, n in sorted(tally.items()):
        print(f"{n:8} {' '.join(k for k in key if k)}")
    show_coverage(totals, gaps)
    if args.certification_only:
        print(f"{args.count - len(failed)} cases measured, {len(failed)} failed")
    else:
        print(f"{args.count - len(failed)} cases agree, {len(failed)} differ")
        if args.seed == 0 and args.count == REGRESSION_CASES and gaps:
            sys.exit("The certification regression workload has uncertified decisive verdicts")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
