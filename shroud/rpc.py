"""JSON-RPC over the mixnet, plus the direct path used as a control."""

from __future__ import annotations

import json
from typing import Any

from shroud.mixnet import MixnetError, https_post

BSC_TESTNET = ("bsc-testnet-rpc.publicnode.com", "/")
BSC_MAINNET = ("bsc-dataseed.binance.org", "/")


class RpcError(RuntimeError):
    pass


class BnbRpc:
    """A BNB Chain JSON-RPC client that can be pointed at the mixnet or the open net."""

    def __init__(self, host: str, path: str = "/", proxy: tuple[str, int] | None = None, timeout: float = 90.0) -> None:
        self.host = host
        self.path = path
        self.proxy = proxy
        self.timeout = timeout
        self._next_id = 1

    def call(self, method: str, params: list[Any] | None = None) -> Any:
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or []}
        ).encode()
        self._next_id += 1
        result = https_post(self.host, self.path, payload, proxy=self.proxy, timeout=self.timeout)
        if result.status != 200:
            raise RpcError(f"HTTP {result.status} from {self.host}: {result.body[:200]!r}")
        try:
            parsed = json.loads(result.body)
        except json.JSONDecodeError as exc:
            raise RpcError(f"the endpoint did not answer with JSON: {result.body[:200]!r}") from exc
        if "error" in parsed:
            raise RpcError(f"{method} failed: {parsed['error']}")
        return parsed.get("result")

    # Convenience wrappers -------------------------------------------------
    def chain_id(self) -> int:
        return int(self.call("eth_chainId"), 16)

    def block_number(self) -> int:
        return int(self.call("eth_blockNumber"), 16)

    def balance_wei(self, address: str) -> int:
        return int(self.call("eth_getBalance", [address, "latest"]), 16)

    def call_contract(self, to: str, data: str) -> str:
        """eth_call against a contract, still through whatever route this client uses."""
        return str(self.call("eth_call", [{"to": to, "data": data}, "latest"]))

    def send_raw(self, signed_hex: str) -> str:
        return str(self.call("eth_sendRawTransaction", [signed_hex]))


def describe_route(proxy: tuple[str, int] | None) -> str:
    return "direct" if proxy is None else f"mixnet via {proxy[0]}:{proxy[1]}"


__all__ = ["BnbRpc", "RpcError", "MixnetError", "BSC_TESTNET", "BSC_MAINNET", "describe_route"]
