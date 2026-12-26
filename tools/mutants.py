#!/usr/bin/env python3
"""Plant one bug at a time and check whether the proofs detect that change.

    tools/mutants.py [WORD]    only the bugs of that crate, or whose name has WORD

Each bug takes one `bazel build` of its crate. Check the clean source first and
again after restoration so a broken proof cannot count as detecting a mutation.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# crate's folder and target -> (name, text that occurs once, its replacement)
GRAPH = [
    ("evidence: report disjoint sets as overlapping", "if one[s] && has(other, s)", "if one[s] || has(other, s)"),
    ("evidence: omit a requested stutter", "if tlc || targets.len() == 0", "if targets.len() == 0"),
    ("evidence: self-loop points elsewhere", "targets.push(id);", "targets.push(0);"),
    ("evidence: flip a state column", "among(row(truth, s), atom) == value", "among(row(truth, s), atom) != value"),
    ("evidence: ignore initial labels", "    all_in(labels, roots)\n", "    true\n"),
    ("evidence: refutation outside the roots", "&& among(roots, start) && !has(labels, start)", "&& !has(labels, start)"),
    ("evidence: missing label refutes", "start < labels.len() && among", "among"),
    ("evidence: a true label refutes", "&& !has(labels, start)", "&& has(labels, start)"),
    ("evidence: skip a witness", "} else if !has(witnessed, s) {", "} else if false {"),
    ("evidence: use the wrong remaining root", " || remaining[i] != s", ""),
    ("evidence: reverse quantifier polarity", "has(labels, s) == universal", "has(labels, s) != universal"),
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

WORD = [
    ("evidence: omit all result rows", "    Some(columns)\n", "    Some(Vec::new())\n"),
    ("evidence: invert the entire word", "columns.push(column),", "columns.push(not_column(&column)),"),
    ("the answer is another position's", "Some(bit(row(&columns, root), 0))", "Some(bit(row(&columns, root), knot))"),
    ("the answer is another row's", "Some(bit(row(&columns, root), 0))", "Some(bit(row(&columns, 0), 0))"),
    ("the knot may be past the end", "if knot >= size || !all_long(atoms, size) {", "if !all_long(atoms, size) {"),
    ("a row may refer to itself", "Op::Not(f) if f < known =>", "Op::Not(f) if f <= known =>"),
    ("and is or", "Some(and_column(row(columns, f), row(columns, g)))", "Some(or_column(row(columns, f), row(columns, g)))"),
    ("until swaps its operands", "Some(until_column(row(columns, f), row(columns, g), knot))",
     "Some(until_column(row(columns, g), row(columns, f), knot))"),
    ("next stops at the last position", "{ i + 1 } else { knot }", "{ i + 1 } else { i }"),
    ("until lacks the first sweep", "    'lap: while i > knot {\n        i -= 1;\n        later = unroll(f, g, i, later);",
     "    'lap: while i > knot {\n        i -= 1;"),
    ("until starts from true", "let mut later = false;", "let mut later = true;"),
    ("until ignores its first operand", "bit(g, i) || (bit(f, i) && later)", "bit(g, i) || later"),
    ("release forgets a negation", "let g = not_column(g);", "let g = and_column(g, g);"),
    ("weak fairness needs a step", "if !enabled[i] || taken[i] {", "if taken[i] {"),
    ("weak fairness looks at the prefix", "let mut i = knot;", "let mut i = 0;"),
    ("strong fairness looks at the prefix", "let met = any_from(taken, knot);", "let met = any_from(taken, 0);"),
    ("strong fairness always needs a step", "Some(!asked || met)", "Some(met)"),
]

FAIR = [
    ("evidence: take a different slot", "Some(wanted) => k == wanted", "Some(wanted) => k != wanted"),
    ("evidence: disabled without a slot", "k == wanted, None => true", "k == wanted, None => false"),
    ("a run may start outside", "    closed(out, roots, inside) && unfair(out, inside, classes, levels)", "    unfair(out, inside, classes, levels)"),
    ("levels may leave states over", "    is_empty(&live)\n", "    true\n"),
    ("levels aren't checked", "if !peels(out, &live, classes, level) {", "if false {"),
    ("all states go on to no level", "live = rest(&live, classes, level);", "live = Vec::new();"),
    ("a weak class may be disabled", "(class.strong || has(&class.enabled, s))", "true"),
    ("weak classes pass states on", "blamed < classes.len() && classes[blamed].strong && !has(&classes[blamed].enabled, s)", "false"),
    ("a component may rise", "if its > own || its == own", "if its == own"),
    ("a component without a class may have edges", "bits(&class.taken, s), true)", "bits(&class.taken, s), true) || true"),
    ("an edge within a component may take the class", "(!may_stay || has(taken, slot))", "!may_stay"),
    ("a missing class permits every edge", "own, &[], false);", "own, &[], true);"),
    ("pending may lack a trigger", "if has(trigger, s) && !has(pending, s) {", "if false {"),
    ("a path may leave pending", "!has(pending, s) || all_in_either(goal, pending, row(out, s))", "true"),
    ("leads_to skips the certificate", "\n        && unfair(out, pending, classes, levels)", ""),
    ("leads_to skips the closed set", "    closed(out, roots, inside)\n        && awaits", "    awaits"),
]

LTL = [
    ("evidence: project the wrong slot", "column.push(letter(atoms, s, k, a));", "column.push(letter(atoms, s, 0, a));"),
    ("evidence: project the wrong state", "column.push(letter(atoms, s, k, a));", "column.push(letter(atoms, 0, k, a));"),
    ("the root may be missing", "problem.root >= problem.table.len() || !fits", "!fits"),
    ("the table isn't checked", "|| !fits(&problem.table, certificate) {", "{"),
    ("starts may lack a root", "if !has_all(&certificate.starts, &problem.roots) {", "if false {"),
    ("the live set may stay open", "if !all_edges(problem, certificate, &certificate.inside, true, &start) {", "if false {"),
    ("rounds aren't checked", "if !all_edges(problem, certificate, &live, false, round) {", "if false {"),
    ("nodes may be left over", "    is_empty(&live)\n", "    true\n"),
    ("a row may refer to itself", "Op::Not(f) => return f < r,", "Op::Not(f) => return f <= r,"),
    ("an until may take any aim", "Op::Until(f, g) => return f < r && g < r && aims_at(certificate, r, r),",
     "Op::Until(f, g) => return f < r && g < r && aims_at(certificate, r, g),"),
    ("a guess is always false", "t, &with(guess, true), left - 1)", "t, &with(guess, false), left - 1)"),
    ("a start is one where the formula holds", "bit(starts, s) && !bit(values, root)", "bit(starts, s) && bit(values, root)"),
    ("what live nodes lead to may be dead", "if in_set(live, s, from) || bit(starts, s) &&", "if bit(starts, s) &&"),
    ("a component may rise", "its < own || its == own", "its != own || its == own"),
    ("a component may have edges without a reason", "its == own && held(problem, number(&round.blames, own), values, s, k)", "its == own"),
    ("a weak class may be disabled", "(class.strong || bit(&class.enabled, s)) && !bit", "!bit"),
    ("the class may be taken", "return (class.strong || bit(&class.enabled, s)) && !bit(row_of(&class.taken, s), k);",
     "return class.strong || bit(&class.enabled, s);"),
    ("an until may be fulfilled", "bit(values, r) && !bit(values, g)", "bit(values, r)"),
    ("a true release may be blamed", "!bit(values, r) && bit(values, g)", "bit(values, g)"),
    ("until ignores its first operand", "bit(values, g) || (bit(values, f) && after)", "bit(values, g) || after"),
    ("release ends without its second operand", "bit(values, g) && (bit(values, f) || after)", "bit(values, f) || (bit(values, g) && after)"),
    ("next reads the present", "Op::Next(_) => return after,", "Op::Next(f) => return bit(values, f),"),
    ("guesses share a code", "if bit { code + code + 1 } else { code + code }", "code + code"),
    ("strong classes pass no states on", "next.push(bit(live, e) && further);", "next.push(false);"),
]

HISTORY = [
    ("evidence: count committed writes as dirty", "read.aborted && read.version > 0", "!read.aborted && read.version > 0"),
    ("evidence: accept an update equal to the observed version", "read.version < version", "read.version <= version"),
    ("evidence: a writer intervenes in its own read", "read.reader != writer", "read.reader == writer"),
    ("evidence: equal versions form a fork", "a.version > b.version", "a.version >= b.version"),
    ("evidence: a fork reader can be its writer", "&& a.writer != b.reader", ""),
    ("evidence: mix sessions", "prev.client == read.client", "prev.client != read.client"),
    ("evidence: swap anomaly kinds", "prev.write == write", "prev.write != write"),
    ("evidence: count writes as reads", "&& !read.write", "&& read.write"),
    ("evidence: miss adjacent intervals", "prev.end <= read.start", "prev.end < read.start"),
    ("evidence: reject equal versions", "prev.value > read.value", "prev.value >= read.value"),
    ("evidence: skip every read", "if !consistent_at(ops, write, j)", "if false"),
]

CRATES = {
    "kernel/history": ("//kernel/history:sr_kernel_history", HISTORY),
    "kernel": ("//kernel:sr_kernel", GRAPH),
    "kernel/word": ("//kernel/word:sr_kernel_word", WORD),
    "kernel/fair": ("//kernel/fair:sr_kernel_fair", FAIR),
    "kernel/ltl": ("//kernel/ltl:sr_kernel_ltl", LTL),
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
        selected = [bug for bug in bugs if word == folder or word in bug[0]]
        if not selected:
            continue
        file = ROOT / folder / "src/lib.rt"
        sound = file.read_text()
        if not builds(target):
            sys.exit(f"{target} fails before any mutation")
        try:
            for name, old, new in selected:
                if sound.count(old) != 1:
                    sys.exit(f"{name}: its text occurs {sound.count(old)} times in {file}")
                file.write_text(sound.replace(old, new))
                accepted = builds(target)
                count += 1
                survived += accepted
                print("ACCEPTED" if accepted else "refused ", f"{folder}: {name}", flush=True)
        finally:
            file.write_text(sound)
        if not builds(target):
            sys.exit(f"{target} fails after restoring its source")
    if not count:
        sys.exit(f"No mutants match {word!r}")
    print(f"{count - survived} of {count} bugs refused")
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
