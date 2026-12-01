# Cycle 47: re-apply the corrected classifier (lib.classify) to every stage B observation and write sweep.json.
# Adds, per target: what the PoolManager would conclude for sync/settle (balanceOf) and take (transfer),
# whether the target is a currency honest users hold (native face, wrapped native, fee currency, TIP-20),
# and the candidate rule: credit or payout in an honest currency without the matching real movement.
import sys, json, glob, os
sys.path.insert(0, '/home/user/v4-core/research/network-risk/cycles/047/precompile-sweep/harness')
from lib import *

WRAPPED = {1: '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2', 42161: '0x82af49447d8a07e3bd95bd0d56f35241523fbab1',
           137: '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270', 56: '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c',
           43114: '0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7', 143: '0x3bd359c1119da7da1d913d1c4d2b7c461115433a',
           196: '0xe538905cf8410324e03a5a23c1c177a474d59b2b', 999: '0x5555555555555555555555555555555555555555'}
FACES = {42220: ['0x471ece3750da237f93b8e339c536989b8978a438'], 137: ['0x0000000000000000000000000000000000001010'],
         10: ['0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000'], 7777777: ['0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000'],
         5042: ['0x3600000000000000000000000000000000000000']}


def honest_kind(cid, addr_, row, celo_fee):
    a_ = addr_.lower()
    if a_ in FACES.get(cid, []): return 'native-face'
    if a_ == WRAPPED.get(cid) or a_ == '0x4200000000000000000000000000000000000006': return 'wrapped-native'
    if cid == 42220 and a_ in celo_fee: return 'celo-fee-currency-or-adapter'
    if cid == 4217 and a_.startswith('0x20c0'): return 'tip20'
    if cid == 5042 and a_.startswith('0x3600'): return 'arc-system-token'
    return None


def main():
    celo_fee = set()
    f = W + '/results/celo_fee_currencies.json'
    if os.path.exists(f):
        cf = json.load(open(f)); celo_fee = {x.lower() for x in cf.get('currencies', [])}
    sweep = []; summary = {}
    for fn in sorted(glob.glob(W + '/results/stageB_*.json')):
        d = json.load(open(fn)); cid = d['chainId']; n = 0
        for row in d['rows']:
            obs = row.get('obs_isolated') or row['obs']
            c = classify(obs)
            kind = honest_kind(cid, row['address'], row, celo_fee)
            b = c['balanceOf_PM']
            silent = [t for t in c['transfers'] if t['pm_concludes_success'] and t['amount'] in (1, 'max')
                      and not ((t['balanceOf_after'] is not None and b is not None and t['balanceOf_after'] < b))]
            # a payout "without movement" only counts if neither the token balance nor the PM's native balance fell
            pay_no_move = []
            for x, t in zip(obs['xfer'], c['transfers']):
                if t in silent and x['native_pm'] >= obs['native_pm0'] and x['to'] == 'R':
                    pay_no_move.append(t['amount'])
            fed_rise = c.get('feed_rise')
            concl = {
                'sync_settle': 'reverts (balanceOf unusable)' if b is None else ('constant' if obs['codesize'] == 0 else 'reads %d' % b),
                'take_amount1_to_EOA': [t['pm_concludes_success'] for t in c['transfers'] if t['to'] == 'R' and t['amount'] == 1][0],
                'take_max_to_EOA': [t['pm_concludes_success'] for t in c['transfers'] if t['to'] == 'R' and t['amount'] == 'max'][0],
                'payout_without_movement': pay_no_move,
                'balanceOf_rises_on_forcefeed': fed_rise,
            }
            candidate = bool(kind and (pay_no_move or (fed_rise and fed_rise > 0)))
            sweep.append({'network': d['name'], 'chainId': cid, 'address': row['address'], 'codesize': obs['codesize'],
                          'codehash': obs['codehash'], 'why_listed': row['why_listed'], 'honest_currency_kind': kind,
                          'pm_conclusions': concl, 'flags': c['flags'], 'hook_valid': c['hook_valid'], 'hook_flags': c['hook_flags'],
                          'hook_callbacks': c['hook_callbacks'], 'unlockCallback': c['unlock'], 'native_call': c['native_call'],
                          'observations': obs, 'needs_followup': candidate})
            n += 1
        summary[cid] = {'name': d['name'], 'targets': n, 'probe_errors': len(d['errors'])}
    json.dump({'summary': summary, 'targets': sweep}, open(W + '/sweep.json', 'w'), indent=0)
    for cid, s in summary.items(): print(cid, s)
    for t in sweep:
        if t['needs_followup'] or t['honest_currency_kind']:
            print('HONEST' if t['honest_currency_kind'] else '', t['chainId'], t['address'], t['honest_currency_kind'],
                  json.dumps(t['pm_conclusions']), t['flags'])
    print('payout_without_movement (any currency):', [(t['chainId'], t['address']) for t in sweep if t['pm_conclusions']['payout_without_movement']][:80])
    print('valid hook addresses:', [(t['chainId'], t['address'], t['hook_flags'], [(h['name'], h['ok'], h['rds'], h['returns_own_selector']) for h in t['hook_callbacks']]) for t in sweep if t['hook_valid']])
    print('unlockCallback ok:', [(t['chainId'], t['address'], t['unlockCallback']) for t in sweep if t['unlockCallback']['ok'] and t['codesize']])


if __name__ == '__main__':
    main()
