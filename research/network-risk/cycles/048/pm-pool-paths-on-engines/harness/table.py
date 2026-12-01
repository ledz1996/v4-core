"""summary table of the network answers: python3 -I table.py <raw dir>... -> json on stdout"""
import json, os, sys
rows = []
for d in sys.argv[1:]:
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json"):
            continue
        r = json.load(open(os.path.join(d, f)))
        g = lambda k: (r.get(k) or {}).get("result", (r.get(k) or {}).get("error"))
        rows.append({"file": os.path.join(d, f), "label": r.get("label"), "rpc": r.get("rpc"), "chainId": g("chainId"),
                     "block": g("blockNumber"), "client_before": g("clientVersion_before"),
                     "client_after": g("clientVersion_after"), "digest": r.get("digest_ok"),
                     "words": len(r.get("words", [])), "error": None if r.get("digest_ok") else r.get("eth_call_raw")})
print(json.dumps(rows, indent=1))
