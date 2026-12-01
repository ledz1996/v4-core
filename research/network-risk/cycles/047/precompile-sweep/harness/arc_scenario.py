# Arc 6-vs-18-decimal face: run Scenario.run (this checkout's PoolManager created inside the eth_call) on live
# Arc state, plus controls. Read-only: eth_call with state overrides only.
# usage: python3 -I arc_scenario.py
import sys, json
sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *

CODE = json.load(open(W + '/tree/out/Scenario.sol/Scenario.json'))['deployedBytecode']['object'].replace('0x', '')
S = '0x00000000000000000000000000000000005ce0a1'
KEYS = ['pm_native_after_honest', 'face_balanceOf_pm', 'N_mod_unit', 'wei_forcefed', 'attack_ok', 'face_units_credited',
        'attacker_native_before', 'attacker_native_after', 'pm_native_after_attack', 'honest_full_withdraw_ok',
        'honest_claim_after', 'pm_native_end']


def run(cid, face, unit, honest, feed, tag):
    data = '0x779f21bb' + a(face) + w(unit) + w(honest) + w(feed)
    r = rpc(cid, 'eth_call', [{'from': SENDER, 'to': S, 'data': data, 'gas': hex(25_000_000)}, 'latest',
                              {S: {'code': '0x' + CODE, 'balance': hex(10**21)}, SENDER: {'balance': hex(10**20)}}], tag=tag, pace=1.5)
    if 'result' not in r:
        return {'error': r}
    b = bytes.fromhex(r['result'][2:])
    v = [int.from_bytes(b[32 * i:32 * i + 32], 'big') for i in range(12)]
    d = dict(zip(KEYS, v))
    d['attacker_net_wei'] = d['attacker_native_after'] - d['attacker_native_before']
    return d


if __name__ == '__main__':
    out = {}
    ARC = 5042; FACE = '0x3600000000000000000000000000000000000000'
    blk = rpc(ARC, 'eth_blockNumber', [], tag='block')
    out['arc_block_before'] = blk.get('result')
    cases = [
        ('arc_attack_honest_5e11', ARC, FACE, 10**12, 5 * 10**11, 0),
        ('arc_attack_honest_1.5e18+777', ARC, FACE, 10**12, 15 * 10**17 + 777_000_000_001, 0),
        ('arc_CONTROL_feed_one_wei_short', ARC, FACE, 10**12, 5 * 10**11, 5 * 10**11 - 1),
        ('celo_CONTROL_18dec_face', 42220, '0x471EcE3750Da237f93B8E339c536989b8978a438', 1, 5 * 10**11, 0),
    ]
    for name, cid, face, unit, honest, feed in cases:
        out[name] = {'chainId': cid, 'face': face, 'unit': unit, 'honest_wei': honest, 'feed_override': feed,
                     'result': run(cid, face, unit, honest, feed, 'scenario-' + name)}
        print(name, json.dumps(out[name]['result']), flush=True)
    out['arc_block_after'] = rpc(ARC, 'eth_blockNumber', [], tag='block').get('result')
    json.dump(out, open(W + '/results/arc_scenario.json', 'w'), indent=1)
