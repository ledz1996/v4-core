# Apply one mutant (from myspec) in tree2, run GapTests (debug profile, both modes), restore.
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.argv = [sys.argv[0], '../tree2', '/dev/null', 'debug', 'dry'] + sys.argv[1:]
from myspec import M
import importlib.util
ORIG = '/home/user/v4-core/src'; TREE = os.path.join(HERE, '../tree2')
def build(m):
    lines = open(os.path.join(ORIG, m['file'])).read().split('\n'); hits = [i for i, l in enumerate(lines) if m['anchor'] in l]
    base = hits[m['nth']]; nl = list(lines)
    for off, old, rep in m['edits']:
        i = base + off; nl[i] = '' if old is None else lines[i].replace(old, rep, 1)
    return '\n'.join(nl)
PAIRS = [('K003', 'test_gap_takeWithoutSettle_reverts'), ('K128', 'test_gap_doubleSettle_creditsOnce'),
         ('K124', 'test_gap_lockedAfterUnlock_sameTx'), ('K091', 'test_gap_removeRoundsDown'), ('K093', 'test_gap_removeRoundsDown'),
         ('K095', 'test_gap_feesRoundDown'), ('K061', 'test_gap_outOfRangeAtUpperEarnsNothing')]
res = {}
for mid, test in PAIRS:
    m = M[int(mid[1:]) - 1]; p = os.path.join(TREE, 'src', m['file']); orig = open(os.path.join(ORIG, m['file'])).read()
    open(p, 'w').write(build(m))
    try:
        for iso in (False, True):
            env = dict(os.environ, FOUNDRY_PROFILE='debug', FOUNDRY_FUZZ_RUNS='1000', FOUNDRY_FUZZ_SEED='0x4444')
            cmd = ['forge', 'test', '--match-path', 'test/GapTests.t.sol', '--match-test', test] + (['--isolate'] if iso else [])
            r = subprocess.run(cmd, cwd=TREE, env=env, capture_output=True, text=True); out = r.stdout + r.stderr
            line = [l for l in out.split('\n') if ('[PASS]' in l or '[FAIL' in l)]
            res['%s_%s' % (mid, 'iso' if iso else 'noiso')] = dict(test=test, rc=r.returncode, result=(line[0][:300] if line else out[-300:]), cmd='FOUNDRY_PROFILE=debug FOUNDRY_FUZZ_RUNS=1000 FOUNDRY_FUZZ_SEED=0x4444 ' + ' '.join(cmd))
            print(mid, iso, r.returncode, res['%s_%s' % (mid, 'iso' if iso else 'noiso')]['result'][:160], flush=True)
    finally:
        open(p, 'w').write(orig)
json.dump(res, open(os.path.join(HERE, '../results/gap_negative_controls.json'), 'w'), indent=1)
