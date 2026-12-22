# Toolchain

Rattle runs on x86-64 Linux only, and Anthropic publishes it as source. Building its compiler from
source means bootstrapping it, so `tools/setup.sh` downloads a finished one instead:

| What | Pin |
|---|---|
| [Rattle](https://github.com/anthropics/rattle) sources | commit `3237c1496bb7566637d2bacf51c67d8c984d4e56` |
| Compiler | a community bootstrap of that commit from [rattle-bench](https://github.com/CS21B043/rattle-bench/releases), by SHA-256 |
| Bazel | the official 9.3.1 release, by SHA-256 |

**You trust that compiler binary.** It decides whether a proof is accepted, and the hash only shows that
you have the same file as everyone else, not that it was built from the sources. To remove that trust,
bootstrap Rattle yourself and run `RATTLE_BIN=/path/to/rattle tools/setup.sh`.

## Building

`tools/build.py [-O] [FOLDER..]` compiles programs to `bin/` without checking any proof. A crate counts only
if a program uses it. `-O` is for speed, and takes several times as long.

`tools/test.py [FOLDER..]` builds and runs the test programs.

## Checking proofs

`tools/prove.sh [TARGET..]` runs the real check. The first run on a machine also proves Rattle's core,
alloc and std libraries, which took about 10 minutes on 4 cores and up to 10 GB of memory. The result is kept in
`~/.cache/stateright-rattle`, and later runs check only what changed.

`tools/prove.sh --dev //PACKAGE:CRATE` is faster while you write a proof, and gives no verdict.
