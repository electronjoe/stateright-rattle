#!/usr/bin/env python3
"""Builds and runs the test programs: every folder of tests/ with a BUILD.bazel, or those named.

A test is a program that exits with 0. It runs as a child of its own, so a panic fails only that one.
"""

import argparse
import concurrent.futures
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build

ROOT = build.ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2, help="concurrent test programs (default 2)")
    parser.add_argument("targets", nargs="*", type=Path)
    options = parser.parse_args()
    if options.jobs < 1:
        parser.error("--jobs must be positive")
    wanted = [t.resolve() for t in options.targets]
    all_crates = build.crates()
    names = [
        n for n, (d, prog, _) in all_crates.items()
        if prog and (d in wanted if wanted else (ROOT / "tests") in d.parents)
    ]

    def one(name):
        out = ROOT / "bin" / name.replace("_", "-")
        code, text = build.build(all_crates, name, False, out)
        if code:
            return name, "does not build", text, 0
        start = time.time()
        try:
            done = subprocess.run([out], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return name, "timed out", "", 120
        if done.returncode:
            return name, f"failed with {done.returncode}", done.stdout + done.stderr, time.time() - start

        # Rattle panics terminate the process. Run each expected panic separately
        # and require the specific diagnostic, including in a full suite run.
        cases = all_crates[name][0] / "panics.json"
        if cases.exists():
            for case, expected in json.loads(cases.read_text()).items():
                try:
                    run = subprocess.run([out, case], capture_output=True, text=True,
                                         timeout=30, stdin=subprocess.DEVNULL)
                except subprocess.TimeoutExpired:
                    return name, "timed out", case, time.time() - start
                if not run.returncode or not expected or expected not in run.stderr:
                    reason = f"{case} expected failure with {expected!r}, got {run.returncode}\n"
                    return name, "panic mismatch", reason + run.stdout + run.stderr, time.time() - start
        return name, "ok", "", time.time() - start

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.jobs) as pool:
        for name, status, text, seconds in pool.map(one, names):
            print(f"{status:16} {name} ({seconds:.1f} s)")
            if status != "ok":
                failed += 1
                print(text[-4000:])
    print(f"{len(names) - failed} passed, {failed} failed", flush=True)
    if not failed and names:
        # Also run the negative compiler tests and mock worker protocol
        # cases in a clean build. Neither requires a reference checkout.
        extras = []
        if not wanted:
            extras.append(["tests/parity.py"])
        if "test_doctests" in names:
            extras.append(["tests/doctests/compile_fail.py"])
        if not wanted:
            extras.append(["tests/lasso/run.py", "--built"])
        for args in extras:
            if subprocess.run([sys.executable, *args], cwd=ROOT).returncode:
                failed += 1
    sys.exit(1 if failed or not names else 0)


if __name__ == "__main__":
    main()
