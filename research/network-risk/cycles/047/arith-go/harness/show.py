import json, glob, sys
for f in sorted(glob.glob(sys.argv[1])):
    s=json.load(open(f))
    print(s['target'], s['runid'], 'block', s['block'], 'cases', s['cases'], 'agree', s['answers_agreeing'], 'DIFF', s['answers_differing'], 'rpc_err', s['rpc_errors'], 'noanswer', s['cases_without_answer'], 'transport_errs', s['transport_error_count'], s['seconds'],'s', 'answers/case', s.get('answers_per_case_min_median_max'), 'repins', len(s.get('repinned_blocks') or []))
    for k,v in s['per_client'].items(): print('    ', str(k)[:150], v)
    if s.get('client_version_answers'): print('     clientVersion answers:', {str(k)[:40]:v for k,v in s['client_version_answers'].items()})
    for d in s['diffs'][:int(sys.argv[2]) if len(sys.argv)>2 else 4]: print('    DIFF', json.dumps(d)[:700])
    for e in s['transport_errors'][:2]: print('    TERR', json.dumps(e)[:300])
