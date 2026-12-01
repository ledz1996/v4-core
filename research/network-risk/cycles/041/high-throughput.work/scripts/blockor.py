"""Does planting every wide execution of a site in a block at once (the cycle 40 environment plant) give the verdict that
the single-word plants predict, namely rejected exactly when at least one single plant is rejected? Runs the unmodified
validate_block path with PLANT_SITE on blocks with two or more wide executions. Usage: blockor.py <out.json> <n> <seed> <c41.txt> [...]"""
import sys, json, os, subprocess, collections, random
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out, n, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
C33 = '/home/user/v4-core/research/network-risk/cycles/033/theme-closed-producer-operand-census.work'
R = 'https://mainnet.megaeth.com/rpc'; BIN = W + '/build/stateless-validator.c41'; PMA = '0xacb7e78fa05d562e0a5d3089ec896d57d057d38e'
sites = {}; P = collections.defaultdict(list)
for fn in sys.argv[4:]:
    for ln in open(fn):
        f = ln.split()
        if f[0] == 'B': sites[int(f[1])] = (int(f[6]), int(f[7]), int(f[8]))
        elif f[0] == 'P' and f[2] == '22892' and f[4] == '0':
            P[int(f[1])].append(f[6] == 'E' or any(int(x) for x in f[6:10]))
multi = sorted(b for b, v in P.items() if len(v) >= 2 and len(v) == sites[b][0])
rnd = random.Random(seed); rnd.shuffle(multi)
# half with a rejected single plant, half without
yes = [b for b in multi if any(P[b])][:n // 2]; no = [b for b in multi if not any(P[b])][:n - n // 2]
res = []; agree = 0
for b in yes + no:
    d = W + '/out/ortmp'; subprocess.run(['rm', '-rf', d]); os.makedirs(d)
    open(d + '/blocks.txt', 'w').write('%d\n' % b)
    env = dict(os.environ, PLANT_SITE='%s:22892' % PMA, PLANT_OUT=d + '/planted.txt', PLANT_MODE='bit0', CENSUS_OUT='/dev/null'); env.pop('C41_OUT', None)
    subprocess.run(['timeout', '300', BIN, '--data-dir', d + '/data', '--genesis-file', C33 + '/build/sv-census/test_data/mainnet/genesis.json', '--rpc-endpoint', R, '--witness-endpoint', R,
                    '--block-list', d + '/blocks.txt', '--block-list-output-dir', d], env=env, capture_output=True)
    r = json.loads(open(d + '/results.jsonl').readline())
    planted = sum(1 for _ in open(d + '/planted.txt')) if os.path.exists(d + '/planted.txt') else 0
    rejected = r['status'] != 'validated'; ok = rejected == any(P[b]); agree += ok
    res.append({'block': b, 'executions': len(P[b]), 'singlePlantsRejected': sum(P[b]), 'allAtOncePlanted': planted, 'allAtOnce': r['status'], 'agree': ok, 'message': (r.get('message') or '')[:120]})
    print(b, len(P[b]), sum(P[b]), planted, r['status'], 'OK' if ok else 'DIFFERENT', flush=True)
    subprocess.run(['rm', '-rf', d])
json.dump({'jobs': len(res), 'agree': agree, 'seed': seed, 'results': res}, open(out, 'w'), indent=1); print('jobs', len(res), 'agree', agree)
