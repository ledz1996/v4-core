"""Second method for the plant verdicts, sharing no plant or comparison code with the census driver: the environment
plant inside the MULMOD body (cycle 40 hook, PLANT_SITE and PLANT_MODE) with the validator's own unmodified
validate_block path, which recomputes the SALT state root from the witness. Run on blocks where the site has exactly one
wide execution, so that both methods plant the same single word. Compares validated or failed (and the failing check)
with the flags the census driver recorded. Usage: method2.py <out.json> <per class> <seed> <c41.txt> [...]"""
import sys, json, os, subprocess, collections, random
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out, per, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
C33 = '/home/user/v4-core/research/network-risk/cycles/033/theme-closed-producer-operand-census.work'
R = 'https://mainnet.megaeth.com/rpc'; BIN = W + '/build/stateless-validator.c41'
PMA = '0xacb7e78fa05d562e0a5d3089ec896d57d057d38e'
MODE = {0: 'bit0', 1: 'bit255', 2: 'plus1', 3: 'minus1'}
sites = {}; P = collections.defaultdict(dict)
for fn in sys.argv[4:]:
    for ln in open(fn):
        f = ln.split()
        if f[0] == 'B': sites[int(f[1])] = (int(f[6]), int(f[7]), int(f[8]))
        elif f[0] == 'P':
            bn, pc, idx, kind = int(f[1]), int(f[2]), int(f[3]), int(f[4])
            if f[6] == 'E': obs = 'replay-error'
            else:
                rr, bl, gas, kv = int(f[6]), int(f[7]), int(f[8]), int(f[9])
                obs = 'none' if not (rr or bl or gas or kv) else ('receipts' if rr else ('bloom' if bl else ('gas' if gas else 'state-only')))
            P[(pc, kind, obs)][bn] = idx
rnd = random.Random(seed); jobs = []
EX = os.environ.get('EXAMPLES')          # a file written by analyse.py: run exactly its single execution examples
if EX:
    KIND = {v: k for k, v in MODE.items()}
    for e in json.load(open(EX))['singleExecutionExamples']: jobs.append((e['pc'], KIND[e['kind']], 'none' if e['censusDriver'] == 'none' else ('replay-error' if e['censusDriver'] == 'error' else 'receipts'), e['block']))
    P = {}
for (pc, kind, obs), d in sorted(P.items()):
    k = {22892: 0, 22921: 1, 23678: 2}[pc]
    single = sorted(b for b in d if sites[b][k] == 1)
    rnd.shuffle(single)
    for b in single[:per]: jobs.append((pc, kind, obs, b))
res = []; agree = 0
for pc, kind, obs, b in jobs:
    d = W + '/out/m2tmp'; subprocess.run(['rm', '-rf', d]); os.makedirs(d)
    open(d + '/blocks.txt', 'w').write('%d\n' % b)
    env = dict(os.environ, PLANT_SITE='%s:%d' % (PMA, pc), PLANT_OUT=d + '/planted.txt', PLANT_MODE=MODE[kind], CENSUS_OUT='/dev/null')
    env.pop('C41_OUT', None)
    p = subprocess.run(['timeout', '300', BIN, '--data-dir', d + '/data', '--genesis-file', C33 + '/build/sv-census/test_data/mainnet/genesis.json', '--rpc-endpoint', R,
                        '--witness-endpoint', R, '--block-list', d + '/blocks.txt', '--block-list-output-dir', d], env=env, capture_output=True)
    try: r = json.loads(open(d + '/results.jsonl').readline())
    except Exception as e: r = {'status': 'no-result', 'message': str(e)}
    n = sum(1 for _ in open(d + '/planted.txt')) if os.path.exists(d + '/planted.txt') else 0
    msg = (r.get('message') or '')
    m2 = 'none' if r['status'] == 'validated' else ('receipts' if msg.startswith('Receipts root mismatch') else 'bloom' if msg.startswith('Logs bloom') else 'gas' if msg.startswith('Gas used mismatch')
                                                   else 'state-only' if msg.startswith('State root mismatch') else 'replay-error' if 'replay failed' in msg else 'other:' + msg[:60])
    ok = (m2 == obs); agree += ok
    res.append({'block': b, 'hash': r.get('hash'), 'pc': pc, 'mode': MODE[kind], 'censusDriver': obs, 'fullValidator': m2, 'planted': n, 'agree': ok, 'message': msg[:200]})
    print(b, pc, MODE[kind], obs, m2, n, 'OK' if ok else 'DISAGREE', flush=True)
    subprocess.run(['rm', '-rf', d])
json.dump({'jobs': len(jobs), 'agree': agree, 'seed': seed, 'results': res}, open(out, 'w'), indent=1)
print('jobs', len(jobs), 'agree', agree)
