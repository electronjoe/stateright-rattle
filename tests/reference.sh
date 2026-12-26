#!/usr/bin/env bash
# Fetches the originals at the pinned revisions into .reference/ and builds what the comparison tests
# need: the Rust engines, which serve as oracles, and the six clients. Needs git, cargo, Go, a JDK,
# Node.js with tsc, a C and C++ compiler, and the headers of json-c and zlib.
set -euo pipefail
cd "$(dirname "$0")/.."
tag=v0.4.0
commit=0f71a036a204efaf4f9470151e1e750e59e365b8
dir=.reference/frontends
if [ ! -d "$dir" ]; then
  mkdir -p .reference
  git clone --quiet --depth 1 --branch "$tag" https://github.com/ANRGUSC/stateright-frontends "$dir"
fi
actual=$(git -C "$dir" rev-parse HEAD)
[ "$actual" = "$commit" ] || { echo "$dir is at $actual instead of $commit" >&2; exit 1; }
# Keep the frontend clients and the separate upstream engine intact. Only the
# temporal engine's Cargo source changes. --locked rejects incompatible pins.
python3 - "$dir" <<'PYTHON'
from pathlib import Path
import re
import subprocess
import sys

engine = Path(sys.argv[1]) / "engine"
rev = Path("tests/stateright-tl.rev").read_text().strip()
if not re.fullmatch("[a-f0-9]{40}", rev):
    sys.exit("expected a Stateright-TL commit in tests/stateright-tl.rev")
original = "15a1d9b36decf867338e4113f81462b2a5670391"
for file, count in [("Cargo.toml", 1), ("Cargo.lock", 2)]:
    base = subprocess.check_output(["git", "show", f"HEAD:engine/{file}"], cwd=engine, text=True)
    if base.count(original) != count:
        sys.exit(f"unexpected Stateright-TL dependency in {file}")
    target = engine / file
    current = target.read_text()
    if not re.fullmatch(re.escape(base).replace(original, "[a-f0-9]{40}"), current):
        sys.exit(f"unexpected local edits in {target}")
    new = base.replace(original, rev)
    if current != new:
        target.write_text(new)
print(f"Comparing against ANRGUSC/stateright-tl at {rev}")
PYTHON
make -C "$dir" examples labs
