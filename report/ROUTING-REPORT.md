# Shroud routing report

Measured 2026-12-16 at 08:48 UTC on the machine that runs the wallet, in the same
session as the demo take (report/take/shroud-demo2.cast is the raw recording of
it). Nym socks5 client build 2026-12-09, release nym-binaries-v2026.24-kyoto,
listening on 127.0.0.1:1080 and forwarding to a public Nym network requester.
Raw output: `report/raw.json`. Script: `report/measure.py`.

Three real flows, each run twice: once straight from the machine, once through the
mixnet. Nothing is mocked and no numbers are estimated.

| Flow | Path | Status | Latency | What the far end saw |
| --- | --- | --- | --- | --- |
| 1. IP echo, api.ipify.org | clearnet (baseline) | 200 | 155 ms | 35.93.106.113 |
| 1. IP echo, api.ipify.org | mixnet | 200 | 3981 ms | 172.232.103.199 |
| 2. cloudflare.com/cdn-cgi/trace | clearnet (baseline) | 200 | 76 ms | ip=35.93.106.113 colo=PDX loc=US |
| 2. cloudflare.com/cdn-cgi/trace | mixnet | 200 | 1483 ms | ip=2600:3c08::f03c:93ff:fe91:9a09 colo=MAA loc=IN |
| 3. BNB Chain RPC eth_blockNumber, bsc-dataseed.binance.org | clearnet (baseline) | 200 | 325 ms | block 0x852eb7e |
| 3. BNB Chain RPC eth_blockNumber, bsc-dataseed.binance.org | mixnet | 200 | 7267 ms | block 0x852eb86 |

Flow 3 is the one that matters for the wallet: the same JSON-RPC call, answered by a
real BNB Chain node, with the block height advancing between the two calls
(0x852eb7e then 0x852eb86), so the mixnet path carried live chain traffic rather
than a cached reply.

The demo take also moves value on BSC testnet through the same path: a transfer of
0.01 tBNB broadcast through the mixnet, transaction
0x2b71e3865620815368f50d96b58a2a9225e15cd2bf13883cb02761b7efc50aaa, confirmed in
block 148781636 with status success.

## Source IP comparison

- Direct from this machine: 35.93.106.113 (the same across both echo services).
- Through the mixnet: 172.232.103.199 on the first service, and an IPv6 address
  belonging to the same network requester on the second. Cloudflare geolocated the
  direct path to Portland and the mixnet path to Chennai, which is where the
  requester's data centre is, not where the machine is.
- The two addresses differ in every flow, which is the proof that the traffic left
  from the requester rather than from the host.

## Every outbound flow, and its label

| Outbound flow | Label | Reason |
| --- | --- | --- |
| BNB Chain JSON-RPC, read path (chain id, balance, block number) | mixnet | Sent through the socks5 client on every call. `shroud/rpc.py` takes a proxy and has no clearnet branch. |
| BNB Chain JSON-RPC, write path (signed transaction broadcast) | mixnet | Same client, same proxy. Signing happens locally first, so the key never crosses the mixnet. |
| IP echo service used by `shroud proof` | mixnet | Through the proxy. |
| The single direct call to the same echo service inside `shroud proof` | clearnet | Deliberate exception. The check exists to compare the two source addresses, so one baseline call has to leave without the mixnet. It carries no wallet data, only a request for the caller's own IP. |
| Nym client control plane: network topology from the Nym API (validator.nymtech.net) and gateway registration data from nyxd (rpc.nymtech.net) | clearnet | The mixnet cannot bootstrap itself. The client must learn the current gateways and nodes before it can build a tunnel, so this traffic is clearnet by design. It contains no wallet address, no RPC payload and no transaction. |
| DNS for hostnames used by the proxied flows | neither, handled at the requester | The socks5 client passes the hostname to the network requester (`ATYP 0x03` in the SOCKS5 CONNECT), so the requester resolves it. Only the Nym API and nyxd hostnames above are resolved locally. |

No other outbound connections exist in the code: the only hosts referenced are the
RPC endpoint, the echo service and the Nym client's own bootstrap URLs.

## The bypass check

Two parts, both run just now.

1. Prevention. There is no clearnet fallback in the RPC client. With the proxy
   configured but not listening, the call fails immediately instead of quietly
   going direct:

   - direct baseline: OK, 258 ms, block 0x852e54f
   - proxy at 127.0.0.1:1081 (nothing listening): refused in 0 ms, ConnectionRefusedError
   - proxy at 127.0.0.1:1080 with the client stopped: refused in 0 ms, ConnectionRefusedError

   A wallet that fell back to clearnet would have returned a block number here. It
   did not.

2. Detection. `shroud proof` asks the echo service both ways, compares the two
   addresses, writes `runs/proof.json`, and exits non-zero when the addresses match
   or the mixnet path fails, so a silent routing failure cannot pass as success.

## Limits of this run

- One network requester, one machine, one session. Latency through the mixnet is
  dominated by tunnel build and by the requester's location; a different requester
  will move these numbers by seconds in either direction.
- The mixnet path is slower in all three flows, 1.5 s to 7.3 s against 76 to 325 ms.
  That is the cost of the privacy property, not a defect, and it is shown rather
  than smoothed over.
- Flow 2 exited through the requester's IPv6 address while flow 1 exited through
  its IPv4 address, which is worth knowing: the requester's own egress choice is
  outside the wallet's control.
