#!/usr/bin/env python3
"""Exercise the examples over loopback, optionally comparing a Stateright-TL build.

    tools/build.py examples/{single_copy_register,linearizable_register,lww_register,paxos}
    tests/actors/udp.py [--reference ../stateright-tl/target/debug/examples]

The Rust examples hardcode ports 3000 through 3002. Run without --reference to use
an ephemeral range. Each example runs in a private directory with no saved state.
"""

import argparse
import contextlib
import errno
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time


HOST = "127.0.0.1"
BIN = Path(__file__).resolve().parents[2] / "bin"


def ports(count, fixed):
    for _ in range(30):
        with contextlib.ExitStack() as stack:
            try:
                port = 3000 if fixed else 0
                for i in range(count):
                    s = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                    if port + i > 65535:
                        raise OSError(errno.EADDRINUSE, "not enough contiguous ports")
                    s.bind((HOST, port + i))
                    if i == 0:
                        port = s.getsockname()[1]
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE or fixed:
                    raise
            else:
                return port
    raise RuntimeError("could not allocate contiguous UDP ports")


def listening(port):
    # On Linux a connected loopback socket reports an unbound peer. A malformed
    # datagram elicits no reply from a running actor and cannot mutate its state.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.02)
        s.connect((HOST, port))
        s.send(b"invalid")
        try:
            s.recv(1)
        except ConnectionRefusedError:
            return False
        except TimeoutError:
            return True
        raise AssertionError("actor replied to invalid input")


def run(folder, name, reference):
    count = 1 if name == "single-copy-register" else 3
    port = ports(count, reference)
    command = [folder.resolve() / name, "spawn"]
    if not reference:
        command.append(str(port))
    with tempfile.TemporaryDirectory() as cwd, subprocess.Popen(
        command, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    ) as child, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        try:
            deadline = time.monotonic() + 5
            while not all(listening(port + i) for i in range(count)):
                if child.poll() is not None:
                    raise RuntimeError(child.stderr.read().decode())
                if time.monotonic() > deadline:
                    raise TimeoutError(f"{name} did not bind all its sockets")
                time.sleep(0.02)
            client.settimeout(2)
            client.sendto(b"invalid", (HOST, port))
            if name == "lww-register":
                # A state CRDT broadcasts local writes and never replies to a client.
                client.sendto(b'{"value":"A","timestamp":1234,"updater_id":42}', (HOST, port))
                time.sleep(0.05)
                assert child.poll() is None
                return []
            replies = []
            value = "雪"
            for i, request in enumerate([{"Put": [1, value]}, {"Get": 2}, {"Get": 3}]):
                target = (HOST, port + i % count)
                client.sendto(json.dumps(request).encode(), target)
                data, sender = client.recvfrom(65535)
                assert sender == target, (sender, target)
                replies.append(json.loads(data))
            assert replies == [{"PutOk": 1}, {"GetOk": [2, value]}, {"GetOk": [3, value]}], replies
            return replies
        finally:
            child.terminate()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--reference", type=Path)
    opts = args.parse_args()
    for name in ["single-copy-register", "linearizable-register", "paxos", "lww-register"]:
        replies = run(BIN, name, False)
        if opts.reference:
            assert run(opts.reference, name, True) == replies
        print(f"{name} ok")


if __name__ == "__main__":
    main()
