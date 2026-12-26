#!/usr/bin/env python3
"""Run a Rattle application with access to the local Stateright-TL Lasso worker.

    tools/lasso.py [--worker PATH] -- bin/test-lasso --real

Rattle currently has no std::process::Command. Each authenticated loopback
connection gets a fresh worker. Its stdin is the socket and its stdout
is relayed in chunks after its PID. A final empty chunk carries its exit status
and the last 8 KiB of diagnostics. The supervisor never interprets a graph, query or reply and takes no executable
names or arguments from the socket.
"""

import argparse
import os
from pathlib import Path
import secrets
import select
import socket
import socketserver
import struct
import subprocess
import sys
import threading


DIGEST = "1241742721-43961"


def locate(worker):
    supplied = worker or os.environ.get("STATERIGHT_LASSO")
    if supplied:
        return Path(supplied).absolute()
    base = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not base.is_absolute():
        base = Path.home() / ".local" / "share"
    return base / "stateright-lasso" / DIGEST / "stateright-lasso"


class Session(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        conn.settimeout(1)
        prefix = bytearray()
        try:
            while len(prefix) < len(self.server.token):
                chunk = conn.recv(len(self.server.token) - len(prefix))
                if not chunk:
                    return
                prefix.extend(chunk)
            if not secrets.compare_digest(prefix, self.server.token):
                return
            conn.settimeout(None)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                worker = subprocess.Popen([self.server.worker], stdin=conn,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            except OSError as exc:
                print(f"Lasso startup failed: {exc}", file=sys.stderr)
                conn.sendall(struct.pack("<I", 0))
                return
            with worker:
                try:
                    # Only this thread writes to conn, even before an unsolicited first frame.
                    conn.sendall(struct.pack("<I", worker.pid))
                    self.relay(worker)
                finally:
                    if worker.poll() is None:
                        worker.kill()
        except (ConnectionError, TimeoutError):
            pass

    def relay(self, worker):
        conn = self.request
        events = select.poll()
        events.register(conn, select.POLLRDHUP | select.POLLERR | select.POLLHUP)
        out, err = worker.stdout.fileno(), worker.stderr.fileno()
        pipes = {out, err}
        for fd in pipes:
            events.register(fd, select.POLLIN)
        tail = b""
        while pipes and not self.server.done.is_set():
            for fd, _ in events.poll(20):
                if fd == conn.fileno():
                    return
                chunk = os.read(fd, 65536)
                if not chunk:
                    pipes.remove(fd)
                    events.unregister(fd)
                elif fd == err:
                    tail = (tail + chunk)[-8192:]
                else:
                    conn.sendall(struct.pack("<I", len(chunk)) + chunk)
        # The client must be able to abandon a child that closed its pipes and kept running.
        while worker.poll() is None:
            if self.server.done.is_set() or events.poll(20):
                return
        message = f"exit status {worker.returncode} ".encode() + tail
        conn.sendall(struct.pack("<II", 0, len(message)) + message)


class Launcher(socketserver.ThreadingTCPServer):
    request_queue_size = 64


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", help="explicit worker path, ahead of STATERIGHT_LASSO")
    parser.add_argument("program", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.program[:1] == ["--"]:
        args.program.pop(0)
    if not args.program:
        parser.error("expected -- PROGRAM [ARG...]")
    with Launcher(("127.0.0.1", 0), Session) as server:
        server.worker = locate(args.worker)
        server.done = threading.Event()
        server.token = secrets.token_hex(32).encode("ascii")
        env = dict(os.environ, STATERIGHT_LASSO=str(server.worker),
                   SR_LASSO_PORT=str(server.server_address[1]),
                   SR_LASSO_TOKEN=server.token.decode("ascii"))
        listener = threading.Thread(target=server.serve_forever, args=(0.05,))
        listener.start()
        try:
            return subprocess.call(args.program, env=env)
        finally:
            server.done.set()
            server.shutdown()
            listener.join()


if __name__ == "__main__":
    sys.exit(main())
