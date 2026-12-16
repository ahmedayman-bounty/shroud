"""Prove that the mixnet path leaves from somewhere other than this machine.

The check asks a public IP echo service for the address it sees, once directly
and once through the Nym socks5 client. If the two differ, the RPC traffic in
this wallet is leaving through a network requester rather than from the host.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field

from shroud.mixnet import https_get

IP_ECHO_HOST = "api.ipify.org"


@dataclass
class RoutingProof:
    direct_ip: str | None = None
    mixnet_ip: str | None = None
    direct_ms: int | None = None
    mixnet_ms: int | None = None
    mixnet_error: str | None = None
    checked_at: str = ""
    evidence: dict = field(default_factory=dict)

    @property
    def routed(self) -> bool:
        return bool(self.mixnet_ip) and self.mixnet_ip != self.direct_ip

    def as_dict(self) -> dict:
        data = asdict(self)
        data["routed"] = self.routed
        return data


def _echo_ip(proxy: tuple[str, int] | None, timeout: float) -> tuple[str | None, int, str | None]:
    started = time.time()
    try:
        result = https_get(IP_ECHO_HOST, "/", proxy=proxy, timeout=timeout)
        elapsed = int((time.time() - started) * 1000)
        if result.status != 200:
            return None, elapsed, f"HTTP {result.status}"
        return result.body.decode("utf-8", "replace").strip(), elapsed, None
    except Exception as exc:  # noqa: BLE001 - the point is to report the failure
        return None, int((time.time() - started) * 1000), f"{type(exc).__name__}: {exc}"


def check(proxy: tuple[str, int], timeout: float = 60.0) -> RoutingProof:
    direct_ip, direct_ms, _ = _echo_ip(None, timeout=20.0)
    mixnet_ip, mixnet_ms, mixnet_error = _echo_ip(proxy, timeout=timeout)
    proof = RoutingProof(
        direct_ip=direct_ip,
        mixnet_ip=mixnet_ip,
        direct_ms=direct_ms,
        mixnet_ms=mixnet_ms,
        mixnet_error=mixnet_error,
        checked_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )
    proof.evidence = {
        "method": "HTTP GET of the IP echo service over HTTPS, once directly and once through the Nym SOCKS5 proxy",
        "service": IP_ECHO_HOST,
        "proxy": f"{proxy[0]}:{proxy[1]}",
    }
    return proof


def write(proof: RoutingProof, path: str) -> str:
    from pathlib import Path

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(proof.as_dict(), indent=2) + "\n", encoding="utf-8")
    return str(target)
