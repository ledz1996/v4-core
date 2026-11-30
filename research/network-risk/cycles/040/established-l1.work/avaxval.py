"""Avalanche primary network: share of stake per avalanchego version, from two sources that do not share a server:
(a) the node API of api.avax.network: info.peers (version each peer announced in its handshake) joined with
    platform.getCurrentValidators (weights from the P-Chain state);
(b) the Glacier data API validator list (avalancheGoVersion and amountStaked per validator)."""
import json, ssl, urllib.request, urllib.parse, time, hashlib
ctx = ssl.create_default_context()
def post(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"content-type": "application/json", "user-agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=90, context=ctx) as r: raw = r.read()
    return json.loads(raw)["result"], hashlib.sha256(raw).hexdigest()
out = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
peers, h1 = post("https://api.avax.network/ext/info", "info.peers", {})
vals, h2 = post("https://api.avax.network/ext/bc/P", "platform.getCurrentValidators", {})
me, _ = post("https://api.avax.network/ext/info", "info.getNodeVersion", {})
ver = {p["nodeID"]: p["version"] for p in peers["peers"]}
w = {}; tot = 0; unk = 0
for v in vals["validators"]:
    wt = int(v.get("weight") or v.get("stakeAmount")); tot += wt
    k = ver.get(v["nodeID"])
    if k is None: unk += wt; continue
    w[k] = w.get(k, 0) + wt
out["nodeApi"] = {"answeringNode": me["version"], "peers": len(peers["peers"]), "validators": len(vals["validators"]), "totalWeight": tot,
                  "shareByVersion": {k: round(v / tot, 5) for k, v in sorted(w.items(), key=lambda x: -x[1])}, "shareNotAmongPeers": round(unk / tot, 5),
                  "sha256": {"info.peers": h1, "platform.getCurrentValidators": h2}}
g = {}; gt = 0; n = 0; tok = None
while True:
    q = {"pageSize": "100", "validationStatus": "active", "subnetId": "11111111111111111111111111111111LpoYY"}
    if tok: q["pageToken"] = tok
    req = urllib.request.Request("https://glacier-api.avax.network/v1/networks/mainnet/validators?" + urllib.parse.urlencode(q), headers={"user-agent": "curl/8"})
    for a in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as r: d = json.load(r)
            break
        except Exception as e: time.sleep(2 + 2 * a)
    for v in d["validators"]:
        s = int(v["amountStaked"]) + int(v.get("amountDelegated") or 0); k = v.get("avalancheGoVersion") or "unknown"; g[k] = g.get(k, 0) + s; gt += s; n += 1
    tok = d.get("nextPageToken")
    if not tok: break
    time.sleep(0.3)
out["glacier"] = {"validators": n, "totalStake": gt, "shareByVersion": {k: round(v / gt, 5) for k, v in sorted(g.items(), key=lambda x: -x[1])}}
json.dump(out, open("out/avaxval.json", "w"), indent=1); print(json.dumps(out, indent=1))
