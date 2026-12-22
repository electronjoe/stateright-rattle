#!/usr/bin/env python3
"""Compares two engines on random graphs and queries, as clients see them.

    tests/differential_upstream.py --oracle PATH [--engine bin/stateright-upstream] [--cases N] [--seed S]

The oracle is the Rust `stateright-upstream` of Stateright Frontends 0.4.0. Reports have to be equal but
for their traces, each of which has to be a run of the graph that shows what its verdict says. Broken
clients have to make both engines fail.
"""

import argparse
import collections
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNARY = ["not", "next", "always", "eventually", "exists", "forall"]
BINARY = ["and", "or", "implies", "until", "weak_until", "release", "leads_to"]


class Table:
    """The formula table of a request. The first rows are `p`, `q`, then the step atoms."""

    def __init__(self, steps):
        self.nodes = []
        self.states = [self.add("state", name=n) for n in ("p", "q")]
        self.steps = [self.add("step", name=f"a{i}") for i in range(steps)]

    def add(self, op, left=0, right=0, name=""):
        self.nodes.append({"op": op, "name": name, "left": left, "right": right})
        return len(self.nodes) - 1


def predicate(r, t, size=2):
    if size == 0 or r.random() < 0.5:
        return r.choice(t.states)
    if r.random() < 0.3:
        return t.add("not", predicate(r, t, size - 1))
    return t.add(r.choice(["and", "or", "implies"]), predicate(r, t, size - 1), predicate(r, t, size - 1))


def linear(r, t, size):
    if size == 0:
        return r.choice(t.states + t.steps)
    if r.random() < 0.5:
        return t.add(r.choice(UNARY[:4]), linear(r, t, size - 1))
    return t.add(r.choice(BINARY), linear(r, t, size - 1), linear(r, t, size - 1))


def ltl(r, t):
    """Mostly one of the shapes that the engine supports."""
    p = lambda: predicate(r, t)
    shape = r.randrange(8)
    if shape == 0:
        return t.add("eventually", p())
    if shape == 1:
        return t.add("always", p())
    if shape == 2:
        return t.add("leads_to", p(), p())
    if shape == 3:
        a, b = p(), p()
        return t.add("always", t.add("implies", a, t.add("eventually", b)))
    if shape == 4:
        return t.add("always", t.add("eventually", p()))
    if shape == 5:
        return t.add("eventually", t.add("always", p()))
    return linear(r, t, r.randrange(4))


def query(r, t):
    kind = r.choice(["invariant", "reach", "recover", "ctlstar"] + ["ltl"] * 6)
    if kind == "ltl":
        fair = [
            {"id": r.choice(t.steps), "strong": r.random() < 0.5}
            for _ in range(r.choice([0, 0, 0, 1, 1, 2, 3, 17] if r.random() < 0.2 else [0, 1, 1, 2, 3]))
        ] if t.steps else []
        return {"kind": kind, "root": ltl(r, t), "fair": fair}
    if kind == "ctlstar":
        path = t.add(r.choice(["always", "eventually"]), predicate(r, t))
        return {"kind": kind, "root": t.add(r.choice(["forall", "exists"]), path), "fair": []}
    return {"kind": kind, "root": r.choice(t.states), "fair": []}


def graph(r, t, size):
    """The rows in discovery order, as a client would number them."""
    n = r.randint(1, size)
    fanout = r.choice([1, 1.5, 2, 3])
    density = r.choice([0.1, 0.3, 0.5, 0.9])
    edges = [[] for _ in range(n)]
    for v in range(n):
        while r.random() < fanout / (fanout + 1):
            # Local edges make deep graphs, and others make large components.
            to = r.randrange(n) if r.random() < 0.5 else min(n - 1, v + 1)
            edges[v].append((f"m{r.randrange(4)}", to, [s for s in t.steps if r.random() < 0.4]))
    truth = [[s for s in t.states if r.random() < density] for _ in range(n)]
    ids, order = {}, []

    def number(v):
        if v not in ids:
            ids[v] = len(order)
            order.append(v)
        return ids[v]

    initial = [number(r.randrange(n)) for _ in range(r.choice([1, 1, 1, 2, 3]))]
    rows = []
    while len(rows) < len(order):
        v = order[len(rows)]
        actions = [{"name": a, "to": number(to), "truth": labels} for a, to, labels in edges[v]]
        rows.append({"truth": truth[v], "actions": actions})
    return initial, rows


