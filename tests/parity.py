#!/usr/bin/env python3
"""Check the port inventory, optionally discovering and running the reference tests.

The manifest identifies counterparts. Execution is separate, and a green
execution cannot make an incomplete adaptation into a full port.
"""
import argparse
import collections
import csv
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REV = (ROOT / "tests/stateright-tl.rev").read_text().strip()
MANIFEST = ROOT / "tests/parity.tsv"
SUITES = (("--lib", "--tests", "--examples"), ("--doc",))
FAULTS = "tests/lasso_faults.rs"
STATES = ("ported", "adapted", "partial", "missing")


def cargo_output(command, ref):
    proc = subprocess.run(command, cwd=ref, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env=dict(os.environ, CARGO_TERM_COLOR="never"))
    if proc.returncode:
        sys.exit(proc.stdout)
    return proc.stdout


def discover(ref):
    """Cargo's harness-free lasso_faults prints actual 'ok' groups even for --list."""
    base = cargo_output(["git", "rev-parse", "HEAD"], ref).strip()
    if base != REV:
        sys.exit(f"{ref} at {base}, expected {REV}")
    if cargo_output(["git", "status", "--porcelain", "--untracked-files=normal"], ref).strip():
        sys.exit(f"Expected a clean reference checkout at {ref}")
    cases = []
    for targets in SUITES:
        out = cargo_output(["cargo", "test", "--all-features", *targets, "--", "--list"], ref)
        source = "doctest" if "--doc" in targets else None
        for line in out.splitlines():
            match = re.match(r"\s*Running (?:unittests )?(\S+) \(", line)
            if match:
                source = match[1]
            elif line.endswith(": test"):
                if not source:
                    sys.exit(f"Unknown test binary for {line!r}")
                cases.append((source, line.removesuffix(": test")))
            elif source == FAULTS and line.startswith("ok "):
                cases.append((source, line[3:]))
    return collections.Counter(cases)


def inventory():
    known = {}
    sources = {}
    with MANIFEST.open() as stream:
        if stream.readline().strip() != f"# ANRGUSC/stateright-tl {REV}":
            sys.exit("Review the test inventory when updating the reference revision")
        for row in csv.DictReader(stream, delimiter="\t"):
            key = row["source"], row["test"]
            status = row["status"]
            if key in known or status not in STATES or not all(key):
                sys.exit(f"Invalid or duplicate entry {row}")
            if status != "ported" and not row["note"]:
                sys.exit(f"Explain the adaptation or gap in {key}")
            known[key] = status
            if status == "missing":
                continue
            path = (ROOT / row["path"]).resolve()
            if not path.is_relative_to(ROOT / "tests") or not path.is_file():
                sys.exit(f"Missing test source for {key}: {path}")
            if path not in sources:
                sources[path] = set(re.findall(r"\b(?:fn|def)\s+(\w+)", path.read_text()))
            if row["function"] not in sources[path]:
                sys.exit(f"Missing {row['function']} in {path} for {key}")
    if not known:
        sys.exit("Empty inventory")
    return known


def run(ref, worker):
    def check(*args, cwd=ROOT, **variables):
        print("+", *args, flush=True)
        env = dict(os.environ, STATERIGHT_LASSO=str(worker), **variables)
        subprocess.run(args, cwd=cwd, env=env, check=True)

    for targets in SUITES:
        check("cargo", "test", "--all-features", *targets, "--", "--include-ignored", cwd=ref)
    check("cargo", "build", "--all-features", "--examples", cwd=ref)
    examples = Path(os.environ.get("CARGO_TARGET_DIR", "target"))
    examples = ref / examples / "debug/examples"
    check("tools/build.py", "-O")
    check("tools/test.py")
    check("tools/lasso.py", "--worker", worker, "--", "bin/test-doctests")
    check("tests/lasso/run.py", "--built", "--reference", ref, "--worker", worker)
    check("tests/temporal_examples.py", "--reference", examples, "--worker", worker)
    check("tests/actors/udp.py", "--reference", examples)
    # Run the original subset and trace oracles on Rattle output. Keep the
    # generated evidence out of both source trees.
    with tempfile.TemporaryDirectory() as tmp:
        check(sys.executable, ref / "validation/oracle.py", cwd=tmp, FINITE=str(ROOT / "bin/finite"))
        check(ROOT / "bin/wireless", cwd=tmp)
        check(sys.executable, ref / "validation/evidence.py", cwd=tmp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="clean Stateright-TL checkout at the pinned revision")
    parser.add_argument("--strict", action="store_true", help="also fail for documented partial ports")
    parser.add_argument("--run", action="store_true", help="run both trees, including ignored and worker tests")
    parser.add_argument("--worker", type=Path, help="compiled Lean stateright-lasso executable for --run")
    args = parser.parse_args()
    if args.run and not (args.reference and args.worker and os.access(args.worker, os.X_OK)):
        parser.error("--run needs --reference and an executable --worker")
    known = inventory()
    if args.reference:
        actual = discover(args.reference.resolve())
        expected = collections.Counter(known.keys())
        if actual != expected:
            for label, delta in [("no mapping", actual - expected), ("obsolete", expected - actual)]:
                for entry in delta.elements():
                    print(label, *entry, file=sys.stderr)
            sys.exit("Reference inventory changed")
        print(f"Matched Cargo's inventory at {REV}", flush=True)
    if args.run:
        run(args.reference.resolve(), args.worker.resolve())
    counts = collections.Counter(known.values())
    print(f"{len(known)} upstream cases mapped or tracked, " + ", ".join(f"{counts[s]} {s}" for s in STATES))
    for key, status in known.items():
        if status in {"partial", "missing"}:
            print(f"  {status}  {' '.join(key)}")
    if counts["missing"] or (args.strict and counts["partial"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
