"""Command line entry point for the Shroud wallet."""

from __future__ import annotations

import argparse
import json
import sys
import time

from shroud import daemon, proof as proof_mod, wallet
from shroud.rpc import BSC_MAINNET, BSC_TESTNET, BnbRpc, describe_route

PROVIDER_HELP = (
    "Address of the Nym network requester, identity.encryption@gateway. "
    "Any public requester that allows the RPC host works; see the README."
)


def _rpc(args, proxy) -> BnbRpc:
    host, path = BSC_MAINNET if args.mainnet else BSC_TESTNET
    if getattr(args, "rpc_host", None):
        host = args.rpc_host
    return BnbRpc(host, path, proxy=proxy, timeout=args.timeout)


def _session(args):
    """Start the mixnet client for the length of one command."""
    binary = args.nym_binary or daemon.find_binary()
    daemon.init_client(binary, args.nym_id, args.provider)
    proc = daemon.start(binary, args.nym_id)
    return proc, (daemon.DEFAULT_PROXY[0], daemon.DEFAULT_PROXY[1])


def cmd_proof(args) -> int:
    proc, proxy = _session(args)
    try:
        result = proof_mod.check(proxy, timeout=args.timeout)
    finally:
        daemon.stop(proc)
    out = proof_mod.write(result, args.out) if args.out else None
    print(json.dumps(result.as_dict(), indent=2))
    if out:
        print(f"\nevidence written to {out}", file=sys.stderr)
    if not result.routed:
        print(
            "\nThe two addresses match or the mixnet path failed, so this is not proof of routing.",
            file=sys.stderr,
        )
        return 1
    return 0


def cmd_balance(args) -> int:
    address = args.address or wallet.address_for(wallet.load_key(args.key_file))
    proc, proxy = _session(args)
    try:
        rpc = _rpc(args, proxy)
        started = time.time()
        chain = rpc.chain_id()
        wei = rpc.balance_wei(address)
    finally:
        daemon.stop(proc)
    print(json.dumps({
        "address": address,
        "chain_id": chain,
        "balance_wei": wei,
        "balance_bnb": wei / 10**18,
        "route": describe_route(proxy),
        "seconds": round(time.time() - started, 2),
    }, indent=2))
    return 0


def cmd_token(args) -> int:
    """Read an ERC-20 balance of an address, through the mixnet."""
    data = "0x70a08231" + "0" * 24 + args.address.lower().replace("0x", "")
    proc, proxy = _session(args)
    try:
        rpc = _rpc(args, proxy)
        raw = rpc.call_contract(args.token, data)
    finally:
        daemon.stop(proc)
    value = int(raw, 16) if raw and raw != "0x" else 0
    print(json.dumps({
        "token": args.token,
        "holder": args.address,
        "raw": value,
        "scaled": value / 10**args.decimals,
        "decimals": args.decimals,
        "route": describe_route(proxy),
    }, indent=2))
    return 0


def cmd_send(args) -> int:
    key = wallet.load_key(args.key_file)
    sender = wallet.address_for(key)
    proc, proxy = _session(args)
    try:
        rpc = _rpc(args, proxy)
        chain = rpc.chain_id()
        nonce = int(rpc.call("eth_getTransactionCount", [sender, "pending"]), 16)
        gas_price = int(rpc.call("eth_gasPrice"), 16)
        raw = wallet.sign_transfer(key, args.to, int(args.amount_bnb * 10**18), nonce, gas_price, chain)
        tx_hash = rpc.send_raw(raw)
    finally:
        daemon.stop(proc)
    print(json.dumps({
        "from": sender,
        "to": args.to,
        "amount_bnb": args.amount_bnb,
        "nonce": nonce,
        "chain_id": chain,
        "tx_hash": tx_hash,
        "route": describe_route(proxy),
    }, indent=2))
    return 0


def cmd_address(args) -> int:
    print(wallet.address_for(wallet.load_key(args.key_file)))
    return 0


def cmd_doctor(args) -> int:
    report = {"binary": None, "proxy_port_open": daemon.port_open(), "chain_id": None, "block_number": None}
    try:
        report["binary"] = args.nym_binary or daemon.find_binary()
    except daemon.DaemonError as exc:
        report["binary"] = str(exc)
    proc = None
    try:
        proc, proxy = _session(args)
        rpc = _rpc(args, proxy)
        report["chain_id"] = rpc.chain_id()
        report["block_number"] = rpc.block_number()
    except Exception as exc:  # noqa: BLE001 - a doctor reports, it does not raise
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        daemon.stop(proc)
    print(json.dumps(report, indent=2))
    return 0 if report.get("chain_id") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shroud", description=__doc__)
    parser.add_argument("--nym-id", default=daemon.DEFAULT_ID, help="Nym client id (default: shroud)")
    parser.add_argument("--nym-binary", default=None, help="path to nym-socks5-client")
    parser.add_argument("--provider", default=None, help=PROVIDER_HELP)
    parser.add_argument("--timeout", type=float, default=90.0, help="seconds per request through the mixnet")
    parser.add_argument("--mainnet", action="store_true", help="use BSC mainnet instead of testnet")
    parser.add_argument("--rpc-host", default=None, help="override the RPC host")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("proof", help="prove the mixnet path leaves from another address")
    p.add_argument("--out", default="runs/proof.json", help="where to write the JSON evidence")
    p.set_defaults(func=cmd_proof)

    p = sub.add_parser("balance", help="read a balance through the mixnet")
    p.add_argument("--address", default=None)
    p.add_argument("--key-file", default=None)
    p.set_defaults(func=cmd_balance)

    p = sub.add_parser("send", help="sign locally and broadcast through the mixnet")
    p.add_argument("--to", required=True)
    p.add_argument("--amount-bnb", type=float, required=True)
    p.add_argument("--key-file", default=None)
    p.set_defaults(func=cmd_send)

    p = sub.add_parser("address", help="print the wallet address")
    p.add_argument("--key-file", default=None)
    p.set_defaults(func=cmd_address)

    p = sub.add_parser("token", help="read an ERC-20 balance through the mixnet")
    p.add_argument("--token", required=True, help="ERC-20 contract address")
    p.add_argument("--address", required=True, help="holder address")
    p.add_argument("--decimals", type=int, default=18)
    p.set_defaults(func=cmd_token)

    p = sub.add_parser("doctor", help="check the client, the port and the chain")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.provider:
        parser.error("--provider is required: pass the Nym network requester address")
    try:
        return args.func(args)
    except (daemon.DaemonError, wallet.WalletError) as exc:
        print(f"shroud: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
