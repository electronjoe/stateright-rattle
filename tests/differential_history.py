#!/usr/bin/env python3
"""Compares bin/stateright-history with another build of the same program on random histories.

    tests/differential_history.py REFERENCE [--count 5000] [--seed 1] [--ours bin/stateright-history]

Both have to print the same reports, or both have to refuse the line with status 1.
"""

import argparse
import collections
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Pairs(list):
    """An object as a list of fields, so that one can be repeated."""


def dump(v):
    if isinstance(v, Pairs):
        return "{" + ",".join(json.dumps(k) + ":" + dump(x) for k, x in v) + "}"
    if isinstance(v, list):
        return "[" + ",".join(map(dump, v)) + "]"
    return v.text if isinstance(v, Raw) else json.dumps(v)


class Raw:
    def __init__(self, text):
        self.text = text


def shuffled(r, *fields):
    fields = Pairs(fields)
    if r.random() < 0.3:
        r.shuffle(fields)
    return fields


def record(r, client, start, end, op, value):
    return shuffled(
        r, ("client", client), ("start", start), ("end", end), ("op", op), ("value", value)
    )


def sequential(r, threads, count, times):
    """(client, start, end) of calls that don't overlap in a client, mostly."""
    clock = [r.randrange(3) for _ in range(threads)]
    out = []
    for _ in range(count):
        c = r.randrange(threads)
        start = clock[c] + r.randrange(times)
        end = start + r.randint(1, times)
        clock[c] = end
        out.append((c, start, end))
    return out


def register(r):
    """Often linearizable: each call takes effect at a point in its interval, with some mistakes."""
    count = r.choice([0, 1, 2, 3, 4, 5, 6, 8, 12, 20, 40, 64, 65])
    calls = sequential(r, r.choice([1, 2, 3, 5, 9]), count, r.choice([1, 2, 4, 10]))
    values = r.choice([1, 2, 3, 100])
    ops = [[c, s, e, r.choice(["read", "write"]), r.randrange(values)] for c, s, e in calls]
    value = initial = r.randrange(2)
    points = sorted(range(count), key=lambda i: r.uniform(ops[i][1], ops[i][2]))
    wrong = r.choice([0, 0, 0.05, 0.5])
    for i in points:
        if ops[i][3] == "write":
            value = ops[i][4]
        elif r.random() >= wrong:
            ops[i][4] = value
    r.shuffle(ops)
    rows = [record(r, *op) for op in ops]
    return shuffled(r, ("kind", "register"), ("initial", initial), ("operations", rows))


def search(r):
    """Overlapping calls that need a long search, up to the limit of configurations."""
    n = r.randint(12, 20)
    writes = [record(r, i, 0, 1, "write", r.randrange(r.choice([1, 2, 5]))) for i in range(n)]
    reads = [record(r, 100 + i, r.randrange(2), 2, "read", r.randrange(6)) for i in range(r.randrange(3))]
    return shuffled(r, ("kind", "register"), ("initial", 0), ("operations", writes + reads))


def session(r):
    count = r.choice([0, 1, 2, 3, 5, 8, 20, 64, 65])
    calls = sequential(r, r.choice([1, 2, 4]), count, 3)
    initial = r.choice([0, 0, 5])
    versions = r.sample(range(initial + 1, initial + 3 * count + 2), count)
    if r.random() < 0.6:
        versions.sort()
    slack = r.choice([0, 1, 5])
    rows = []
    for (c, s, e), v in zip(calls, versions):
        op = r.choice(["read", "write"])
        if op == "read":
            v = max(initial, v - r.randint(0, slack))
        rows.append(record(r, c, s, e, op, v))
    if r.random() < 0.5:
        r.shuffle(rows)
    return shuffled(r, ("kind", "session"), ("initial", initial), ("operations", rows))


def transactions(r):
    count = r.choice([1, 2, 2, 3, 3, 4, 5, 6, 10, 30, 64, 65])
    keys = [f"k{i}" for i in range(r.choice([1, 2, 3, 6, 6, 70]))]
    gap = r.choice([1, 3])
    order = {k: r.sample(range(1, gap * count + 1), count) for k in keys}
    if r.random() < 0.5:
        for versions in order.values():
            versions.sort()
    most = r.choice([1, 2, 3, len(keys)])
    writes = [
        {k: order[k][i] for k in r.sample(keys, min(len(keys), r.randint(0, most)))}
        for i in range(count)
    ]
    aborted = [r.random() < r.choice([0, 0.2]) for _ in range(count)]
    forward = r.random() < 0.6
    ops = []
    for i in range(count):
        reads = {}
        for k in r.sample(keys, min(len(keys), r.randint(0 if writes[i] else 1, most))):
            near = range(i) if forward else [j for j in range(count) if j != i]
            seen = [writes[j][k] for j in near if k in writes[j]]
            reads[k] = r.choice(seen + [0])
        fields = []
        if reads or r.random() < 0.2:
            fields.append(("reads", Pairs(reads.items())))
        if writes[i] or r.random() < 0.2:
            fields.append(("writes", Pairs(writes[i].items())))
        if aborted[i] or r.random() < 0.1:
            fields.append(("aborted", aborted[i]))
        ops.append(shuffled(r, *fields))
    if r.random() < 0.3:
        r.shuffle(ops)
    return shuffled(r, ("kind", "transactions"), ("operations", ops))


