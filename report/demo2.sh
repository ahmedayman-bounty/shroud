#!/usr/bin/env bash
# The demo take. Real commands, one session, nothing cut, nothing replayed.
set -uo pipefail
: "${PROVIDER:?set PROVIDER to a Nym network requester address}"
SHROUD=${SHROUD:-shroud}
NYM=${NYM:-nym-socks5-client}
NYM_ID=${NYM_ID:-shroudrep}
KEY=${KEY:-$HOME/.shroud-testnet-throwaway.key}
TO=${TO:-0x000000000000000000000000000000000000dEaD}
TOKEN=${TOKEN:-0x337610d27c682E347C9cD60BD4b3b107C9d34dDd}

echo "== where the tBNB came from"
echo "This key was funded from another throwaway BSC testnet key, which got its tBNB"
echo "from a testnet faucet claim. Nothing was purchased. Testnet BNB is worth nothing."

echo
echo "== every outbound flow, and why each clearnet one is clearnet"
cat report/flows.txt

echo
echo "== doctor: which chain, before any numbers"
$SHROUD --provider "$PROVIDER" doctor

echo
echo "== mixnet client up for the measurements"
$NYM run --id "$NYM_ID" > /tmp/take-nym.log 2>&1 &
NYMPID=$!
for i in $(seq 1 20); do sleep 1; (echo > /dev/tcp/127.0.0.1/1080) 2>/dev/null && break; done
echo "listening on 127.0.0.1:1080"

echo
echo "== three flows, direct then through the mixnet"
python3 report/measure.py

echo
echo "== bypass check"
python3 report/bypass.py

kill $NYMPID 2>/dev/null; wait $NYMPID 2>/dev/null
echo "mixnet client stopped"

echo
echo "== BEP-20 read through the mixnet"
$SHROUD --provider "$PROVIDER" token --token "$TOKEN" --address "$TO" --decimals 18

echo
if [ "${SKIP_SEND:-0}" = "1" ]; then
  echo "== transfer (skipped in rehearsal)"
else
  echo "== transfer, signed locally, broadcast through the mixnet"
  $SHROUD --provider "$PROVIDER" send --to "$TO" --amount-bnb 0.01 --key-file "$KEY"
fi

echo
echo "== confirm it landed: open testnet.bscscan.com/tx/<hash above>"
