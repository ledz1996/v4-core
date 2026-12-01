"""Elysium: tie the replayed block 12725202 to the AssertionConfirmed log on HyperEVM, again in this cycle.
 - HyperEVM block 52633576 by hash (eth_getBlockByHash, so the hosts that answer past number tags from the newest state
   cannot mislead), from four hosts; header hash recomputed; receipts by block hash; receipts root recomputed; the
   AssertionConfirmed log of the rollup found inside, its data decoded to (L2 block hash, send root)
 - the Elysium header of that hash: hash recomputed, extraData equal to the send root
The assertion hash itself (AssertionCreated decoding) is inherited from cycle 40 (arbitrum-family assertion.py)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from lib import rpc, hx, keccak, header_hash, save
from mpt import receipts_root
HYPER = ["https://rpc.hyperliquid.xyz/evm", "https://hyperliquid.drpc.org", "https://rpc.hyperlend.finance", "https://rpc.hypurrscan.io"]
PB_HASH = "0x71007d154283ce78aaabdd147c590315d025a3b1cd86b1ad3bc34b518601c014"
ROLLUP = "0x508c173dfe5f737b3493195bf785d71fa76fd217"
T_CONF = "0x" + keccak(b"AssertionConfirmed(bytes32,bytes32,bytes32)").hex()
ELY = "https://rpc.elysium.kinetiq.xyz"
out = {"parentBlockHash": PB_HASH, "hosts": []}
for u in HYPER:
    row = {"rpc": u}
    try:
        row["client"] = rpc(u, "web3_clientVersion", [], tries=2)
        h = rpc(u, "eth_getBlockByHash", [PB_HASH, False], tries=2); row["number"] = int(h["number"], 16)
        row["hashRecomputed"] = header_hash(h) == PB_HASH; row["receiptsRoot"] = h["receiptsRoot"]
        if "header" not in out: out["header"] = h
    except Exception as e: row["error"] = str(e)[:200]
    out["hosts"].append(row)
h = out["header"]
for u in HYPER:
    try: rc = rpc(u, "eth_getBlockReceipts", [{"blockHash": PB_HASH}], tries=2); out["receiptsFrom"] = u; break
    except Exception as e:
        try: rc = rpc(u, "eth_getBlockReceipts", [PB_HASH], tries=2); out["receiptsFrom"] = u; break
        except Exception as e2: out.setdefault("receiptErrors", []).append(u + ": " + str(e2)[:100])
if any(r["blockHash"] != PB_HASH for r in rc): raise SystemExit("receipts of another block")
out["receiptsRootRecomputed"] = receipts_root(rc); out["receiptsRootOK"] = out["receiptsRootRecomputed"] == h["receiptsRoot"]
logs = [l for r in rc for l in r["logs"] if l["address"].lower() == ROLLUP and l["topics"][0] == T_CONF]
out["confirmLogs"] = logs
d = hx(logs[0]["data"]); out["confirmedL2BlockHash"] = "0x" + d[:32].hex(); out["confirmedSendRoot"] = "0x" + d[32:64].hex()
eh = rpc(ELY, "eth_getBlockByHash", [out["confirmedL2BlockHash"], False])
out["elysium"] = {"number": int(eh["number"], 16), "hashRecomputed": header_hash(eh) == out["confirmedL2BlockHash"], "extraDataIsSendRoot": eh["extraData"] == out["confirmedSendRoot"],
                  "stateRoot": eh["stateRoot"], "receiptsRoot": eh["receiptsRoot"], "client": rpc(ELY, "web3_clientVersion", [])}
save("tie-99901.json", out)
print(json.dumps({k: v for k, v in out.items() if k not in ("header", "confirmLogs")}, indent=1))
