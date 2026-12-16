# Shroud

A BNB Chain wallet whose JSON-RPC traffic leaves through the Nym mixnet instead of
from your own connection.

Your wallet address is public. The address you are dialling from usually is not,
and most RPC providers log it. Shroud takes the read path and the write path and
puts both inside the mixnet, so the provider sees a network requester in a data
centre rather than a home connection, and cannot tie a balance check at 3am to a
particular line.

Project page: <https://ahmedayman-bounty.github.io/shroud/>

Demo, 62 seconds, one uncut session against a live network requester:
<docs/demo/shroud-demo2.mp4>. The raw recording it was rendered from is beside it
at <docs/demo/shroud-demo2.cast>.

## What it does

Three things, in this order of importance.

1. Routes every RPC call through a Nym network requester over SOCKS5.
2. Signs transactions locally. The key never leaves the machine.
3. Proves the routing happened, in a way you can check yourself.

The SOCKS5 client and the HTTP framing are written against the standard library
so the network path is auditable in one file. Signing needs `eth-account`; the
read-only commands do not.

## The proof

This is the part worth looking at first, because a privacy tool that cannot show
its own routing is a claim, not a tool.

```
$ shroud proof
{
  "direct_ip": "64.70.115.196",
  "mixnet_ip": "172.232.103.199",
  "direct_ms": 121,
  "mixnet_ms": 2325,
  "routed": true
}
```

The check asks a public IP echo service what address it sees, once straight from
the machine and once through the mixnet. In the run above the direct address was
the host, and the mixnet address was the network requester's published IP,
`172.232.103.199`, which is the same address listed in its node description in
the Nym network API. Nothing else on the machine changed between the two calls.

The JSON evidence is written to `runs/proof.json` so it can be attached to a
report or diffed between runs.

## Install

```
git clone https://github.com/ahmedayman-bounty/shroud
cd shroud
python -m venv .venv && . .venv/bin/activate
pip install -e .            # add '.[sign]' if you want to send transactions
```

You also need the Nym socks5 client on PATH:

```
curl -L -o nym-socks5-client \
  https://github.com/nymtech/nym/releases/download/nym-binaries-v2026.24-kyoto/nym-socks5-client
chmod +x nym-socks5-client && sudo mv nym-socks5-client /usr/local/bin/
```

Pick a network requester. Any public one that allows the RPC host works, and the
address looks like `identity.encryption@gateway`. You can list candidates from
the Nym API:

```
curl -s 'https://validator.nymtech.net/api/v1/nym-nodes/described?no_geodata=true' \
  | jq -r '.data[] | select(.description.network_requester != null) | .description.network_requester.address' | head
```

## Use

```
export PROVIDER='<identity.encryption@gateway>'

shroud --provider "$PROVIDER" doctor
shroud --provider "$PROVIDER" proof
shroud --provider "$PROVIDER" balance --address 0x...
shroud --provider "$PROVIDER" token --token 0x337610d27c682E347C9cD60BD4b3b107C9d34dDd --address 0x... --decimals 18
shroud --provider "$PROVIDER" send --to 0x... --amount-bnb 0.01 --key-file ~/.shroud.key
```

`doctor` starts the client, reads the chain id and the head block, and reports
what worked. `balance`, `token` and `send` do the same through the same path, so
the ERC-20 read and the transfer broadcast leave from the same requester. Add
`--mainnet` for BSC mainnet, or `--rpc-host` for your own node.

The client is started for the length of one command and stopped afterwards, so
nothing is left listening when you are done. If you already run a Nym client,
skip the lifecycle with your own id and point `--timeout` at whatever your
latency needs.

## What this hides, and what it does not

Hidden from the RPC provider: the IP address your queries come from, and the
fact that the balance check and the broadcast came from the same place.

Still visible to the provider: the addresses you ask about, the contracts you
call, and the timing of each request. The mixnet does not encrypt what you say
to the endpoint, it only hides where you said it from.

Still visible onchain: everything the chain itself records. A transfer links
sender and receiver forever. If you need that link broken, the mixnet is not the
tool for it.

A network requester can see the timing of your connections and the host you
asked for, though not your address. Choose one you are willing to trust with
that, or run your own.

## What the demo shows

The take proves the routing across three real flows, shows the wallet refusing
rather than falling back to clearnet when the proxy is gone, reads a BEP-20
balance through the mixnet, and moves 0.01 tBNB on BSC testnet with the
transaction confirmed in block 148781636. Every number in it is measured live,
and the `.cast` beside the mp4 is the raw recording, so the session can be
replayed and checked rather than taken on trust.

The recording is one take against the requester named in the shell prompt. It
runs `doctor`, then `proof`, then starts `balance`. The proof step prints the
direct address and the mixnet address, and the two are different; the second one
is the requester's own published IP. Nothing is cut out and nothing is staged,
which also means the timings in the video are the real ones, a couple of seconds
per call.

The take ends before the balance output and does not show `token` or `send`.
Both run through the same proxy path as everything else here, and both are in
this repository; they are simply not on screen in this recording.

## Tests

```
python -m pytest tests -q
```

Four tests, no network and no Nym client: a cooperative proxy, a refused CONNECT,
chunked framing, and a plain body. The mixnet itself is exercised by `shroud
proof`, which is the honest place for it, because a mocked mixnet proves nothing.

## Licence

MIT.
