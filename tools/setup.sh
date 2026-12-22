#!/usr/bin/env bash
# Fetches Rattle's sources and a compiler into .toolchain/, checked against pinned hashes.
# The compiler is a community bootstrap of the unchanged upstream commit (see docs/toolchain.md).
# Set RATTLE_BIN to a compiler that you bootstrapped yourself to use that instead.
set -euo pipefail
cd "$(dirname "$0")/.."
commit=3237c1496bb7566637d2bacf51c67d8c984d4e56
archive=rattle-3237c1496-x86_64-linux.tar.zst
release=https://github.com/CS21B043/rattle-bench/releases/download/rattle-3237c1496
archive_sha=05c736b843a8db2713e532f3c047bb35ba4d3f7d05e24341dc5c36dc4b74af8d
rattle_sha=f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0
bazel_version=$(cat .bazelversion)
bazel_sha=7f775b54bbec487efaf0f49ccda1d2ed02cd34f582edfdd6aeeec76e39ef585c

[ "$(uname -sm)" = "Linux x86_64" ] || { echo "Rattle supports only x86-64 Linux" >&2; exit 1; }
mkdir -p .toolchain/bin

src=.toolchain/rattle
if [ ! -e "$src/rattle/MODULE.bazel" ]; then
  git init -q "$src"
  git -C "$src" fetch -q --depth 1 https://github.com/anthropics/rattle "$commit"
  git -C "$src" checkout -q FETCH_HEAD
fi
[ "$(git -C "$src" rev-parse HEAD)" = "$commit" ] || { echo "$src is not at $commit" >&2; exit 1; }

bin=$src/rattle/build/rattle
if [ -n "${RATTLE_BIN:-}" ]; then
  install -D -m 755 "$RATTLE_BIN" "$bin"
elif [ ! -x "$bin" ]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL --retry 3 -o "$tmp/$archive" "$release/$archive"
  echo "$archive_sha  $tmp/$archive" | sha256sum -c --quiet
  tar --zstd -xf "$tmp/$archive" -C "$tmp"
  install -D -m 755 "$(find "$tmp" -type f -name rattle -perm -u+x | head -1)" "$bin"
fi
if [ -z "${RATTLE_BIN:-}" ]; then
  echo "$rattle_sha  $bin" | sha256sum -c --quiet
fi

if [ ! -x .toolchain/bin/bazel ]; then
  curl -fsSL --retry 3 -o .toolchain/bin/bazel.part \
    "https://github.com/bazelbuild/bazel/releases/download/$bazel_version/bazel-$bazel_version-linux-x86_64"
  echo "$bazel_sha  .toolchain/bin/bazel.part" | sha256sum -c --quiet
  chmod +x .toolchain/bin/bazel.part
  mv .toolchain/bin/bazel.part .toolchain/bin/bazel
fi

# Interfaces and objects of the standard library, for tools/build.py. No proofs are checked here.
(cd "$src/rattle" && "$OLDPWD/.toolchain/bin/bazel" build --output_groups=code \
  --registry=https://raw.githubusercontent.com/bazelbuild/bazel-central-registry/main \
  //library/{core,os,access,heap,global,alloc,std})
echo "Rattle is ready in .toolchain/"