def case(r, size):
    t = Table(r.randrange(4))
    queries = [query(r, t) for _ in range(r.randint(1, 4))]
    initial, rows = graph(r, t, size)
    limits = {}
    for name, most in (("states", len(rows)), ("edges", 2 * len(rows)), ("depth", 6)):
        if r.random() < 0.08:
            limits[name] = r.randint(0, most + 2)
    if r.random() < 0.05:
        limits["product_nodes"] = 1
    request = {
        "version": "stateright/1",
        "mode": r.choice(["Terminal", "Tlc"]),
        "limits": limits,
        "initial": initial,
        "nodes": t.nodes,
        "queries": queries,
    }
    return request, rows


def spoil(r, request, rows):
    """Breaks the client or the request. Returns what it did and a function from (id, nth ask) to a row."""
    steps = [i for i, n in enumerate(request["nodes"]) if n["op"] == "step"]
    how = r.choice(["gap", "empty name", "kind", "replay", "initial", "root", "operand", "limit", "garbage"])
    bad = r.randrange(len(rows))
    row = json.loads(json.dumps(rows[bad]))
    if how == "gap":
        row["actions"].append({"name": "x", "to": len(rows) + 5, "truth": []})
    elif how == "empty name":
        row["actions"].append({"name": "", "to": 0, "truth": []})
    elif how == "kind":
        row["truth"] = row["truth"] + [steps[0] if steps else 10_000]
    elif how == "replay":
        row["actions"].append({"name": "late", "to": 0, "truth": []})
        return how, lambda i, nth: row if i == bad and nth > 0 else rows[i]
    elif how == "initial":
        request["initial"] = [0, 2]
    elif how == "root":
        request["queries"][0]["root"] = 10_000
    elif how == "operand":
        request["nodes"].append({"op": "not", "name": "", "left": len(request["nodes"]), "right": 0})
    elif how == "limit":
        request["limits"]["sates"] = 3
    elif how == "garbage":
        return how, lambda i, nth: {"truth": []} if i == bad else rows[i]
    return how, lambda i, nth: row if i == bad else rows[i]


