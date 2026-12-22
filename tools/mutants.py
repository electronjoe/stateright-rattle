#!/usr/bin/env python3
"""Plants one bug at a time in the kernel and checks that its proofs then fail, so no claim is vacuous.

    tools/mutants.py [WORD]    only the bugs whose crate or name has WORD

Each bug takes one `bazel build` of its crate. The sources are restored at the end.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# crate's folder and target -> (name, text that occurs once, its replacement)
GRAPH = [
    ("invariant skips the predicate", "closed(out, roots, inside) && subset(inside, holds)", "closed(out, roots, inside)"),
    ("invariant skips the certificate", "closed(out, roots, inside) && subset(inside, holds)", "subset(inside, holds)"),
    ("closed skips the roots", "if !all_in(inside, roots) {", "if false {"),
    ("closed skips the edges", "if inside[s] && !all_in(inside, row(out, s)) {", "if false {"),
    ("reaches skips the root", "among(roots, start) && arrives(out, start, hops, end)", "arrives(out, start, hops, end)"),
    ("a trace may jump", "if s != at || s >= out.len()", "if s >= out.len()"),
    ("a trace may end elsewhere", "Some(last) => last == end,", "Some(_) => true,"),
    ("complete allows a dead end", "targets.len() > 0 && all_below(targets, out.len())", "all_below(targets, out.len())"),
    ("complete allows a missing state", "targets.len() > 0 && all_below(targets, out.len())", "targets.len() > 0"),
    ("a rank may stay the same", "if !has(goal, s) && (its == 0 || its >= bound) {", "if !has(goal, s) && (its == 0 || its > bound) {"),
    ("a path may leave the ranked states", "if !has(goal, s) && (its == 0 || its >= bound) {", "if !has(goal, s) && its >= bound {"),
    ("eventually skips the roots", "if !all_lower(goal, rank, usize::MAX, roots) {", "if false {"),
    ("a lasso needs no root", "cycle.len() > 0 && among(roots, start) && ties", "cycle.len() > 0 && ties"),
    ("a lasso may have an empty cycle", "cycle.len() > 0 && among(roots, start) && ties", "among(roots, start) && ties"),
    ("a cycle may stay open", "Some(knot) => arrives(out, knot, cycle, knot),", "Some(knot) => arrives(out, knot, cycle, start),"),
    ("escapes skips the prefix", "&& none_visits(goal, prefix) && none_visits(goal, cycle)", "&& none_visits(goal, cycle)"),
    ("escapes skips the cycle", "&& none_visits(goal, prefix) && none_visits(goal, cycle)", "&& none_visits(goal, prefix)"),
    ("recovers accepts any successor", "bound == 0 || all_ranked(rank, targets) && (has(goal, s) || any_lower(rank, bound, targets))",
     "bound == 0 || all_ranked(rank, targets) && (has(goal, s) || targets.len() > 0)"),
    ("recovers may leave the ranked states", "bound == 0 || all_ranked(rank, targets) && (has(goal, s) || any_lower(rank, bound, targets))",
     "bound == 0 || (has(goal, s) || any_lower(rank, bound, targets))"),
    ("recovers skips the roots", "if !all_ranked(rank, roots) {", "if false {"),
    ("trapped skips the goal", "closed(out, &[end], inside) && disjoint(inside, goal)", "closed(out, &[end], inside)"),
    ("trapped skips the closed set", "&& closed(out, &[end], inside) && disjoint(inside, goal)", "&& disjoint(inside, goal)"),
]

CRATES = {
    "kernel": ("//kernel:sr_kernel", GRAPH),
}


def builds(target):
    done = subprocess.run([ROOT / "tools/prove.sh", target], capture_output=True, text=True)
    text = done.stdout + done.stderr
    if done.returncode and "goals that its tactic doesn't prove" not in text and ".antt:" not in text:
        sys.exit(f"{target} failed for another reason:\n{text[-3000:]}")
    return done.returncode == 0


def main():
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    survived = 0
    count = 0
    for folder, (target, bugs) in CRATES.items():
        file = ROOT / folder / "src/lib.rt"
        sound = file.read_text()
        try:
            for name, old, new in bugs:
                if word not in folder and word not in name:
                    continue
                if sound.count(old) != 1:
                    sys.exit(f"{name}: its text occurs {sound.count(old)} times in {file}")
                file.write_text(sound.replace(old, new))
                accepted = builds(target)
                count += 1
                survived += accepted
                print("ACCEPTED" if accepted else "refused ", f"{folder}: {name}", flush=True)
        finally:
            file.write_text(sound)
    print(f"{count - survived} of {count} bugs refused")
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
