#!/usr/bin/env python3
"""Runs the test suites of Stateright Frontends 0.4.0, unmodified, on this repository's engines.

The Go, C, C++, Java, Python and JavaScript clients find the engines in bin/ through PATH, and the
Rattle client takes part as a seventh language. First run tests/reference.sh and tools/build.py -O.

    tests/clients.py [--graphs N] [--oracle N] [SUITE..]
"""

import argparse
import concurrent.futures
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / ".reference" / "frontends"
BIN = ROOT / "bin"

CONFORMANCE = f"""
import sys; sys.path.insert(0, "tests")
import conformance as c
c.bad_peer()
c.malformed_requests()
c.PROGRAMS["rattle"] = ["{BIN}/channel"]
c.matrix()
"""

LABS = f"""
import sys; sys.path.insert(0, "tests")
import runpy
source = open("tests/labs.py").read()
extra = 'PROGRAMS["rattle"] = ["{BIN}/lab"]\\n'
source = source.replace('if __name__ == "__main__":', extra + 'if __name__ == "__main__":')
sys.argv = ["labs.py", "--graphs", "%d", "--jobs", "%d"]
exec(compile(source, "tests/labs.py", "exec"), dict(__name__="__main__", __file__="tests/labs.py"))
"""


def suites(args):
    py = sys.executable
    return {
        "conformance": [py, "-c", CONFORMANCE],
        "labs": [py, "-c", LABS % (args.graphs, min(args.jobs, 2))],
        "oracle": [py, "tests/oracle.py", "--count", str(args.oracle), "--jobs", str(args.jobs)],
        "ctlstar": [py, "tests/ctlstar.py"],
        "faults": [py, "tests/faults.py"],
        "histories": [py, "tests/test_histories.py"],
        "python": [py, "-m", "unittest", "discover", "-s", "python"],
        "javascript": ["node", "--test", "javascript/test.js"],
        "java": ["java", "-cp", "bin:bin/gson.jar", "Checks"],
        "go": ["go", "-C", "go", "test", "-count=1", "."],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--graphs", type=int, default=64)
    parser.add_argument("--oracle", type=int, default=2000)
    parser.add_argument("--jobs", type=int, default=3, help="concurrent suites (default 3)")
    parser.add_argument("suite", nargs="*")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if not REFERENCE.is_dir():
        sys.exit("run tests/reference.sh first")
    env = dict(os.environ)
    env["PATH"] = f"{BIN}{os.pathsep}{env['PATH']}"
    env["GSON"] = str(REFERENCE / "bin" / "gson.jar")
    env["SR_HISTORY"] = str(BIN / "stateright-history")
    env["SR_ENGINE"] = str(BIN / "stateright-engine")
    env["SR_COMPARE"] = str(BIN / "stateright-upstream")
    every = suites(args)
    chosen = args.suite or list(every)

    def one(name):
        start = time.time()
        done = subprocess.run(every[name], cwd=REFERENCE, env=env, capture_output=True, text=True)
        return name, done, time.time() - start

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name, done, seconds in pool.map(one, chosen):
            print(f"{'ok' if done.returncode == 0 else 'FAILED':7} {name} ({seconds:.0f} s)")
            text = (done.stdout + done.stderr).strip()
            print("\n".join("    " + line for line in text.splitlines()[-(4 if done.returncode == 0 else 25):]))
            failed += done.returncode != 0
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
