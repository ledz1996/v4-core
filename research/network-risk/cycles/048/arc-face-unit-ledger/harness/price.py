#!/usr/bin/env python3
"""Price of the Arc unit-mismatch round (cycle 48). Exact integer arithmetic from results/live_lean.json,
raw/feehist_scan.jsonl and the fee parameters read in this cycle. Run: python3 -I price.py"""
import json, os
from fractions import Fraction as F

WORK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U = 10**12
GAIN = U - 1  # proven bound per settle / per sub-unit push (z3 lemmas phi, psi; Q)


def main():
    lean = json.load(open(os.path.join(WORK, "results", "live_lean.json")))
    rows = [json.loads(l) for l in open(os.path.join(WORK, "raw", "feehist_scan.jsonl"))]
    ok = [r for r in rows if "min" in r]
    blocks = sum(r["entries"] - 1 for r in ok)
    fp = sorted(set(tuple(r["feeParams"]) for r in rows if "feeParams" in r))
    lows = sorted(ok, key=lambda r: r["min"])[:3]
    scan = {"windows": len(rows), "windows_ok": len(ok), "errors": len(rows) - len(ok), "blocks_covered": blocks,
            "oldest_block_covered": min(r["oldest"] for r in ok), "newest_block_covered": max(r["newest"] for r in ok),
            "min_base_fee_wei": min(r["min"] for r in ok), "max_base_fee_wei": max(r["max"] for r in ok),
            "distinct_feeParams(alpha,kRate,invElasticity,minBaseFee,maxBaseFee,blockGasLimit)": fp,
            "feeParams_samples": sum(1 for r in rows if "feeParams" in r),
            "max_gasUsedRatio": max(r["ratioMax"] for r in ok),
            "lowest_windows": [{k: r[k] for k in ("oldest", "newest", "min", "max", "distinct")} for r in lows]}
    floors = {"governance_minBaseFee_live_wei": 20 * 10**9, "lowest_header_base_fee_seen_block_1_wei": 980_000_000,
              "genesis_header_base_fee_wei": 10**9, "chainspec_absolute_min_base_fee_wei": 1}
    out = {"unit_wei": U, "gain_bound_per_round_wei": GAIN, "fee_scan": scan, "floors": floors, "variants": {}}
    for name, v in lean["runs"].items():
        g = F(v["runs"]["200"]["attackGas"] - v["runs"]["100"]["attackGas"], 100) if "200" in v["runs"] else \
            F(v["runs"][200]["attackGas"] - v["runs"][100]["attackGas"], 100)
        r100 = v["runs"].get("100") or v["runs"][100]
        fixed = r100["attackGas"] - 100 * g
        row = {"marginal_gas_per_round": float(g), "fixed_execution_gas_per_tx": float(fixed),
               "tx_intrinsic_gas": 21000, "break_even_base_fee_wei": float(F(GAIN) / g), "at": {}}
        for fname, fee in floors.items():
            cost = g * fee
            row["at"][fname] = {"base_fee_wei": fee, "cost_per_round_wei": float(cost),
                                "net_per_round_wei": float(GAIN - cost), "cost_over_gain": float(cost / GAIN),
                                "profitable": bool(cost < GAIN)}
        out["variants"][name] = row
    best = min(out["variants"].values(), key=lambda r: r["marginal_gas_per_round"])
    g = F(best["marginal_gas_per_round"])
    fee = floors["governance_minBaseFee_live_wei"]
    one_usdc = 10**18
    rounds = -(-one_usdc // GAIN)
    gas = rounds * g
    out["grief_per_1_USDC_shortfall_at_20_gwei"] = {
        "rounds": rounds, "gas": float(gas), "full_30M_blocks": float(gas / 30_000_000),
        "fee_paid_wei": float(gas * fee), "fee_paid_USDC": float(gas * fee / 10**18),
        "recovered_by_attacker_USDC": float(F(rounds * GAIN, 10**18)),
        "net_cost_USDC": float((gas * fee - rounds * GAIN) / 10**18)}
    # lower bound independent of the attacker's design: every credited unit needs its own call into
    # settle()/settleFor(); a call to a warm account costs at least 100 gas (EIP-2929)
    out["design_independent_bound"] = {"min_gas_per_settle": 100, "base_fee_above_which_no_round_profits_wei": GAIN // 100,
                                       "live_floor_over_that_bound": float(F(fee, GAIN // 100))}
    json.dump(out, open(os.path.join(WORK, "results", "price.json"), "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
