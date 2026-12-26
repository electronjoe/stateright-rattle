#!/usr/bin/env python3
"""Stateright-TL Lasso integration, lifecycle and fault tests.

    tests/lasso/run.py
    tests/lasso/run.py --worker /path/to/stateright-lasso --reference /path/to/stateright-tl
"""

import argparse
import io
import json
import os
from pathlib import Path
from struct import iter_unpack, pack, unpack, unpack_from
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
LAUNCH = ROOT / "tools/lasso.py"
TEST = ROOT / "bin/test-lasso"
REVISION = "221eed6f68db435a6336282cb78134ffa5bc0e6b"
DIGEST = "1241742721-43961"
CYCLE = [(0, 0), (1, 0)]


def read_frame(reader):
    size = reader.read(8)
    if not size:
        return None
    frame = reader.read(unpack("<Q", size)[0])
    kind, *ids = unpack_from("<B3Q", frame)
    return kind, ids, frame[25:]


def frame(ids, kind, data):
    return pack("<QB3Q", len(data) + 25, kind, *ids) + data


def string(s):
    return pack("<I", len(s)) + s.encode()


def answer(outcome, prefix=(), cycle=()):
    return (pack("<QQBQQQ", 0, 0, outcome, 7, len(prefix), len(cycle))
            + b"".join(pack("<II", *e) for e in (*prefix, *cycle)))


