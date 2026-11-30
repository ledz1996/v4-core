"""Compare the verifier's event-derived slot set, read at the researcher's pin through extsload on a gateway the researcher did not use,
with the researcher's trace-derived slot file."""
import json, sys
from vrpc import *
from slots import build
from r2_read import read_all
PIN = 52640000
logs = [l for l in json.load(open("out/pm_logs.json"))["logs"] if int(l["blockNumber"], 16) <= PIN]
slots, model = build(logs); slist = sorted(slots)
mine = dict(zip(slist, read_all("drpc", slist, hex(PIN))))
mine2 = dict(zip(slist, read_all("purroof", slist, hex(PIN))))
theirs = {int(k, 16): int(v, 16) for k, v in json.load(open("../hyperevm.work/raw/storage-A-52640000.json")).items()}
tn = {s for s, v in theirs.items() if v}; mn = {s for s, v in mine.items() if v}
from collections import Counter
res = {"pin": PIN, "pmLogsUpToPin": len(logs), "txsUpToPin": len({l["transactionHash"] for l in logs}), "blocksUpToPin": len({l["blockNumber"] for l in logs}),
       "mySlots": len(mine), "theirSlots": len(theirs), "myNonzero": len(mn), "theirNonzero": len(tn),
       "theirNonzeroNotInMySet": len(tn - set(mine)), "myNonzeroNotInTheirSet": len(mn - set(theirs)),
       "valueDiffOnCommon": sum(1 for s in set(mine) & set(theirs) if mine[s] != theirs[s]), "drpcVsPurroofDiff": sum(1 for s in slist if mine[s] != mine2[s]),
       "theirSlotsNotInMine": len(set(theirs) - set(mine)), "mySlotsNotInTheirs": len(set(mine) - set(theirs)),
       "mySlotsNotInTheirsByKind": dict(Counter(slots[s][0] for s in set(mine) - set(theirs))),
       "myNonzeroByKind": dict(Counter(slots[s][0] for s in mn)), "pools": len(model["pools"]), "currencies": len(model["currencies"]),
       "positionsLive": sum(1 for v in model["positions"].values() if v), "claimsLive": sum(1 for (h, c), v in model["claims"].items() if v and h)}
res["theirSlotsNotInMineSample"] = [hex(s) for s in sorted(set(theirs) - set(mine))[:10]]
json.dump(res, open("out/r2_at_their_pin.json", "w"), indent=1); print(json.dumps(res, indent=1))
