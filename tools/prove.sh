#!/usr/bin/env bash
# Checks proofs: tools/prove.sh [bazel build arguments, default //...]
#   tools/prove.sh //kernel:sr_kernel          verdict for one crate
#   tools/prove.sh --dev //kernel:sr_kernel    quick recheck after an edit, no verdict (extra words go
#                                              to the prover, such as: --only lasso)
# One run at a time, since each takes several GiB. Results are shared by all checkouts of this
# repository on the machine, so the standard library is proved once.
set -euo pipefail
cd "$(dirname "$0")/.."
bazel=.toolchain/bin/bazel
cache=${RATTLE_PROOF_CACHE:-$HOME/.cache/stateright-rattle}
mkdir -p "$cache"
exec 9> "$cache/lock"
flock 9
if [ "${1:-}" = --dev ]; then
  target=$2
  shift 2
  # `9>&-`, since Bazel's server outlives this run and would keep the lock.
  "$bazel" run --disk_cache="$cache/disk" "$target.dev" -- "$@" 9>&-
  exit
fi
# Without a target, Bazel would build nothing and call that a success.
case " $*" in *" //"*) ;; *) set -- "$@" //... ;; esac
"$bazel" build --disk_cache="$cache/disk" "$@" 9>&-