def put(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def hang():
    time.sleep(60)
    raise RuntimeError("worker was never reaped")


def mock(scenario):
    # Exercise a worker writing before the launcher can issue its PID.
    if scenario == "immediate":
        put(b"unsolicited worker output\n")
    with open(os.environ["WORKER_PIDS"], "a") as f:
        print(os.getpid(), file=f)
    checks = columns = dropped = index = 0
    while (request := read_frame(sys.stdin.buffer)) is not None:
        kind, ids, data = request
        if kind == 1:
            assert data == b"stateright-lasso" + pack("<I", 1)
            if scenario == "silent":
                hang()
            if scenario == "mute":
                return
            if scenario == "crash-early":
                print("error while loading shared libraries: libmock.so", file=sys.stderr)
                sys.exit(127)
            if scenario == "chatty":
                put(b"not a worker frame\n")
            protocol = 2 if scenario == "protocol" else 1
            version = "0000000" if scenario == "other-lasso" else REVISION
            digest = "1-1" if scenario == "stale" else DIGEST
            info = pack("<I", protocol) + b"".join(map(string, [version, "4.36.0", digest, "mock"]))
            if scenario == "bad-utf8":
                info = info[:-1] + b"\xff"
            put(frame(ids, 129, info))
        elif kind == 2:
            states, edges = unpack_from("<QQ", data)
            if scenario == "other-graph":
                states += 1
            if scenario == "noisy":
                sys.stderr.write("x" * (1 << 20))
                sys.stderr.flush()
            put(frame(ids, 130, pack("<QQQ", states, edges, 0)))
            if scenario == "deaf":
                hang()
        elif kind == 3:
            if scenario == "columns":
                assert unpack_from("<I", data)[0] == index < 4200
                if index >= 2:
                    assert data[4:] == bytes((0, 1 if columns % 2 == 0 else 6))
                index += 1
                columns += 1
        elif kind == 4:
            assert scenario == "columns" and unpack("<I", data)[0] == 2
            index = 2
            dropped += 1
        elif kind == 5:
            feasibility = data[0] == 1
            if not feasibility:
                checks += 1
            if scenario == "columns":
                if checks == 5000:
                    assert (dropped, columns) == (1, 5002)
                if not feasibility:
                    assert data[-9:] == pack("<BII", 2, index - 1, 0)
            if scenario == "shared":
                nodes = list(iter_unpack("<BII", data[9:]))
                assert len(nodes) == unpack_from("<I", data, 5)[0]
                atom = (2, 0, 0)
                assert nodes == [
                    [atom, (3, 0, 0), (5, 0, 1)],
                    [atom, (2, 1, 0), (4, 0, 1)],
                    [atom] + [(7, i, i) for i in range(10)],
                    [atom] + [(6, i, 0) for i in range(256)],
                ][checks - 1]
            empty = answer(0)
            yes = frame(ids, 133, empty)
            out = yes
            if scenario == "violates" or (feasibility and scenario in {
                    "feasible", "record-ok", "record-false", "record-blocked", "columns"}):
                out = frame(ids, 133, answer(1, cycle=CYCLE))
            elif scenario == "prefix":
                out = frame(ids, 133, answer(1, [(0, 0)], [(1, 0), (0, 0)]))
            elif scenario == "hang":
                hang()
            elif scenario == "exit" or (scenario == "once" and checks > 1):
                return
            elif scenario == "crash":
                print("INTERNAL PANIC: out of memory", file=sys.stderr)
                sys.exit(3)
            elif scenario == "error":
                out = frame(ids, 255, string("no thanks"))
            elif scenario in ("truncated", "truncated-header", "one-shot", "long-claim"):
                put({"truncated": yes[:-5], "truncated-header": yes[:20], "one-shot": yes,
                     "long-claim": pack("<Q", (1 << 30) - 1) + yes[8:]}[scenario])
                return
            elif scenario in ("oversized", "undersized", "short-claim"):
                size = {"oversized": (1 << 64) - 1, "undersized": 3, "short-claim": 30}[scenario]
                out = pack("<Q", size) + yes[8:]
            elif scenario.startswith("stale-"):
                ids[["stale-session", "stale-graph", "stale-query"].index(scenario)] ^= 1
                out = frame(ids, 133, empty)
            elif scenario == "twice":
                out = yes * 2
            elif scenario == "chatter":
                while True:
                    put(yes)
            elif scenario == "wrong-kind":
                out = frame(ids, 130, empty)
            elif scenario == "unfair-run" and feasibility:
                out = frame(ids, 133, answer(1, cycle=[(0, 2)]))
            else:
                bad = {
                    "trailing": empty + b"\x00",
                    "unknown-outcome": answer(7),
                    "verified-with-trace": answer(0, [(0, 0)]),
                    "huge-count": empty[:25] + pack("<QQ", (1 << 64) - 1, 2) + bytes(8),
                    "wrapped-count": empty[:25] + pack("<QQ", 1 << 61, 0),
                    "half-hop": answer(1, [(0, 0)], CYCLE)[:-4],
                    "short-answer": empty[:20],
                    "no-trace": answer(1),
                    "no-cycle": answer(1, [(0, 0)]),
                    "bad-state": answer(1, cycle=[(4_000_000_000, 0)]),
                    "bad-slot": answer(1, cycle=[(0, 9)]),
                    "bad-start": answer(1, cycle=[(1, 0), (0, 0)]),
                    "bad-link": answer(1, [(0, 0)], CYCLE),
                    "open-cycle": answer(1, cycle=[(0, 0)]),
                    "satisfying": answer(1, [(0, 1)], [(2, 0)]),
                    "record-satisfying": answer(1, [(0, 1)], [(2, 0)]),
                    "unfair": answer(1, cycle=[(0, 2)]),
                }
                if scenario in bad:
                    out = frame(ids, 133, bad[scenario])
            put(out)
        else:
            raise ValueError(kind)


def launch(worker, *args, env=None, capture=False):
    cmd = [LAUNCH]
    if worker:
        cmd.extend(["--worker", worker])
    cmd.extend(["--", TEST, *args])
    return subprocess.run(cmd, check=True, timeout=240 if "--real" in args else 30,
                          env=env, stdout=subprocess.PIPE if capture else None).stdout


def check_reaped(pids):
    end = time.monotonic() + 5
    for pid in pids.read_text().splitlines():
        status = Path("/proc") / pid / "status"
        while status.exists():
            try:
                if "State:\tZ" in status.read_text():
                    break
            except FileNotFoundError:
                break
            assert time.monotonic() < end, f"worker {pid} still running"
            time.sleep(.02)


def exercise(directory, scenario, worker=__file__, **extra):
    pids = directory / "worker-pids"
    pids.write_text("")
    env = dict(os.environ, MOCK_SCENARIO=scenario, WORKER_PIDS=str(pids),
               RECORDS=str(directory / "records"))
    env.pop("STATERIGHT_LASSO", None)
    env.update(extra)
    launch(worker, "--mock", scenario, env=env)
    check_reaped(pids)


def faults(directory):
    for scenario in """exit crash truncated truncated-header error short-claim
        stale-session stale-graph stale-query wrong-kind no-cycle bad-state bad-slot bad-start
        bad-link open-cycle satisfying unfair""".split():
        exercise(directory, scenario)


def answers_are_checked(directory):
    for scenario in """prefix violates verifies trailing unknown-outcome verified-with-trace
        huge-count wrapped-count half-hop short-answer no-trace""".split():
        exercise(directory, scenario)


def a_false_length_allocates_nothing(directory):
    for scenario in ("oversized", "undersized", "long-claim"):
        exercise(directory, scenario)


def discovery(directory):
    missing = str(directory / "does not exist")
    plain = directory / "not a program"
    plain.write_text("hello")
    exercise(directory, "not-a-program", worker=plain)
    exercise(directory, "missing", worker=missing, EXPECTED_PATH=missing)
    data = directory / "data dir"
    exercise(directory, "missing", worker=None, XDG_DATA_HOME=str(data), EXPECTED_PATH=DIGEST)
    exercise(directory, "missing", worker=None, HOME=str(directory), XDG_DATA_HOME="relative",
             EXPECTED_PATH=".local/share")
    install = data / "stateright-lasso"
    (install / "1-1").mkdir(parents=True)
    exercise(directory, "missing", worker=None, XDG_DATA_HOME=str(data), EXPECTED_PATH=DIGEST)
    (install / DIGEST).mkdir()
    (install / DIGEST / "stateright-lasso").symlink_to(Path(__file__).resolve())
    exercise(directory, "honest", worker=None, XDG_DATA_HOME=str(data))
    exercise(directory, "missing", worker=None, STATERIGHT_LASSO=missing, XDG_DATA_HOME=str(data),
             EXPECTED_PATH=missing)
    exercise(directory, "honest", worker=None, STATERIGHT_LASSO=__file__)
    exercise(directory, "honest", STATERIGHT_LASSO=missing)


def records(directory):
    saved = directory / "records"
    exercise(directory, "record-ok")
    assert not saved.exists()
    for scenario in ("record-false", "record-satisfying"):
        before = set(saved.glob("*"))
        exercise(directory, scenario)
        record, = set(saved.glob("*")) - before
        data = json.loads((record / "bundle.json").read_text())
        assert data["schema"] == "stateright.lasso-bundle/1"
        assert data["stateright"] == "0.31.0" and data["native"] == "rattle"
        if scenario == "record-satisfying":
            assert "InvalidTrace" in data["report"]["lasso"]["failure"]
        else:
            assert data["report"]["consensus"] == "Disagree"
        assert data["query"]["atoms"][0]["name"] == "goal"
        assert data["graph"]["rows"][0][0] == [1, True]
        assert (record / "request.bin").stat().st_size > 100
    blocked = directory / "blocked"
    blocked.touch()
    exercise(directory, "record-blocked", RECORDS=str(blocked))
    return record / "request.bin"


def a_record_reproduces_its_query(worker, request):
    report = json.loads(launch(worker, "--record", capture=True))
    data = subprocess.run([worker], input=request.read_bytes(), capture_output=True,
                          check=True, timeout=15)
    assert not data.stderr
    response = io.BytesIO(data.stdout)
    frames = list(iter(lambda: read_frame(response), None))
    assert [f[0] for f in frames] == [129, 130, 133, 133]
    for _, ids, payload in frames[2:]:
        assert ids == [1, 1, 1] and payload[16] == 1
    payload = frames[2][2]
    prefix, cycle = unpack_from("<QQ", payload, 25)
    steps = [list(e) for e in iter_unpack("<II", payload[41:])]
    assert len(steps) == prefix + cycle
    assert report["lasso"]["verdict"]["Violated"] == {
        "start": steps[0][0], "prefix": steps[:prefix], "cycle": steps[prefix:],
    }


def an_abandoned_worker_stops(directory, worker):
    wrapper = directory / "wrapper"
    pids = directory / "worker-pids"
    pids.write_text("")
    wrapper.write_text("""#!/usr/bin/env python3
import os
import subprocess
from pathlib import Path

child = subprocess.Popen([os.environ["REAL"]])
Path(os.environ["WORKER_PIDS"]).write_text(str(child.pid))
child.wait()
""")
    wrapper.chmod(0o700)
    launch(wrapper, "--abandon", env=dict(os.environ, REAL=str(worker), WORKER_PIDS=str(pids)))
    assert pids.read_text().strip().isdigit()
    check_reaped(pids)


def the_digest_is_that_of_the_setup_script(reference):
    folder = reference / "integration/lasso-worker"
    sources = ("lean-toolchain", "lakefile.toml", "lake-manifest.json", "Bridge.lean", "Main.lean")
    setup = (folder / "setup.sh").read_text()
    assert f"lasso={REVISION}" in setup
    assert "digest=$(cat " + " ".join(sources) + " | cksum" in setup
    data = b"".join((folder / f).read_bytes() for f in sources)
    digest = subprocess.check_output(["cksum"], input=data).decode().split()
    assert "-".join(digest) == DIGEST
    for file in ["tools/lasso.py", "stateright/src/temporal/lasso/worker.rt"]:
        assert f'"{DIGEST}"' in (ROOT / file).read_text()
    assert f'"{REVISION}"' in (ROOT / "stateright/src/temporal/lasso.rt").read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, help="also exercise the real, pinned Lean worker")
    parser.add_argument("--reference", type=Path, help="also verify the pinned source digest")
    parser.add_argument("--built", action="store_true", help="use an already tested binary")
    args = parser.parse_args()
    if not args.built:
        subprocess.run([ROOT / "tools/test.py", ROOT / "tests/lasso"], check=True)
    if args.reference:
        the_digest_is_that_of_the_setup_script(args.reference)
        print("ok worker sources", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        faults(directory)
        answers_are_checked(directory)
        a_false_length_allocates_nothing(directory)
        print("ok faults and answer validation", flush=True)
        discovery(directory)
        print("ok discovery", flush=True)
        for group, scenarios in [
                ("handshake", "protocol stale other-lasso mute crash-early chatty immediate other-graph noisy bad-utf8"),
                ("verdict table", "verifies violates"),
                ("feasibility", "feasible infeasible unfair-run"),
                ("interruption", "silent hang deaf"),
                ("recovery", "twice chatter once one-shot"),
                ("subformulas and columns", "shared columns")]:
            for scenario in scenarios.split():
                exercise(directory, scenario)
            print(f"ok {group}", flush=True)
        request = records(directory)
        print("ok records", flush=True)
        if args.worker:
            worker = args.worker.absolute()
            a_record_reproduces_its_query(worker, request)
            print("ok request replay", flush=True)
            an_abandoned_worker_stops(directory, worker)
            print("ok abandoned worker", flush=True)
            launch(worker, "--real")
            print("ok real worker", flush=True)


if __name__ == "__main__":
    if "MOCK_SCENARIO" in os.environ:
        try:
            mock(os.environ["MOCK_SCENARIO"])
        except (BrokenPipeError, ConnectionResetError):
            os._exit(0)
    else:
        main()
