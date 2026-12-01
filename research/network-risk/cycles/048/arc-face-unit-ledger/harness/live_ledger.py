#!/usr/bin/env python3
"""Model vs compiled PoolManager vs Arc's real face, inside read-only eth_calls (cycle 48).

For each sequence in <dir> (written by gen_cases.py --live, unit 1e12): eth_call LiveLauncher.go(face, fund, seq)
with the launcher runtime placed at a scratch address by state override. The driver deploys this checkout's
PoolManager inside the call, replays the ops (FEED = CREATE + SELFDESTRUCT, FACE_IN = the real face's
transfer, take(face) = the real face's transfer called by the manager) and compares the full ledger state
with the model after every op; any difference reverts with Mismatch(pos, field, got, want).

Run: python3 -I live_ledger.py <dir> [--net arc|celo]
"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcrpc
from arcrpc import rpc, word, WORK

SENDER = "0x00000000000000000000000000000000c0ffee48"
LAUNCH = "0x00000000000000000000000000000000c0de1048"
FACE = "0x3600000000000000000000000000000000000000"
FUND = 10**27
MISMATCH = subprocess.run(["cast", "sig", "Mismatch(uint256,uint256,uint256,uint256)"], capture_output=True,
                          text=True).stdout.strip()[2:]


NETS = {"arc": ("https://rpc.mainnet.arc.io", "0x3600000000000000000000000000000000000000", 5042),
        # Celo: the CELO token (GoldToken proxy), an 18-decimal face of the native asset (unit 1)
        "celo": ("https://forno.celo.org", "0x471EcE3750Da237f93B8E339c536989b8978a438", 42220)}


def main():
    global FACE
    d = sys.argv[1]
    tag = os.path.basename(os.path.normpath(d))
    net = sys.argv[sys.argv.index("--net") + 1] if "--net" in sys.argv else "arc"
    arcrpc.RPC, FACE, cid = NETS[net]
    LOG = "rpc_%d_ledger.jsonl" % cid
    assert int(rpc("eth_chainId", [], log=LOG)["result"], 16) == cid
    art = json.load(open(os.path.join(WORK, "tree", "out", "Live.sol", "LiveLauncher.json")))
    code = art["deployedBytecode"]["object"]
    sel = subprocess.run(["cast", "sig", "go(address,uint256,bytes)"], capture_output=True, text=True).stdout.strip()
    head = rpc("eth_getBlockByNumber", ["latest", False], log=LOG)["result"]
    block = head["number"]
    out = {"network": net, "chainId": cid, "face": FACE, "block": block, "blockHash": head["hash"], "launcherRuntimeBytes": (len(code) - 2) // 2, "dir": d, "runs": []}
    files = sorted((f for f in os.listdir(d) if f.endswith(".bin")), key=lambda f: int(f[4:-4]))
    for f in files:
        seq = open(os.path.join(d, f), "rb").read()
        B0 = int.from_bytes(seq[32:64], "big")
        nops = int.from_bytes(seq[64:96], "big")
        expect_full = int.from_bytes(seq[96:128], "big")
        pad = (-len(seq)) % 32
        data = sel + word(int(FACE, 16)) + word(FUND) + word(0x60) + word(len(seq)) + seq.hex() + "00" * pad
        value = B0 + 2 * FUND
        ans = rpc("eth_call", [{"from": SENDER, "to": LAUNCH, "data": data, "value": hex(value), "gas": hex(29_000_000)},
                               block, {SENDER: {"balance": hex(value + 10**24)}, LAUNCH: {"code": code}}],
                  log=LOG)
        row = {"file": f, "ops": nops, "honestDeposit": B0, "modelHonestFull": expect_full}
        if "result" not in ans:
            row["error"] = ans.get("error") or ans
        else:
            r = ans["result"][2:]
            ok = int(r[0:64], 16)
            ln = int(r[128:192], 16)
            ret = r[192:192 + 2 * ln]
            row["driverOk"] = ok
            if ok:
                names = ["checkedOps", "honestFull", "pmNativeModelLast", "pmFace", "honestClaim", "walletDelta",
                         "pmNativeEnd"]
                for i, k in enumerate(names):
                    row[k] = int(ret[64 * i:64 * i + 64], 16)
                if row["walletDelta"] >> 255:
                    row["walletDelta"] -= 1 << 256
                row["agrees"] = bool(row["honestFull"] == expect_full)
            elif ret[:8] == MISMATCH:
                row["mismatch"] = {"pos": int(ret[8:72], 16), "field": int(ret[72:136], 16),
                                   "got": int(ret[136:200], 16), "want": int(ret[200:264], 16)}
                row["agrees"] = False
            else:
                row["revert"] = ret[:400]
                row["agrees"] = False
        out["runs"].append(row)
        print(json.dumps(row), flush=True)
    json.dump(out, open(os.path.join(WORK, "results", "live_ledger_%s.json" % tag), "w"), indent=1)
    print("wrote results/live_ledger_%s.json" % tag)


if __name__ == "__main__":
    main()
