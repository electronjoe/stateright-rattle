#!/usr/bin/env python3
"""Builds crates without checking proofs, for fast iteration. `bazel build //...` checks them.

    tools/build.py                 every program, into bin/
    tools/build.py engine          one program (by folder)
    tools/build.py -O              optimized (-O3)
    tools/build.py --run examples/two_phase -- check 3

Reads the crates from their BUILD.bazel files, so there is one list of dependencies.
"""

import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RATTLE = ROOT / ".toolchain/rattle/rattle"
LIBRARY = ["core", "os", "access", "heap", "global", "alloc", "std"]


def crates():
    """name -> (folder, is_program, [names of crates that it uses])"""
    found = {}
    for file in sorted(ROOT.rglob("BUILD.bazel")):
        folder = file.parent
        if ".toolchain" in folder.parts or any(p.startswith("bazel-") for p in folder.parts):
            continue
        text = file.read_text()
        for kind, body in re.findall(r"^rattle_(library|binary)\((.*?)^\)", text, re.M | re.S):
            name = re.search(r'name = "([^"]+)"', body).group(1)
            deps = re.search(r"\n    deps = \[(.*?)\]", body, re.S)
            deps = re.findall(r'"([^"]+)"', deps.group(1)) if deps else []
            deps = [d.split(":")[-1].split("/")[-1] for d in deps if not d.startswith("@rattle")]
            if name.endswith(".fast"):
                continue
            found[name] = (folder, kind == "binary", deps)
    return found


def below(all_crates, name, seen):
    for dep in all_crates[name][2]:
        below(all_crates, dep, seen)
    if name not in seen:
        seen.append(name)
    return seen


def root_of(folder, is_program):
    stem = "main" if is_program else "lib"
    for ext in ("rt", "rs"):
        if (folder / "src" / f"{stem}.{ext}").exists():
            return folder / "src" / f"{stem}.{ext}"
    sys.exit(f"{folder} has no src/{stem}.rt")


def build(all_crates, name, optimize, out):
    words = [str(RATTLE / "build/rattle"), "build", "--unproved", "--crate-name", name]
    words += ["--library-crates", ",".join(LIBRARY), "--output", str(out)]
    # The scale experiment runs under a 96 MiB address-space cap. Its disk
    # checker needs only a small fraction of the default runtime table.
    if name == "scale":
        words += ["--table-space", "16777216"]
    if optimize:
        words += ["-O3"]
    words += [f"{c}={RATTLE}/bazel-bin/library/{c}/{c}.rti" for c in LIBRARY]
    for crate in below(all_crates, name, []):
        folder, is_program, deps = all_crates[crate]
        words.append(",".join([f"{crate}={root_of(folder, is_program)}", "core", "std", *deps]))
    out.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(words, capture_output=True, text=True)
    noise = "note: this build checks no proof, so no theorem covers it"
    text = "\n".join(l for l in (done.stdout + done.stderr).splitlines() if l != noise)
    return done.returncode, text


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    args.add_argument("targets", nargs="*", help="folders of programs")
    args.add_argument("--jobs", type=int, default=2, help="concurrent builds (default 2)")
    args.add_argument("-O", dest="optimize", action="store_true")
    args.add_argument("--run", action="store_true", help="run the program with the words after --")
    words, rest = sys.argv[1:], []
    if "--" in words:
        at = words.index("--")
        words, rest = words[:at], words[at + 1 :]
    args = args.parse_args(words)
    if args.jobs < 1:
        sys.exit("--jobs must be positive")
    if not (RATTLE / "bazel-bin/library/std/std.rti").exists():
        sys.exit("run tools/setup.sh first")
    all_crates = crates()
    wanted = [Path(t).resolve() for t in args.targets]
    names = [n for n, (d, prog, _) in all_crates.items() if prog and (not wanted or d in wanted)]
    if wanted and len(names) != len(wanted):
        sys.exit("each target has to be the folder of a program")

    def one(name):
        return name, *build(all_crates, name, args.optimize, ROOT / "bin" / name.replace("_", "-"))

    failed = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name, code, text in pool.map(one, names):
            if text or code:
                print(f"== {name}\n{text}", file=sys.stderr)
            failed |= code != 0
    if failed:
        sys.exit(1)
    if args.run:
        os.execv(str(ROOT / "bin" / names[0].replace("_", "-")), [names[0], *rest])


if __name__ == "__main__":
    main()
