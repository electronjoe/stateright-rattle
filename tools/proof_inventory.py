#!/usr/bin/env python3
"""Count source lines and declared Rattle contracts in a committed tree.

Run tools/proof_inventory.py [REVISION]. This is an inventory. Use tools/prove.sh
to check the claims and tests/differential.py --certification-only to measure how
often those checks apply to engine verdicts.
"""

import argparse
import collections
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode()


def inventory(rev):
    """Count physical lines, including comments and blanks, exactly once per file."""
    total = 0
    domains = collections.defaultdict(collections.Counter)
    for path in git("ls-tree", "-r", "--name-only", rev).splitlines():
        top = path.split("/")[0]
        if top in {"tests", "examples", "integration"} or not path.endswith((".rt", ".antt")):
            continue
        lines = git("show", f"{rev}:{path}").splitlines()
        if path.endswith(".rt"):
            total += len(lines)
        if top != "kernel":
            continue
        domain = path.split("/")[1]
        stats = domains["graph" if domain in {"src", "proofs", "specs", "lemmas"} else domain]
        if path.endswith(".antt"):
            stats["antt"] += len(lines)
            continue
        stats["rt"] += len(lines)
        # All current kernel functions have a top-level signature, followed by
        # zero or more indented clauses. Ignore prose mentioning 'ensures'.
        public = None
        for line in lines:
            fn = re.match(r"^(pub )?fn \w+", line)
            if fn:
                public = bool(fn[1])
                stats["functions"] += 1
                stats["public"] += public
            elif line.startswith("{"):
                public = None
            elif re.match(r"^\s+ensures\b", line):
                if public is None:
                    raise ValueError(f"unrecognized contract in {path}: {line}")
                stats["clauses"] += 1
                stats["public clauses"] += public
    return total, domains


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("revision", nargs="?", default="HEAD")
    rev = git("rev-parse", "--verify", "--end-of-options", args.parse_args().revision + "^{commit}").strip()
    total, domains = inventory(rev)
    print(f"{rev}  {total:,} production .rt lines")
    fields = ["rt", "antt", "functions", "clauses", "public", "public clauses"]
    print("kernel  ", *(f"{f:>14}" for f in fields))
    sums = sum(domains.values(), collections.Counter())
    for name, counts in [*sorted(domains.items()), ("total", sums)]:
        print(f"{name:8}", *(f"{counts[f]:14,}" for f in fields))
    print(f"{sums['rt'] / sums['clauses']:.2f} kernel lines per ensures clause")
    print(f"{total / sums['clauses']:.2f} production lines per kernel ensures clause")


if __name__ == "__main__":
    main()
