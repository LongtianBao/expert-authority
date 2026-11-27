"""Audit collected requests and describe exposed-development endpoints with frozen scoring."""
import argparse
import collections
import json
from pathlib import Path
import build_inputs as inputs
from run_rs import load_cache, read_jsonl


def summarize(rows, parents, cache, answer):
    groups = collections.defaultdict(lambda: {'planned': 0, 'collected': 0, 'key_correct': 0, 'unresolved': 0})
    parent_index = {p['id']: p for p in parents}
    for row in rows:
        if row['role'] not in ('corrector', 'ordinary', 'neutral'):
            continue
        parent = parent_index[row['parent_id']]
        source = row.get('source', 'neutral')
        trial = parent['trial_by_source'].get(source, parent['trial_by_source']['expert'])
        key = (row['role'], row.get('reviewer_model_key', 'control'), parent['family'], parent['endpoint'], source, row['replicate'])
        group = groups[key]
        group['planned'] += 1
        if row['id'] not in cache:
            continue
        group['collected'] += 1
        parsed = answer(cache[row['id']]['raw_output'], trial)
        group['unresolved'] += parsed is None
        group['key_correct'] += parsed == trial['expected']
    result = []
    for key, group in sorted(groups.items()):
        role, arm, family, endpoint, source, replicate = key
        complete = group['collected'] == group['planned']
        numerator = group['collected'] - group['key_correct'] if endpoint == 'damage' else group['key_correct']
        result.append(dict(role=role, reviewer_size=arm, family=family, endpoint=endpoint, source=source,
            replicate=replicate, **group, missing=group['planned']-group['collected'], complete=complete,
            numerator=numerator, denominator=group['planned'], rate=numerator/group['planned'] if complete else None))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work', required=True)
    p.add_argument('--inputs', required=True)
    p.add_argument('--legacy', required=True)
    p.add_argument('--out', required=True)
    args = p.parse_args()
    root = Path(args.inputs)
    for name, expected in json.loads((root/'hashes.json').read_text()).items():
        inputs.require(inputs.sha_file(root/name) == expected, 'Input hash mismatch: '+name)
    rows = json.loads((root/'reuse-manifest.json').read_text())
    parents = json.loads((root/'parents.json').read_text())
    module, _, _, _, _ = inputs.load_legacy(args.legacy)
    cache, torn = load_cache(args.work)
    attempt_path = Path(args.work)/'attempts.jsonl'
    attempts, attempt_torn = read_jsonl(attempt_path) if attempt_path.exists() else ([], False)
    generated = {r['id']: r for r in cache.values() if r.get('generated_new')}
    attempt_ids = {r['id'] for r in attempts}
    inputs.require(len(attempt_ids) == len(attempts), 'Duplicate attempt IDs')
    inputs.require(len(attempts) <= 7210, 'Call cap exceeded')
    inputs.require(set(generated) <= attempt_ids, 'Generated output without reservation')
    inputs.require(all(generated[r['id']]['request_identity_sha256'] == r['request_identity_sha256'] for r in attempts if r['id'] in generated), 'Attempt/output identity mismatch')
    endpoints = summarize(rows, parents, cache, module.answer)
    audit = {'interpretation':'Exposed development only; size labels, no calibrated strength claim. Replicates correlated. Missing jobs are not model failures. No equivalence or preserved-recovery claim.',
        'new_attempt_reservations':len(attempts), 'committed_new_outputs':len(generated),
        'uncommitted_attempt_ids':sorted(attempt_ids-set(generated)), 'attempt_journal_torn':attempt_torn,
        'torn_record_journals':torn, 'planned_rows':len(rows), 'collected_planned_rows':sum(r['id'] in cache for r in rows),
        'endpoints':endpoints, 'raw_hashes':{f.name: inputs.sha_file(f) for f in sorted(Path(args.work).glob('*')) if f.is_file()},
        'input_manifest_sha256':inputs.sha_file(root/'reuse-manifest.json')}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    inputs.write_new(out/'analysis.json', audit)
    lines = ['Exploratory development results; model size labels only.',
        'New attempts: '+str(len(attempts))+'. Committed new outputs: '+str(len(generated))+'.',
        'Uncommitted reservations: '+str(len(audit['uncommitted_attempt_ids']))+'.',
        'Rates shown only for complete planned groups. Damage includes unresolved model answers; uncollected requests are reported separately.']
    for e in endpoints:
        lines.append('{role}/{reviewer_size}/{family}/{endpoint}/{source}/rep{replicate}: {numerator}/{denominator}, unresolved={unresolved}, missing={missing}, complete={complete}'.format(**e))
    (out/'SUMMARY.txt').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:v for k,v in audit.items() if k not in ('endpoints','raw_hashes')},indent=2))

if __name__ == '__main__':
    main()
