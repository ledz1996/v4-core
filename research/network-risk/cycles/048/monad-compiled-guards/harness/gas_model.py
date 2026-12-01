"""Executable model of how the Monad compiler charges gas per basic block, run over the real basic blocks of this
checkout's PoolManager runtime, against the per-instruction charging of an interpreter.

Sources (category-labs/monad @ 2690448babbf):
  compiler/ir/x86.cpp:409 emit_gas_decrement        jump-destination block: sub [gas], base+1 ; jl Error
                                                    other block: sub [gas], base ; jl Error only when the static work
                                                    accumulated since the last check reaches 1000 (emitter.cpp:1054,
                                                    :1307, emitter.hpp:57)
  runtime/storage.hpp:47 tstore                     no gas test before host->set_transient_storage
  runtime/storage.cpp:71 sstore                     gas_remaining + remaining_block_base_gas + min_gas <= 2300 -> OutOfGas
  runtime/call.cpp:140 call_impl                    gas_remaining + remaining_block_base_gas < 0 -> OutOfGas (before host->call)
  runtime/log.cpp:45 log_impl                       deduct_gas only when the data size is > 0
  runtime/types.hpp:252 deduct_gas                  gas_remaining -= x ; < 0 -> OutOfGas          (every dynamic charge)
  runtime/context.cpp:174 copy_result_data          gas_remaining < 0 -> EVMC_OUT_OF_GAS           (RETURN / REVERT / STOP)
  execution/ethereum/execute_message.cpp:143,165    status != SUCCESS -> reject_frame -> State::pop_reject()

Model: a frame is a walk over blocks.  Chains start at block 0 (frame entry) or at any jump-destination block with any
entry gas G >= 0, follow fall-through (JUMPI not taken) and may leave at any JUMPI (taken) or at the terminator.
Dynamic gas is a per-run non-negative vector on the instructions that have one (0 in the exhaustive pass, random in
the sampled pass).  For every chain, every exit point and every G the model checks

  P1  interpreter runs out of gas inside the chain   =>  the compiled frame ends in failure (never SUCCESS/REVERT),
  P2  interpreter leaves the chain with gas g        =>  compiled leaves it with the same g and the same effects,
  P3  a compiled run that is already out of gas (interpreter view) never performs CALL / SSTORE / CREATE
      (TSTORE and a LOG without data bytes have no gas test in the runtime and can run),
  and records the instructions that a compiled run executes after the interpreter's out-of-gas point (they are
  undone by pop_reject because of P1).

usage: python3 -I gas_model.py <artifact PoolManager.json> [--negctl noexitcheck|nocallguard|nojdcheck]
"""
import sys, os, json, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sites import blocks_of, OPS

NEG = sys.argv[sys.argv.index("--negctl") + 1] if "--negctl" in sys.argv else None
GUARDED = {"SSTORE", "CALL", "STATICCALL", "DELEGATECALL", "CALLCODE", "CREATE", "CREATE2"}
DYN = {"SSTORE", "CALL", "STATICCALL", "DELEGATECALL", "CREATE", "CREATE2", "LOG0", "LOG1", "LOG2", "LOG3", "LOG4", "SLOAD",
       "KECCAK256", "MLOAD", "MSTORE", "MSTORE8", "CALLDATACOPY", "CODECOPY", "RETURNDATACOPY", "MCOPY", "EXP", "BALANCE",
       "EXTCODESIZE", "EXTCODEHASH", "EXTCODECOPY"}
EFFECT = {"TSTORE", "SSTORE", "CALL", "DELEGATECALL", "CREATE", "CREATE2", "LOG0", "LOG1", "LOG2", "LOG3", "LOG4"}
TERM_GAS = {"JumpI": 10, "Jump": 8, "SelfDestruct": 5000}


def prepare(blocks):
    acc = 0
    for b in blocks:
        b["names"] = [(pc, OPS[op][0], OPS[op][3]) for pc, op, _ in b["instrs"]]
        b["base"] = sum(c for _, _, c in b["names"]) + TERM_GAS.get(b["term"], 0)
        if b["jumpdest"]:
            acc = 0
            b["charge"], b["checked"] = b["base"] + 1, True
        else:
            b["charge"] = b["base"]
            b["checked"] = False
            if b["base"]:
                acc += b["base"]
                if acc >= 1000:
                    acc = 0
                    b["checked"] = True


def interp(chain, exit_at, G, dyn):
    """returns (status, gas, effects).  status: 'oog' | 'left'.  exit_at = index of the block whose JUMPI is taken, or None"""
    g, eff = G, []
    for bi, b in enumerate(chain):
        if b["jumpdest"]:
            if g < 1:
                return "oog", 0, eff
            g -= 1
        for pc, nm, c in b["names"]:
            c += dyn.get(pc, 0)
            if nm == "SSTORE" and g <= 2300:
                return "oog", 0, eff
            if g < c:
                return "oog", 0, eff
            g -= c
            if nm in EFFECT:
                eff.append((pc, nm))
        tg = TERM_GAS.get(b["term"], 0)
        if g < tg:
            return "oog", 0, eff
        g -= tg
        if b["term"] == "JumpI" and exit_at == bi:
            break
    return "left", g, eff