ODD = ["null", "true", "0", "-1", "-0", "1.0", "1e2", "1e999", "18446744073709551615", "18446744073709551616",
       '"read"', '"write"', '"Read"', '"x"', '""', "[]", "{}", "[0]", '{"read":null}', '{"write":{}}', '{"read":0}',
       '{"read":null,"write":null}', '"session"', '"\\u0072ead"', '"\\ud800"', "01", "nul", "[[]]"]
NAMES = ["client", "start", "end", "op", "value", "kind", "initial", "operations", "reads", "writes", "aborted", "x"]


def places(v, found):
    """Each container of a value."""
    if isinstance(v, list):
        found.append(v)
        for item in v:
            places(item[1] if isinstance(v, Pairs) else item, found)
    return found


def as_arrays(v, names):
    """A record as an array of its fields in order, which derived decoders accept."""
    d = dict(v)
    return [d[n] for n in names if n in d]


def arrays(r, v):
    d = dict(v)
    if d["kind"] == "transactions":
        fields = ["reads", "writes", "aborted"]
        names = ["kind", "operations"]
        rows = [Pairs((n, dict(o).get(n, Pairs() if n != "aborted" else False)) for n in fields) for o in d["operations"]]
    else:
        fields = ["client", "start", "end", "op", "value"]
        names = ["kind", "initial", "operations"]
        rows = d["operations"]
    rows = [as_arrays(o, fields) if r.random() < 0.6 else o for o in rows]
    v = Pairs((n, rows if n == "operations" else d[n]) for n in names)
    return as_arrays(v, names) if r.random() < 0.5 else v


def mutate(r, v):
    if r.random() < 0.3:
        v = arrays(r, v)
    for _ in range(r.choice([0, 1, 1, 1, 2])):
        box = r.choice(places(v, []))
        if not box:
            continue
        i = r.randrange(len(box))
        what = r.randrange(5)
        if what == 0:
            del box[i]
        elif what == 1:
            box.append(box[i])
        elif isinstance(box, Pairs):
            key, item = box[i]
            box[i] = (r.choice(NAMES), item) if what == 2 else (key, Raw(r.choice(ODD)))
        else:
            box[i] = Raw(r.choice(ODD))
    return v


def garble(r, text):
    data = bytearray(text.encode())
    for _ in range(r.randint(1, 2)):
        i = r.randrange(len(data))
        what = r.randrange(4)
        if what == 0:
            del data[i]
        elif what == 1:
            data[i:i] = r.choice([b" ", b"\t", b"\r", b"\x00", b"\xff", b"\\", b",", b"\"", b"0", b"-", b"\xc3\xa9", b"{}"])
        elif what == 2:
            data = data[:i] or bytearray(b" ")
        else:
            data[i] = r.choice(b'0123456789{}[]",: \\')
    return bytes(data).replace(b"\n", b"")


def cases(r, count):
    kinds = [register] * 8 + [session] * 5 + [transactions] * 9 + [search]
    for _ in range(count):
        make = r.choice(kinds)
        v = make(r)
        way = r.random()
        if way < 0.6:
            yield make.__name__, dump(v).encode()
        elif way < 0.9:
            yield "mutated", dump(mutate(r, v)).encode()
        else:
            yield "garbled", garble(r, dump(v))


def answer(program, lines):
    done = subprocess.run([program], input=b"".join(l + b"\n" for l in lines), capture_output=True)
    return done.returncode, done.stdout.splitlines(), done.stderr


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    args.add_argument("reference")
    args.add_argument("--ours", default=str(ROOT / "bin/stateright-history"))
    args.add_argument("--count", type=int, default=5000)
    args.add_argument("--seed", type=int, default=1)
    args = args.parse_args()
    todo = list(cases(random.Random(args.seed), args.count))
    seen = collections.Counter()
    wrong = 0
    # A refused line ends the stream, so a new pair of processes goes on after it.
    while todo:
        batch = todo[:200]
        lines = [l for _, l in batch]
        ours, theirs = answer(args.ours, lines), answer(args.reference, lines)
        same = 0
        while same < min(len(ours[1]), len(theirs[1])) and ours[1][same] == theirs[1][same]:
            r = json.loads(ours[1][same])
            kinds = "+".join(f["kind"] for f in r["findings"])
            seen[batch[same][0], r["verdict"], kinds] += 1
            same += 1
        if same == len(batch) and ours[0] == theirs[0] == 0:
            todo = todo[same:]
            continue
        if len(ours[1]) == len(theirs[1]) == same and ours[0] == theirs[0] == 1:
            seen[batch[same][0], "refused", ""] += 1
        else:
            wrong += 1
            print("MISMATCH", batch[same][1][:2000] if same < len(batch) else "at the end")
            for name, (code, out, err) in ("ours", ours), ("theirs", theirs):
                print(f"  {name}: status {code},", out[same:same + 1], err[-300:])
            if wrong == 20:
                break
        todo = todo[same + 1:]
    for (kind, verdict, findings), n in sorted(seen.items()):
        print(f"{n:6} {kind:13} {verdict} {findings}")
    print(f"{sum(seen.values())} equal, {wrong} different")
    sys.exit(1 if wrong or not seen else 0)


if __name__ == "__main__":
    main()
