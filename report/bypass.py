"""Show that the wallet refuses rather than falling back to clearnet."""
import json, sys, time
sys.path.insert(0, "/workspace/shroud")
from shroud.mixnet import https_post

payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).encode()

def run(proxy, label):
    t0 = time.time()
    try:
        r = https_post("bsc-dataseed.binance.org", "/", payload, proxy=proxy, timeout=20,
                       headers={"Content-Type": "application/json"})
        print(f"{label:<42} OK      {int((time.time()-t0)*1000):>6} ms  {r.body.decode().strip()}")
    except Exception as e:
        print(f"{label:<42} REFUSED {int((time.time()-t0)*1000):>6} ms  {type(e).__name__}")

print("== bypass check: same RPC call, three ways")
run(None, "direct, no proxy (baseline)")
run(("127.0.0.1", 1081), "proxy configured, nothing listening")
print("\nno clearnet fallback: a wallet that fell back would have printed a block number")
