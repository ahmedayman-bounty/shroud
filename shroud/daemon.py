"""Start and stop the Nym socks5 client, and wait until it is really listening."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

DEFAULT_BINARY = "nym-socks5-client"
DEFAULT_ID = "shroud"
DEFAULT_PROXY = ("127.0.0.1", 1080)


class DaemonError(RuntimeError):
    pass


def find_binary() -> str:
    for name in (DEFAULT_BINARY, "nym-socks5"):
        found = shutil.which(name)
        if found:
            return found
    raise DaemonError(
        "nym-socks5-client is not on PATH. Download it from the Nym releases page "
        "and put it somewhere on PATH, or pass --nym-binary."
    )


def port_open(host: str = DEFAULT_PROXY[0], port: int = DEFAULT_PROXY[1]) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) == 0


def init_client(binary: str, client_id: str, provider: str) -> None:
    config = Path(os.environ.get("HOME", "~")).expanduser() / ".nym" / "socks5-clients" / client_id
    if config.exists():
        return
    result = subprocess.run(
        [binary, "init", "--id", client_id, "--provider", provider],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise DaemonError(f"nym init failed: {result.stderr.strip() or result.stdout.strip()}")


def start(binary: str, client_id: str, timeout: float = 45.0) -> subprocess.Popen:
    if port_open():
        raise DaemonError("something is already listening on 127.0.0.1:1080")
    log = open(Path(os.environ.get("TMPDIR", "/tmp")) / "shroud-nym.log", "w", encoding="utf-8")
    proc = subprocess.Popen([binary, "run", "--id", client_id], stdout=log, stderr=log)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise DaemonError("the Nym client exited before it started listening; see /tmp/shroud-nym.log")
        if port_open():
            return proc
        time.sleep(0.5)
    proc.terminate()
    raise DaemonError("timed out waiting for the Nym SOCKS5 port to open")


def stop(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
