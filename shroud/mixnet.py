"""A minimal SOCKS5 client for the Nym mixnet, standard library only.

The Nym socks5 client listens on 127.0.0.1:1080 and forwards each connection
through the mixnet to a network requester, which then makes the real request.
Nothing here knows about Nym specifically: it is a SOCKS5 CONNECT followed by
TLS, which is what any browser does.
"""

from __future__ import annotations

import socket
import ssl
import struct
from dataclasses import dataclass


class MixnetError(RuntimeError):
    pass


@dataclass(frozen=True)
class HttpResult:
    status: int
    headers: dict[str, str]
    body: bytes


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    buf = b""
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise MixnetError("connection closed during the SOCKS5 handshake")
        buf += chunk
    return buf


def socks5_connect(proxy_host: str, proxy_port: int, host: str, port: int, timeout: float) -> socket.socket:
    """Open a TCP stream to host:port through a SOCKS5 proxy with no auth."""
    sock = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    sock.settimeout(timeout)
    sock.sendall(b"\x05\x01\x00")
    greeting = _recv_exact(sock, 2)
    if greeting != b"\x05\x00":
        sock.close()
        raise MixnetError(f"proxy refused the SOCKS5 greeting: {greeting!r}")

    name = host.encode("idna")
    request = b"\x05\x01\x00\x03" + bytes([len(name)]) + name + struct.pack(">H", port)
    sock.sendall(request)
    reply = _recv_exact(sock, 4)
    if reply[1] != 0:
        sock.close()
        raise MixnetError(f"proxy refused CONNECT to {host}:{port} with code {reply[1]}")
    atyp = reply[3]
    if atyp == 1:
        _recv_exact(sock, 4)
    elif atyp == 3:
        length = _recv_exact(sock, 1)[0]
        _recv_exact(sock, length)
    elif atyp == 4:
        _recv_exact(sock, 16)
    else:
        sock.close()
        raise MixnetError(f"unexpected address type in the SOCKS5 reply: {atyp}")
    _recv_exact(sock, 2)
    return sock


def https_get(host: str, path: str, *, proxy: tuple[str, int] | None, timeout: float = 90.0) -> HttpResult:
    """GET over HTTPS, either directly or through the mixnet SOCKS5 proxy."""
    return _request("GET", host, path, b"", proxy=proxy, timeout=timeout)


def https_post(
    host: str,
    path: str,
    payload: bytes,
    *,
    proxy: tuple[str, int] | None,
    timeout: float = 90.0,
    headers: dict[str, str] | None = None,
) -> HttpResult:
    """POST over HTTPS, either directly or through the mixnet SOCKS5 proxy."""
    return _request("POST", host, path, payload, proxy=proxy, timeout=timeout, headers=headers)


def _request(
    method: str,
    host: str,
    path: str,
    payload: bytes,
    *,
    proxy: tuple[str, int] | None,
    timeout: float = 90.0,
    headers: dict[str, str] | None = None,
) -> HttpResult:
    if proxy is None:
        raw = socket.create_connection((host, 443), timeout=timeout)
        route = "direct"
    else:
        raw = socks5_connect(proxy[0], proxy[1], host, 443, timeout)
        route = "mixnet"
    context = ssl.create_default_context()
    try:
        tls = context.wrap_socket(raw, server_hostname=host)
    except Exception:
        raw.close()
        raise
    try:
        head = [
            f"{method} {path} HTTP/1.1",
            f"Host: {host}",
            "Content-Type: application/json",
            f"Content-Length: {len(payload)}",
            "Connection: close",
            f"User-Agent: shroud/0.1 ({route})",
        ]
        for key, value in (headers or {}).items():
            head.append(f"{key}: {value}")
        tls.sendall(("\r\n".join(head) + "\r\n\r\n").encode() + payload)
        chunks = []
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        tls.close()
    raw_response = b"".join(chunks)
    head_bytes, _, body = raw_response.partition(b"\r\n\r\n")
    lines = head_bytes.decode("iso-8859-1").split("\r\n")
    status = int(lines[0].split()[1]) if len(lines[0].split()) > 1 else 0
    parsed = {}
    for line in lines[1:]:
        key, _, value = line.partition(":")
        if key:
            parsed[key.strip().lower()] = value.strip()
    if parsed.get("transfer-encoding", "").lower() == "chunked":
        body = _dechunk(body)
    return HttpResult(status=status, headers=parsed, body=body)


def _dechunk(body: bytes) -> bytes:
    out = b""
    while body:
        size_line, _, rest = body.partition(b"\r\n")
        try:
            size = int(size_line.split(b";")[0], 16)
        except ValueError:
            return out or body
        if size == 0:
            break
        out += rest[:size]
        body = rest[size + 2 :]
    return out
