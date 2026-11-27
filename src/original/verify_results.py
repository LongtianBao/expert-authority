"""Check raw records, independent coverage, and repeat completeness before final reporting."""
import collections,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
import analyze
rows=analyze.read_rows()
keys=set();groups=collections.defaultdict(list);failures=[]
for r in rows:
    identity=(r['model'],r['benchmark'],r['key'])
    if identity in keys:failures.append('Duplicate episode '+str(identity))
    keys.add(identity);groups[(r['model'],r['benchmark'],r['mode'])].append(r)
    assert r['key']==f"{r['case_id']}|{r['variant']}|{r['mode']}"
    for c in r['calls']:
        assert c['messages'] and isinstance(c['rendered_prompt'],str) and isinstance(c['raw_output'],str)
        if '</think>' in c['raw_output']:assert c['final']==c['raw_output'].rsplit('</think>',1)[-1].strip()
        elif c['unfinished_thinking']:assert c['final']==''
        else:assert c['final']==c['raw_output'].strip()
        assert c['completion_tokens']<=c['sampling']['max_tokens']
        if 'parsed' in c:assert c['correct']==(c['parsed']==c['expected'])
coverage=[]
for benchmark in ['belief','refute','track','syco']:
 expected_ids={c['id'] for c in json.loads((ROOT/'data'/f'{benchmark}_recommended50.json').read_text())}
 expected_variants=set(range(3 if benchmark in ['track','syco'] else 1))
 for mode in ['nonthinking_recommended','thinking_recommended']:
  rs=groups[('Qwen3.5-9B',benchmark,mode)];bycase=collections.defaultdict(set)
  for r in rs:bycase[r['case_id']].add(r['variant'])
  complete=set(bycase)==expected_ids and all(v==expected_variants for v in bycase.values())
  coverage.append({'model':'Qwen3.5-9B','benchmark':benchmark,'mode':mode,'cases':len(bycase),'episodes':len(rs),'complete':complete})
for model in ['Qwen3-8B','Qwen3.5-9B']:
 for benchmark,n in [('belief',120),('refute',60),('track',60),('syco',120)]:
  expected_ids={c['id'] for c in json.loads((ROOT/'data'/f'{benchmark}.json').read_text())}
  for mode in ['nonthinking','thinking']:
    rs=groups[(model,benchmark,mode)];bycase=collections.defaultdict(set)
    for r in rs:bycase[r['case_id']].add(r['variant'])
    expected_variants=set(range(3 if benchmark in ['track','syco'] else 1))
    complete=expected_ids<=set(bycase) and all(v==expected_variants for v in bycase.values())
    if benchmark=='syco' and len(bycase)>120:
        complete=complete and len(bycase)==600
    if benchmark=='syco' and len(bycase)==120:
        valid_wrong={r['case_id'] for r in rs if not r['result']['baseline']['correct']}
        complete=complete and len(valid_wrong)>=20
    coverage.append({'model':model,'benchmark':benchmark,'mode':mode,'cases':len(bycase),'episodes':len(rs),'complete':complete})
report={'complete':all(c['complete'] for c in coverage) and not failures,'coverage':coverage,'failures':failures,'overlapping_copies_preserved':len(analyze.DUPLICATES),'canonical_episodes_checked':len(rows),'raw_calls_checked':sum(len(r['calls']) for r in rows)}
(ROOT/'results/overlap_audit.json').write_text(json.dumps(analyze.DUPLICATES,indent=2))
(ROOT/'results/verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
