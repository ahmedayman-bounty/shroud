#!/usr/bin/env bash
# One run that shows the routing proof and a live balance through the mixnet.
set -euo pipefail
: "${PROVIDER:?set PROVIDER to a Nym network requester address}"

echo "== doctor"
shroud --provider "$PROVIDER" doctor

echo
echo "== routing proof"
shroud --provider "$PROVIDER" proof --out runs/proof.json

echo
echo "== balance through the mixnet"
shroud --provider "$PROVIDER" balance --address 0x000000000000000000000000000000000000dEaD

echo
echo "== evidence"
cat runs/proof.json