def compiled(chain, exit_at, G, dyn):
    """returns (status, gas, effects, doomed_effects).  status: 'fail' | 'left'"""
    g, eff = G, []
    for bi, b in enumerate(chain):
        g -= b["charge"]
        if (b["checked"] and not (NEG == "nojdcheck" and b["jumpdest"])) and g < 0:
            return "fail", 0, eff
        rem = b["base"]
        for pc, nm, c in b["names"]:
            rem -= c
            d = dyn.get(pc, 0)
            if nm == "SSTORE" and g + rem + c <= 2300:
                return "fail", 0, eff
            if nm in ("CALL", "STATICCALL", "DELEGATECALL", "CALLCODE", "CREATE", "CREATE2"):
                # negative control `nocallguard`: the callee is entered without the gas_left_here < 0 test
                if g - d + rem < 0 and NEG != "nocallguard":
                    return "fail", 0, eff
                g -= d
            elif nm in DYN and d > 0:
                # deduct_gas is only reached when there is something to charge (cold access, memory expansion,
                # LOG data bytes, copy words): a warm SLOAD, an MSTORE inside allocated memory or a LOG without data
                # run without any gas test
                g -= d
                if g < 0:
                    return "fail", 0, eff
            if nm in EFFECT:
                eff.append((pc, nm))
        if b["term"] == "JumpI" and exit_at == bi:
            break
    last = chain[exit_at] if exit_at is not None else chain[-1]
    t = "JumpI" if exit_at is not None else last["term"]
    if t in ("Return", "Stop", "Revert", "Stop(implicit end)"):
        if g < 0 and NEG != "noexitcheck":          # copy_result_data
            return "fail", 0, eff
        return "left", g, eff
    if t in ("InvalidInstruction", "SelfDestruct"):
        return "fail", 0, eff
    # Jump / JumpI taken / FallThrough: the next block is a jump destination: sub base+1 ; jl Error  (base+1 >= 1)
    if g < 1 and NEG != "nojdcheck":
        return "fail", 0, eff
    return "left", g, eff


def main():
    art = json.load(open(sys.argv[1]))
    code = bytes.fromhex(art["deployedBytecode"]["object"][2:])
    blocks = blocks_of(code)
    prepare(blocks)
    rnd = random.Random(48)
    viol = {"P1": [], "P2": [], "P3": []}
    doomed_effects = {}
    runs = chains = 0
    for start in range(len(blocks)):
        if start != 0 and not blocks[start]["jumpdest"]:
            continue
        chain = [blocks[start]]
        i = start
        while blocks[i]["term"] == "JumpI" and i + 1 < len(blocks) and not blocks[i + 1]["jumpdest"]:
            i += 1
            chain.append(blocks[i])
        # a JUMPI whose fall-through block is a jump destination ends the chain (that block checks)
        chains += 1
        total = sum(b["charge"] for b in chain)
        exits = [None] + [k for k, b in enumerate(chain) if b["term"] == "JumpI"]
        dyn_pcs = [pc for b in chain for pc, nm, _ in b["names"] if nm in DYN]
        for ex in exits:
            sub = chain if ex is None else chain[:ex + 1]
            for mode in ("static", "sampled"):
                Gs = range(0, total + 2) if mode == "static" else [rnd.randrange(0, total + 6000) for _ in range(40)]
                for G in Gs:
                    dyn = {} if mode == "static" else {pc: rnd.choice([0, 0, 3, 100, 2100, 5000]) for pc in dyn_pcs}
                    if any(nm == "SSTORE" for b in sub for _, nm, _ in b["names"]):
                        Gl = [G, G + 2300, G + 2301 + total]
                    else:
                        Gl = [G]
                    for g0 in Gl:
                        runs += 1
                        si, gi, ei = interp(sub, ex, g0, dyn)
                        sc, gc, ec = compiled(sub, ex, g0, dyn)
                        tag = (blocks.index(chain[0]), chain[0]["offset"], ex, g0, mode)
                        if si == "oog":
                            if sc != "fail":
                                viol["P1"].append(tag + (ec,))
                            extra = ec[len(ei):] if ec[:len(ei)] == ei else ec
                            for pc, nm in extra:
                                doomed_effects.setdefault((pc, nm), 0)
                                doomed_effects[(pc, nm)] += 1
                                if nm not in ("TSTORE",) and not nm.startswith("LOG"):
                                    viol["P3"].append(tag + ((pc, nm),))
                        else:
                            # leaving through a transfer needs the JUMPDEST gas of the target in both semantics
                            if sc == "fail":
                                last = sub[-1]
                                t = "JumpI" if ex is not None else last["term"]
                                if not (t in ("Jump", "JumpI", "FallThrough") and gi < 1):
                                    viol["P2"].append(tag + ("compiled fails, interpreter leaves with %d" % gi,))
                            elif gc != gi or ec != ei:
                                viol["P2"].append(tag + ("gas %d vs %d" % (gc, gi),))
    out = {"negctl": NEG, "blocks": len(blocks), "chains": chains, "runs": runs,
           "violations": {k: len(v) for k, v in viol.items()},
           "first_violations": {k: [str(x) for x in v[:4]] for k, v in viol.items()},
           "instructions_executed_after_the_interpreter_out_of_gas_point": sorted([(pc, nm, n) for (pc, nm), n in doomed_effects.items()])}
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(out, open(os.path.join(here, "..", "results", "gas_model%s.json" % (("_negctl_" + NEG) if NEG else "")), "w"), indent=1)
    print(json.dumps(out, indent=1)[:3000])


if __name__ == "__main__":
    main()
