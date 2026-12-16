"""Measure three real flows with and without the mixnet, for the Nym routing report."""
import json, socket, sys, time
sys.path.insert(0, "/workspace/shroud")
from shroud.mixnet import https_get, https_post

PROXY = ("127.0.0.1", 1080)
OUT = "/workspace/shroud/report/raw.json"

def timed(fn):
    t0 = time.time()
    try:
        body, status = fn()
        ms = int((time.time() - t0) * 1000)
        return {"ok": True, "ms": ms, "status": status, "body": body[:300]}
    except Exception as e:
        ms = int((time.time() - t0) * 1000)
        return {"ok": False, "ms": ms, "error": f"{type(e).__name__}: {e}"}

def f_ip_echo(proxy):
    def go():
        r = https_get("api.ipify.org", "/", proxy=proxy, timeout=90)
        return r.body.decode().strip(), r.status
    return go

def f_cloudflare_trace(proxy):
    def go():
        r = https_get("cloudflare.com", "/cdn-cgi/trace", proxy=proxy, timeout=90)
        txt = r.body.decode()
        keep = [l for l in txt.splitlines() if l.startswith(("ip=", "loc=", "colo="))]
        return " ".join(keep), r.status
    return go

def f_bnb_rpc(proxy):
    def go():
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}).encode()
        r = https_post("bsc-dataseed.binance.org", "/", payload, proxy=proxy, timeout=90,
                       headers={"Content-Type": "application/json"})
        return r.body.decode().strip(), r.status
    return go

FLOWS = [
    ("1 ip echo (api.ipify.org)", f_ip_echo),
    ("2 cloudflare trace (cloudflare.com/cdn-cgi/trace)", f_cloudflare_trace),
    ("3 BNB Chain RPC eth_blockNumber (bsc-dataseed.binance.org)", f_bnb_rpc),
]

results = []
for name, maker in FLOWS:
    direct = timed(maker(None))
    mix = timed(maker(PROXY))
    results.append({"flow": name, "direct": direct, "mixnet": mix})
    print(f"{name}\n  direct {direct}\n  mixnet {mix}\n", flush=True)

json.dump({"measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "proxy": PROXY, "results": results},
          open(OUT, "w"), indent=1)
print("wrote", OUT)
