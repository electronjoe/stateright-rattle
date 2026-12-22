#!/usr/bin/env bash
# Fetches the originals at the ported release into .reference/ and builds what the comparison tests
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
make -C "$dir" examples labs
