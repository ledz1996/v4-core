# Collect the numbers reported in RESULT.md / RESULT.json from the result files.
import json, os, glob, re, collections
R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results'))
RAW = os.path.normpath(os.path.join(R, '..', 'raw'))
def J(n): return json.load(open(os.path.join(R, n)))
out = {}
cov = J('coverage.json')
out['case_set'] = {'file': 'results/cases_v1.jsonl', 'cases': cov['kept'], 'candidates': cov['candidates'], 'unique_candidates': cov['unique'],
                   'go_model_vs_exact_mismatches': len(cov['go_model_vs_exact_mismatches']),
                   'srcspec_vs_bytecode_mismatches': cov['srcspec_vs_bytecode_mismatches'],
                   'first_operand_ranges': cov['first_operand_ranges_over_all_candidates'], 'per_generator': cov['per_generator']}
z = collections.Counter(); zq = collections.defaultdict(collections.Counter)
for f in glob.glob(os.path.join(R, 'z3_knuth_n*.jsonl')):
    for l in open(f):
        r = json.loads(l); z[r.get('z3', 'error')] += 1
        zq['%s/n%s/%s' % (r.get('form'), r.get('n'), r.get('pred'))][r.get('z3', 'error')] += 1
out['z3_knuth'] = {'totals': dict(z), 'per_query_class': {k: dict(v) for k, v in sorted(zq.items())},
                   'port_confirmation_cases_v1': cov['z3_knuth_port_confirmation'],
                   'port_confirmation_supplement': J('coverage_z3_all.json')['z3_knuth_port_confirmation']}
out['backsolve'] = J('backsolve.jsonl.stats.json')
out['negctl_faults'] = [{k: r[k] for k in ('fault', 'model', 'cases', 'cases_exposing_fault', 'model_exceptions')} for r in J('negctl_faults.json')]
out['negctl_corrupt'] = {t: {'planted': [p['id'] for p in J('negctl_corrupt_planted.json')],
                             'reported': sorted(d['id'] for d in J('%s.negctl1.summary.json' % t)['diffs'] if d['kind'] == 'DIFF')} for t in ('anvil', 'avalanche')}
out['z3_negctl_W4'] = [{k: r[k] for k in ('query', 'n', 'W', 'result', 'expected', 'ok')} for r in J('z3_negctl_W4.json')]
out['z3_negctl_W6'] = [{k: r[k] for k in ('query', 'n', 'W', 'result', 'expected', 'ok')} for r in J('z3_negctl_W6.json')]
w = J('z3_negctl_w64.json'); out['z3_negctl_w64'] = {'windows_with_add_back': w['windows_with_add_back'], 'checked': w['checked'], 'failures': len(w['failures'])}
out['knuth_small_exhaustive'] = J('knuth_small_exhaustive.json')
out['memo_persist_model'] = J('memo_persist_model.json')
out['tick_div_scan'] = {'ticks': 887272, 'signatures': len(J('tick_div_scan.json')['signatures']),
                        'ticks_with_add_back': sum(s['count'] for s in J('tick_div_scan.json')['signatures'] if any('add_back' in t and 'no_add' not in t for t in s['tags'])),
                        'ticks_with_overflow_branch': sum(s['count'] for s in J('tick_div_scan.json')['signatures'] if any('overflow' in t for t in s['tags']))}
nets = {}
for t in ('anvil', 'celo', 'arbitrum', 'robinhood', 'elysium', 'polygon', 'bsc', 'avalanche'):
    p = os.path.join(R, '%s.answered.json' % t)
    if not os.path.exists(p):
        continue
    a = json.load(open(p))
    nets[t] = {k: a[k] for k in ('runids', 'raw_files', 'distinct_blocks', 'cases_answered', 'answers_agreeing', 'answers_differing', 'answers_per_case_min_median_max', 'per_client')}
    extra = {}
    for f in sorted(glob.glob(os.path.join(R, '%s.r1[xy].summary.json' % t))):
        s = json.load(open(f)); extra[s['runid']] = {'cases': s['cases'], 'agree': s['answers_agreeing'], 'differ': s['answers_differing'], 'rpc_errors': s['rpc_errors']}
    nets[t]['supplement_runs'] = extra
    refusals = []
    for f in sorted(glob.glob(os.path.join(R, '%s.*.summary.json' % t))):
        s = json.load(open(f))
        codes = collections.Counter(str(e.get('http')) for e in s.get('transport_errors', []) if 'http' in e)
        if s.get('transport_error_count'):
            refusals.append({'run': s['runid'], 'transport_errors': s['transport_error_count'], 'http_codes_in_first_50': dict(codes), 'stopped_on_refusal': s.get('stopped_on_refusal')})
        if s.get('rpc_errors'):
            msgs = collections.Counter(re.sub(r'[0-9a-fx]{20,}', '', d['got'][1])[:90] for d in s['diffs'] if d['kind'] == 'rpc_error')
            refusals.append({'run': s['runid'], 'rpc_error_answers': s['rpc_errors'], 'messages_in_first_400': dict(msgs)})
    nets[t]['refusals_and_errors'] = refusals
celo = {}
for run in sorted(os.listdir(os.path.join(RAW, 'celo'))):
    if run == 'headers':
        continue
    c = collections.Counter()
    for f in glob.glob(os.path.join(RAW, 'celo', run, 'batch_*.resp.json')):
        for cv in re.findall(r'"result":"((?:reth|Geth)[^"]*)"', open(f, 'rb').read().decode('latin1')):
            c[cv.split('/')[0]] += 1
    m = os.path.join(RAW, 'celo', run, 'manifest.json')
    celo[run] = {'clientVersion_answers': dict(c), 'geth_share': round(c['Geth'] / max(1, sum(c.values())), 4), 'block': json.load(open(m))['block'] if os.path.exists(m) else None}
out['celo_backend_share_per_run'] = celo
out['networks'] = nets
json.dump(out, open(os.path.join(R, 'final_numbers.json'), 'w'), indent=1)
print(json.dumps({k: out[k] for k in ('negctl_faults', 'negctl_corrupt', 'tick_div_scan', 'celo_backend_share_per_run')}, indent=0)[:4000])
for t, v in nets.items():
    print(t, json.dumps(v)[:900])
