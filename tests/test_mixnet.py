"""Offline tests for the SOCKS5 client and the HTTP framing."""

from __future__ import annotations

import socket
import struct
import threading

import pytest

from shroud.mixnet import MixnetError, _dechunk, socks5_connect


def _fake_proxy(listener: socket.socket, behaviour: bytes) -> None:
    conn, _ = listener.accept()
    with conn:
        conn.recv(3)  # greeting
        conn.sendall(b"\x05\x00")
        header = conn.recv(4)
        length = header[4] if len(header) > 4 else conn.recv(1)[0]
        conn.recv(length + 2)  # host and port
        conn.sendall(behaviour)


@pytest.fixture()
def listener():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    yield sock
    sock.close()


def test_connect_succeeds_against_a_cooperative_proxy(listener):
    port = listener.getsockname()[1]
    thread = threading.Thread(
        target=_fake_proxy,
        args=(listener, b"\x05\x00\x00\x01" + b"\x7f\x00\x00\x01" + struct.pack(">H", 443)),
        daemon=True,
    )
    thread.start()
    sock = socks5_connect("127.0.0.1", port, "example.com", 443, timeout=5)
    sock.close()
    thread.join(timeout=5)


def test_connect_reports_a_refused_request(listener):
    port = listener.getsockname()[1]
    thread = threading.Thread(
        target=_fake_proxy,
        args=(listener, b"\x05\x05\x00\x01" + b"\x00\x00\x00\x00" + b"\x00\x00"),
        daemon=True,
    )
    thread.start()
    with pytest.raises(MixnetError, match="code 5"):
        socks5_connect("127.0.0.1", port, "example.com", 443, timeout=5)
    thread.join(timeout=5)


def test_dechunk_reassembles_a_chunked_body():
    assert _dechunk(b"4\r\nWiki\r\n5\r\npedia\r\n0\r\n\r\n") == b"Wikipedia"


def test_dechunk_leaves_plain_bodies_alone():
    assert _dechunk(b'{"jsonrpc":"2.0"}') == b'{"jsonrpc":"2.0"}'