def session(engine, request, row):
    """The report, or None if the engine failed, and the states that it asked for."""
    child = subprocess.Popen(
        [engine], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    asked, times = [], collections.Counter()
    message = request
    report = None
    try:
        while True:
            child.stdin.write(json.dumps(message) + "\n")
            child.stdin.flush()
            line = child.stdout.readline()
            if not line:
                break
            reply = json.loads(line)
            if "expand" not in reply:
                report = reply
                break
            i = reply["expand"]
            asked.append(i)
            message = row(i, times[i])
            times[i] += 1
    except BrokenPipeError:
        pass
    _, errors = child.communicate()
    if (child.returncode == 0) != (report is not None) or child.returncode not in (0, 1):
        raise AssertionError(f"{engine} ended with {child.returncode}: {errors}")
    return report, asked


def holds(nodes, root, labels, loop):
    """LTL on a lasso. `labels` has the true atoms of each position, and the last leads to `loop`."""
    n = len(labels)
    after = lambda i: i + 1 if i + 1 < n else loop
    values = []
    for k, f in enumerate(nodes[: root + 1]):
        op = f["op"]
        a = values[f["left"]] if f["left"] < k else None
        b = values[f["right"]] if f["right"] < k else None

        def fixpoint(start, step):
            v = [start] * n
            for _ in range(2 * n + 1):
                for i in reversed(range(n)):
                    v[i] = step(i, v[after(i)])
            return v

        until = lambda x, y: fixpoint(False, lambda i, then: y[i] or (x[i] and then))
        weak = lambda x, y: fixpoint(True, lambda i, then: y[i] or (x[i] and then))
        true = [True] * n
        negate = lambda x: [not v for v in x]
        eventually = lambda x: until(true, x)
        always = lambda x: negate(eventually(negate(x)))
        values.append(
            [k in s for s in labels] if op in ("state", "step")
            else negate(a) if op == "not"
            else [a[after(i)] for i in range(n)] if op == "next"
            else always(a) if op == "always"
            else eventually(a) if op == "eventually"
            else [x and y for x, y in zip(a, b)] if op == "and"
            else [x or y for x, y in zip(a, b)] if op == "or"
            else [not x or y for x, y in zip(a, b)] if op == "implies"
            else until(a, b) if op == "until"
            else weak(a, b) if op == "weak_until"
            else negate(until(negate(a), negate(b))) if op == "release"
            else always([not x or y for x, y in zip(a, eventually(b))]) if op == "leads_to"
            else [False] * n
        )
    return values[root][0]


def judge(request, rows, q, result):
    """Whether the trace is a run of the graph that proves the verdict."""
    trace = result["trace"]
    at = trace["start"]
    if at not in request["initial"]:
        return "wrong start"
    labels, visited = [], [at]
    hops = trace["prefix"] + trace["cycle"]
    for h in hops:
        actions = rows[at]["actions"]
        if h["slot"] == -1:
            if h["to"] != at or h["action"] or (actions and request["mode"] == "Terminal"):
                return "wrong stutter"
            step = []
        else:
            if not 0 <= h["slot"] < len(actions):
                return "no such slot"
            a = actions[h["slot"]]
            if (a["name"], a["to"]) != (h["action"], h["to"]):
                return "another step"
            step = a["truth"]
        labels.append(set(rows[at]["truth"]) | set(step))
        at = h["to"]
        visited.append(at)
    split = len(trace["prefix"])
    if q["kind"] != "ltl":
        if trace["cycle"]:
            return "a cycle for a finite trace"
        good = q["root"] in rows[at]["truth"]
        if q["kind"] == "recover":
            seen, todo = {at}, [at]
            while todo:
                for a in rows[todo.pop()]["actions"]:
                    if a["to"] not in seen:
                        seen.add(a["to"])
                        todo.append(a["to"])
            good = any(q["root"] in rows[s]["truth"] for s in seen)
        return None if good == (q["kind"] == "reach") else "the last state shows nothing"
    if not trace["cycle"] or visited[split] != at:
        return "no cycle"
    if holds(request["nodes"], q["root"], labels, split):
        return "satisfies the formula"
    around = visited[split:-1]
    for f in q["fair"]:
        taken = any(f["id"] in s for s in labels[split:])
        enabled = [any(f["id"] in a["truth"] for a in rows[s]["actions"]) for s in around]
        if not taken and (any(enabled) if f["strong"] else all(enabled)):
            return "unfair"
    return None


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    args.add_argument("--oracle", required=True)
    args.add_argument("--engine", default=str(ROOT / "bin/stateright-upstream"))
    args.add_argument("--cases", type=int, default=1000)
    args.add_argument("--seed", type=int, default=1)
    args.add_argument("--size", type=int, default=9, help="the most states of a graph")
    args = args.parse_args()
    counts = collections.Counter()
    failures = 0
    for n in range(args.seed, args.seed + args.cases):
        r = random.Random(n)
        request, rows = case(r, args.size)
        row = lambda i, nth: rows[i]
        broken = None
        if r.random() < 0.1:
            broken, row = spoil(r, request, rows)
            counts[f"broken: {broken}"] += 1
        problems = []
        ours, our_asks = session(args.engine, request, row)
        theirs, their_asks = session(args.oracle, request, row)
        if (ours is None) != (theirs is None):
            # A bad row for a replay is only noticed if a trace passes it, and traces may differ.
            if broken != "replay":
                problems.append("only one engine failed")
        elif ours is None:
            counts["both failed"] += 1
        else:
            # The original has no proved checker to count for.
            ours.get("complete", {}).pop("certified", None)
            for key in ("version", "backend", "complete"):
                if ours.get(key) != theirs.get(key):
                    problems.append(f"{key}: {ours.get(key)} and {theirs.get(key)}")
            if len(ours["results"]) != len(theirs["results"]):
                problems.append("another number of results")
            loaded = ours.get("complete", {"states": 0})["states"]
            if our_asks[:loaded] != their_asks[:loaded]:
                problems.append("another load order")
            for q, a, b in zip(request["queries"], ours["results"], theirs["results"]):
                counts[f"{q['kind']}: {a['verdict']}"] += 1
                counts["queries"] += 1
                if {k: v for k, v in a.items() if k != "trace"} != {k: v for k, v in b.items() if k != "trace"}:
                    problems.append(f"{a} and {b}")
                elif "trace" in a:
                    counts["traces"] += 1
                    counts["equal traces"] += a["trace"] == b["trace"]
                    for engine, result in (("ours", a), ("theirs", b)):
                        why = judge(request, rows, q, result)
                        if why:
                            problems.append(f"{engine} has an invalid trace: {why}")
        if problems:
            failures += 1
            print(f"seed {n}: {'; '.join(problems)}")
            if failures <= 3:
                print(json.dumps({"request": request, "rows": rows}))
    for name in sorted(counts):
        print(f"{counts[name]:7} {name}")
    print(f"{args.cases - failures} of {args.cases} cases agree")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
