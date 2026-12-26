#!/usr/bin/env python3
"""Check the Stateright-TL example ports after tools/build.py.

Optional --reference points to the Rust examples directory produced by
cargo build --examples --features temporal-disk. Optional --worker runs the
paired comparisons against an actual Stateright-TL Lean worker.
"""

import argparse
import collections
import itertools
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"
OPS = "F G FG GF lead nested choice response U W R action".split()


def run(binary, *args, data="", status=0, worker=None, **env):
    command = [binary, *map(str, args)]
    if worker:
        command = [ROOT / "tools/lasso.py", "--worker", worker, "--", *command]
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("COMPARE_", "LASSO_", "EMIT_WORD"))}
    proc = subprocess.run(command, input=data, text=True, capture_output=True, env={**clean, **env}, timeout=120)
    if proc.returncode != status:
        raise AssertionError((command, proc.returncode, proc.stderr[-1000:], proc.stdout[-1000:]))
    return proc.stdout


def lines(binary, *args, **options):
    return [json.loads(line) for line in run(binary, *args, **options).splitlines()]


def cases(count):
    """Labelled graphs in the style of Stateright-TL validation/compare.py."""
    rng = random.Random(237)
    for i in range(count):
        states = range(rng.randrange(1, 7))

        def subset():
            return [s for s in states if rng.getrandbits(1)]

        edges = [(s, rng.randrange(3), t) for s in states for t in states if rng.random() < 0.32]
        if edges and rng.getrandbits(1):
            s, action, t = rng.choice(edges)
            edges.append((s, (action + 1) % 3, t))
        fair = [(bool(rng.getrandbits(1)), j) for j in range(3) if rng.random() < 0.5]
        yield dict(edges=edges, p=subset(), init=subset() or [0], q=subset(), label=rng.randrange(3),
                   fair=fair, op=rng.choice(OPS), terminal=bool(i % 2))
    for impossible in (False, True):
        for op in OPS:
            yield dict(edges=[[0, 1, 1], [1, 0, 0]], init=[0], p=[1], q=[0], op=op, impossible=impossible)


def kind(value):
    return "Violated" if isinstance(value, dict) and "Violated" in value else value


def finite(args):
    inputs = list(cases(args.cases))
    data = "".join(json.dumps(item) + "\n" for item in inputs)
    verdicts = lines(BIN / "finite", data=data, COMPARE_DISK="1", COMPARE_PARALLEL="2")
    assert len(verdicts) == len(inputs)
    if args.reference:
        expected = lines(args.reference / "finite", data=data)
        assert list(map(kind, expected)) == list(map(kind, verdicts))
    if args.worker:
        subset = inputs[-42:]
        data = "".join(json.dumps(item) + "\n" for item in subset)
        words = lines(BIN / "finite", data=data, COMPARE_LASSO="1", EMIT_WORD="1", worker=args.worker)
        for v, w in zip(verdicts[-42:], words, strict=True):
            if kind(v) == "Violated":
                assert 0 <= w["entry"] < len(w["word"])
            else:
                assert v == w
    run(BIN / "finite", data='{"init":[0],"edges":[[0,1]],"p":[]}\n', status=1)
    print(len(inputs), "finite queries agreed")


def comparisons(worker):
    expected = {"heartbeat0": (20, 7), "heartbeat1": (14, 13), "leader0": (5, 34), "leader1": (9, 30)}
    paired = "both" if worker else "rattle"
    for model in ("leader", "heartbeat"):
        counts = collections.Counter()
        keys = set()
        for item in lines(BIN / model, "compare", worker=worker, LASSO_BACKEND=paired, LASSO_TRIALS="1"):
            if "report" not in item:
                continue
            key = (item["model"], item["fairness"], item["property"])
            assert key not in keys
            keys.add(key)
            report = item["report"]
            if worker:
                assert report["consensus"] == "Agree", report
            for engine in [report["rattle"], *([report["lasso"]] if worker else [])]:
                assert kind(engine["verdict"]) in ("Verified", "Violated"), engine
                assert kind(engine["verdict"]) != "Violated" or engine["replayed"]
            counts[item["model"], kind(report["verdict"])] += 1
        for mode in ("0", "1"):
            name = model + mode
            assert (counts[name, "Verified"], counts[name, "Violated"]) == expected[name]
    for backend in (["rattle", "lasso", "both"] if worker else ["rattle"]):
        for fairness, status in (("weak", 1), ("strong", 0)):
            out = run(BIN / "backends", "--backend", backend, "--fairness", fairness, "--json",
                      status=status, worker=worker)
            record = json.loads(out)
            assert kind(record["report"]["verdict"]) == ("Violated" if status else "Verified")
            assert bool(record["trace"]) == bool(status)
    print("132 comparison queries passed using", paired)


def examples(args):
    lean = run(BIN / "ctl-certificate")
    assert "theorem verified" in lean
    if args.reference:
        assert lean == run(args.reference / "ctl_certificate")
    for name, total, counts in (("mutations", 15, (3, 9, 8)), ("commit", 97, (32, 48, 48))):
        emitted = lines(BIN / name)
        assert len(emitted) == total
        assert tuple(sum(row[i]["detected"] for row in emitted) for i in range(3)) == counts
        if args.reference:
            assert emitted == lines(args.reference / name)
    for mode in ("--product", "--evidence"):
        record = json.loads(run(BIN / "commit", mode))
        assert record["schema"] in ("stateright.commit/1", "stateright.product/1")
        if args.reference:
            assert record == json.loads(run(args.reference / "commit", mode))
    run(BIN / "wireless")
    target = Path("target")
    graph = json.loads((target / "wireless-graph.json").read_text())
    for omit in (2, 4):
        trace = json.loads((target / f"wireless-{omit}.json").read_text())["trace"]
        state = trace["start"]
        assert state in graph["initial"] and trace["cycle"]
        for part in (trace["prefix"], trace["cycle"]):
            entry = state
            for source, slot in part:
                assert state == source and 0 <= slot < len(graph["edges"][source])
                state = graph["edges"][source][slot]["to"]
        assert state == entry
        for i, cls in enumerate(graph["fairness"]):
            needs = any if cls["strong"] else all
            required = needs(cls["enabled"][s] for s, _ in trace["cycle"])
            taken = any(cls["taken"][s][k] for s, k in trace["cycle"])
            assert (required and not taken) == (i == omit)
    for opts in (["dense"], ["ram", 2], ["ram", 2, 1], ["ram", 2, 2, "ltl"], ["tree.db"], ["tree.db", "ltl"]):
        answer = json.loads(run(BIN / "scale", 128, *opts))
        assert (answer["states"], answer["edges"], answer["verdict"]) == (128, 256, "Verified")
    for op, fair in itertools.product(["special", "F", "GF"], ["none", "wf"]):
        assert len(run(BIN / "matched", 200, op, fair).split()) == 3
    for op in ["safety", "dfs", "parallel", "fair", "ltl"]:
        assert len(run(BIN / "tl-bench", op, 200).split()) == (2 if op == "safety" else 3)
    print("Certificates, 112 mutation groups, wireless evidence and scale examples passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Rust target/debug/examples or target/release/examples")
    parser.add_argument("--worker", type=Path, help="compiled stateright-lasso worker")
    parser.add_argument("--cases", type=int, default=2000, help="random finite cases")
    args = parser.parse_args()
    if args.reference:
        args.reference = args.reference.resolve()
    if args.worker:
        args.worker = args.worker.resolve()
    if args.cases < 0:
        parser.error("--cases must be nonnegative")
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        examples(args)
        finite(args)
        comparisons(args.worker)


if __name__ == "__main__":
    main()
