"""A BNB Chain account: address derivation, signing, and nothing else."""

from __future__ import annotations

import os
from pathlib import Path

KEY_ENV = "SHROUD_PRIVATE_KEY"


class WalletError(RuntimeError):
    pass


def _account_module():
    try:
        from eth_account import Account  # type: ignore
    except ImportError as exc:
        raise WalletError(
            "signing needs the eth-account package: pip install 'shroud-wallet[sign]' "
            "or pip install eth-account. Read-only commands work without it."
        ) from exc
    return Account


def load_key(key_file: str | None) -> str:
    if key_file:
        raw = Path(key_file).expanduser().read_text(encoding="utf-8").strip()
    else:
        raw = os.environ.get(KEY_ENV, "").strip()
    if not raw:
        raise WalletError(f"no key: pass --key-file or set {KEY_ENV}")
    return raw


def address_for(key: str) -> str:
    Account = _account_module()
    return Account.from_key(key).address


def sign_transfer(key: str, to: str, value_wei: int, nonce: int, gas_price_wei: int, chain_id: int, gas: int = 21000) -> str:
    Account = _account_module()
    tx = {
        "to": to,
        "value": value_wei,
        "gas": gas,
        "gasPrice": gas_price_wei,
        "nonce": nonce,
        "chainId": chain_id,
    }
    signed = Account.sign_transaction(tx, key)
    raw = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
    return raw.hex() if isinstance(raw, bytes) else str(raw)
