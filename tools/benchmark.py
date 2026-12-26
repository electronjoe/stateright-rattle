#!/usr/bin/env python3
"""Run isolated single-CPU benchmarks on Linux. See docs/benchmarks.md."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "two-phase-bfs": "checker-bench bfs 7 1",
    "two-phase-dfs": "two-phase check 8",
    "paxos-bfs": "paxos check-bfs 3",
    "paxos-dfs": "paxos check-dfs 3",
    "raft": "raft check 3 9",
    "ring-safety": "tl-bench safety 1600000",
    "ring-dfs": "tl-bench dfs 1600000",
    "ring-fair": "tl-bench fair 800000",
    "ring-ltl": "tl-bench ltl 800000",
    "tree-ram": "scale 1600000 ram 1",
    "tree-dense": "scale 12000000 dense",
    "tree-disk": "scale 80000 :memory:",
    "tree-fair-ltl": "temporal-bench 1600000 1",
    "ctl-recovery": "stateright-engine",
    "ctl-stability": "stateright-engine",
    "histories": "stateright-history",
}


def inputs(name, f):
    def line(data):
        f.write((json.dumps(data, separators=(",", ":")) + "\n").encode())

    if name == "histories":
        for i in range(8000):
            # A committed read, a session regression and a fork with two observers.
            if i % 3 == 0:
                line(dict(kind="transactions", operations=[
                    dict(writes={"x": i+1}), dict(writes={"y": 1}),
                    dict(reads={"x": i+1, "y": 0}), dict(reads={"x": 0, "y": 1})]))
            else:
                line(dict(kind="session" if i % 3 == 1 else "register", initial=0,
                          operations=[dict(client=j % 3, start=j, end=j+1,
                                           op="read" if j % 2 else "write",
                                           value=(j // 2 + 1) if j % 2 == 0 or i % 3 == 2 else 1)
                                      for j in range(32)]))
    if name.startswith("ctl-"):
        n = 1000
        ops = ("eventually", "exists", "always", "forall") if name == "ctl-recovery" else (
            "always", "forall", "eventually", "exists")
        nodes = [dict(op="state", name="ready", left=0, right=0)]
        for op in ops:
            nodes.append(dict(op=op, name="", left=len(nodes)-1, right=0))
        line(dict(version="stateright/1", mode="Terminal", initial=[0], limits={}, nodes=nodes,
                  queries=[dict(kind="ctlstar", root=4, fair=[])]))
        for s in range(n):
            line(dict(truth=[0] if s == n-1 else [], actions=[
                dict(name="advance", to=(s+1) % n, truth=[]), dict(name="wait", to=s, truth=[])]))
    f.seek(0)


def check(name, output):
    """Drop changing timing/progress data, retain the actual search results."""
    if name.startswith("ctl-"):
        lines = output.splitlines()
        report = json.loads(lines[-1])
        expected = "Verified" if name == "ctl-recovery" else "Violated"
        if (report["complete"]["certified"] != 1 or report["results"][0]["verdict"] != expected
                or [json.loads(l)["expand"] for l in lines[:-1]] != list(range(1000))):
            raise ValueError(report)
        return report
    if name == "histories":
        if len(output.splitlines()) != 8000 or "Inconclusive" in output:
            raise ValueError("missing or inconclusive history report")
        return hashlib.sha256(output.encode()).hexdigest()
    if name.startswith("ring-"):
        # tl-bench asserts its state count and checks the verdict internally.
        if not re.fullmatch(r"(?:[0-9]+\.[0-9]+ ){1,2}[0-9]+\n", output):
            raise ValueError(output)
        return "checked"
    if name.startswith("tree-") and name != "tree-fair-ltl":
        result = json.loads(output)
        del result["ms"]
        return result
    text = re.sub(r"^Checking\..*\n", "", output, flags=re.M)
    text = re.sub(r" (graph|sec)=[0-9.]+", "", text).strip()
    if "states=" not in text:
        raise ValueError(output)
    return text


def run(profiler, folder, name, data):
    data.seek(0)
    program, *args = CASES[name].split()
    result = subprocess.run([profiler, folder / program, *args], stdin=data, capture_output=True,
                            text=True, timeout=120)
    if result.returncode:
        raise RuntimeError(f"{name}: {result.stderr[-1000:]} {result.stdout[-500:]}")
    marker, ns, kib = result.stderr.splitlines()[-1].split()
    if marker != "measure" or int(kib) <= 0:
        raise ValueError(result.stderr)
    return int(ns), int(kib), check(name, result.stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("before", type=Path, help="baseline bin directory")
    ap.add_argument("after", nargs="?", type=Path, help="candidate bin directory")
    ap.add_argument("--rounds", default=5, type=int)
    ap.add_argument("--cpu", default=min(os.sched_getaffinity(0)), type=int)
    ap.add_argument("--only", choices=CASES, nargs="+")
    ap.add_argument("--save", type=Path, help="write samples as JSON")
    ap.add_argument("--check", action="store_true",
                    help="check total time reduction (default 30%%) and per-case peak RSS growth")
    ap.add_argument("--min-reduction", type=float, metavar="PERCENT",
                    help="set the wall time reduction required by --check")
    args = ap.parse_args()
    if args.min_reduction is not None:
        if not args.check or not 0 <= args.min_reduction < 100:
            ap.error("--min-reduction needs --check and a percentage from 0 to below 100")
    else:
        args.min_reduction = 30
    if args.check and not args.after:
        ap.error("--check needs a candidate bin directory")
    if args.rounds < 1:
        ap.error("need at least one round")
    os.sched_setaffinity(0, {args.cpu})
    folders = [args.before] + ([args.after] if args.after else [])
    samples = {}
    totals = [0] * len(folders)
    peaks = [0] * len(folders)
    ratios = []
    memory_failures = []
    with tempfile.TemporaryDirectory() as tmp:
        measure = Path(tmp) / "measure"
        subprocess.run(["cc", "-O2", ROOT / "tools/measure.c", "-o", measure], check=True)
        for name in args.only or CASES:
            rows = [[] for _ in folders]
            with tempfile.TemporaryFile() as data:
                inputs(name, data)
                for r in range(args.rounds):
                    for i in (range(len(folders)) if r % 2 == 0 else reversed(range(len(folders)))):
                        ns, kib, result = run(measure, folders[i], name, data)
                        if r == i == 0:
                            expected = result
                        if result != expected:
                            raise ValueError(f"{name} changed result: {expected} vs {result}")
                        rows[i].append([ns, kib])
            samples[name] = rows
            medians = [statistics.median(t for t, _ in row) for row in rows]
            memory = [max(m for _, m in row) for row in rows]
            for i in range(len(folders)):
                totals[i] += medians[i]
                peaks[i] = max(peaks[i], memory[i])
            ratios.append(medians[-1] / medians[0])
            # Allow for the loader, page rounding and small binary size changes.
            if memory[-1] - memory[0] > max(1024, memory[0] * 0.05):
                memory_failures.append(name)
            print(f"{name:16}", *(f"{t/1e9:7.3f}s {m:8} KiB" for t, m in zip(medians, memory)),
                  f"{ratios[-1]-1:+7.1%}", flush=True)
            if args.save:
                args.save.write_text(json.dumps(samples, indent=2) + "\n")
    print("Sum of medians (s)", *(round(x / 1e9, 3) for x in totals),
          f"{totals[-1]/totals[0]-1:+.1%}")
    print("Max peak RSS (KiB)", *peaks)
    print(f"Geometric mean wall time change {statistics.geometric_mean(ratios)-1:+.1%}")
    if args.check:
        if memory_failures:
            raise SystemExit("peak RSS exceeded tolerance: " + ", ".join(memory_failures))
        if 100 * totals[-1] > (100 - args.min_reduction) * totals[0]:
            raise SystemExit(f"wall time improvement below {args.min_reduction:g}%")


if __name__ == "__main__":
    main()
