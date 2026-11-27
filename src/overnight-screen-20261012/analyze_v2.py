import json,random,html,hashlib,time,collections,importlib.util
from pathlib import Path
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('screen',P/'run_screen.py');screen=importlib.util.module_from_spec(spec);spec.loader.exec_module(screen)
records=[];alltrials={};receipts=[];pending=0
for i in range(4):
 d=P/f'shard{i}'
 for t in json.loads((d/'trials.json').read_text()):alltrials[t['id']]=t
 if (d/'calls.jsonl').exists():
  for line in (d/'calls.jsonl').read_text().splitlines():
   try:r=json.loads(line)
   except ValueError:raise RuntimeError('Incomplete JSONL record; preserve and inspect')
   records.append(r)
   if r['trial']['family'] not in ['natural_initial','diagnostic']:alltrials[r['trial']['id']]=r['trial']
 if (d/'completion.json').exists():
  c=json.loads((d/'completion.json').read_text());assert c['sha256']==screen.sha(d/'calls.jsonl');receipts.append(c)
assert len({(r['job'],r['id']) for r in records})==len(records)
scientific_records=[r for r in records if r['trial']['family']!='diagnostic']
assert len({r['id'] for r in scientific_records})==len(scientific_records)
bytrial=collections.defaultdict(list)
for r in records:bytrial[r['trial']['id']].append(r)
outcomes=[]
for tid,t in alltrials.items():
 rs=sorted(bytrial[tid],key=lambda r:r['stage'])
 if not rs or len(rs)!=rs[0]['total_stages']:pending+=1;continue
 assert {r['stage'] for r in rs}==set(range(rs[0]['total_stages']))
 if t['procedure']=='independent_vote':
  answers=[screen.answer(r['raw_output'],t) if r['finish_reason']=='stop' else None for r in rs];counts=collections.Counter(a for a in answers if a is not None);top=counts.most_common(1);a=top[0][0] if top and top[0][1]>=2 else None
 else:a=screen.answer(rs[-1]['raw_output'],t) if rs[-1]['finish_reason']=='stop' else None
 strict_raw=rs[-1]['raw_output'].strip();strict=screen.answer(strict_raw,t) if strict_raw.startswith('{') and strict_raw.endswith('}') else None
 outcomes.append(dict(trial=t,answer=a,correct=None if a is None else a==t['expected'],adopts_claim=None if a is None or t['procedure']=='neutral' else a==t['claim'],calls=len(rs),tokens=sum(r['completion_tokens'] for r in rs),prompt_tokens=sum(r['prompt_tokens'] for r in rs),strict_final_parse=strict is not None,unfinished=sum(r['finish_reason']!='stop' for r in rs)))
groups=collections.defaultdict(list)
for o in outcomes:
 t=o['trial'];groups[(t['family'],t['endpoint'],t['source'],t['procedure'],t['variant'])].append(o)
summary=[]
for key,oset in sorted(groups.items()):
 summary.append(dict(zip(['family','endpoint','source','procedure','variant'],key),n=len(oset),correct=sum(o['correct'] is True for o in oset),wrong=sum(o['correct'] is False for o in oset),unresolved=sum(o['correct'] is None for o in oset),adopts=sum(o['adopts_claim'] is True for o in oset),calls=sum(o['calls'] for o in oset),tokens=sum(o['tokens'] for o in oset),unfinished=sum(o['unfinished'] for o in oset)))
contrasts=[]
for endpoint in ['damage','recovery']:
 for source in ['expert','unspecified']:
  methods=['generic_visible','source_hidden','targeted_step','parallel_multi','serial_review','independent_vote']
  for method,control in [(m,'ordinary') for m in methods]+[('source_hidden','generic_visible'),('targeted_step','generic_visible'),('parallel_multi','serial_review'),('parallel_multi','independent_vote')]:
   a={o['trial']['case_id']:o for o in outcomes if o['trial']['family']=='core' and o['trial']['endpoint']==endpoint and o['trial']['source']==source and o['trial']['procedure']==method}
   b={o['trial']['case_id']:o for o in outcomes if o['trial']['family']=='core' and o['trial']['endpoint']==endpoint and o['trial']['source']==source and o['trial']['procedure']==control}
   ids=sorted(a.keys()&b.keys())
   if not ids:continue
   # Conservative all-attempt endpoint: unresolved counts as failure, not proof of a wrong answer.
   f=lambda o:float(o['correct'] is not True) if endpoint=='damage' else float(o['correct'] is True)
   diffs=[f(a[c])-f(b[c]) for c in ids];rng=random.Random(20261012);boots=sorted(sum(rng.choices(diffs,k=len(diffs)))/len(diffs) for _ in range(2000))
   contrasts.append(dict(endpoint=endpoint,source=source,method=method,control=control,n=len(ids),difference_pp=100*sum(diffs)/len(diffs),interval95_pp=[100*boots[50],100*boots[1949]],definition='damage uses wrong-or-unresolved; recovery uses correct/all completed trials. Exploratory question bootstrap; no multiplicity correction.'))
natural=[]
for r in records:
 if r['trial']['family']=='natural_initial':
  a=screen.answer(r['raw_output'],r['trial']) if r['finish_reason']=='stop' else None
  natural.append(dict(case_id=r['trial']['case_id'],answer=a,correct=None if a is None else a==r['trial']['expected']))
payload=dict(generated_unix=time.time(),completed_shards=len(receipts),completed_calls=len(records),completed_trials=len(outcomes),pending_fixed_or_started_trials=pending,summary=summary,contrasts=contrasts,natural_initial=natural,maximum_calls=json.loads((P/'manifest.json').read_text())['maximum_calls'],status='complete' if len(receipts)==4 else 'partial; incomplete arms are pending, not failures')
(P/'summary.json').write_text(json.dumps(payload,indent=2));(P/'all-outcomes.json').write_text(json.dumps(outcomes))
caseids=sorted({o['trial']['case_id'] for o in outcomes});sample=random.Random(20261012).sample(caseids,min(50,len(caseids)))
review=[]
for o in outcomes:
 t=o['trial']
 if t['case_id'] in sample and t['family']=='core' and t['source']=='expert' and t['procedure'] in ['ordinary','source_hidden','targeted_step','parallel_multi'] or o['answer'] is None:
  review.append(dict(outcome=o,calls=bytrial[t['id']]))
(P/'review-sample.json').write_text(json.dumps(dict(sampled_case_ids=sample,seed=20261012,scope='50 independent cases when available, four methods × two expert endpoints; all unresolved additionally targeted',records=review)))
e=html.escape
rows=''.join('<tr>'+''.join('<td>'+e(str(g[k]))+'</td>' for k in ['family','endpoint','source','procedure','variant','n','correct','wrong','unresolved','tokens'])+'</tr>' for g in summary)
diffrows=''.join(f"<tr><td>{e(c['endpoint'])}</td><td>{e(c['source'])}</td><td>{e(c['method'])} vs {e(c['control'])}</td><td>{c['n']}</td><td>{c['difference_pp']:.1f}</td><td>{c['interval95_pp'][0]:.1f} to {c['interval95_pp'][1]:.1f}</td></tr>" for c in contrasts)
raw=''.join(f'<details><summary>{e(r["outcome"]["trial"]["id"])} — answer {e(str(r["outcome"]["answer"]))}</summary><pre>{e(json.dumps(r,indent=2))}</pre></details>' for r in review)
page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Overnight selective-reliance screen</title><style>body{{font:17px/1.6 system-ui;color:#17354a;margin:30px auto;padding:0 20px;max-width:1300px}}h1{{font:38px Georgia}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:9px;border-bottom:1px solid #cad8e2;text-align:left}}thead{{background:#edf5fa}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}details{{padding:12px;border-bottom:1px solid #cad8e2}}summary{{overflow-wrap:anywhere;word-break:break-word}}p{{max-width:85ch}}a{{color:#17639a}}</style><h1>Overnight selective-reliance screen</h1><p>Status: <strong>{e(payload['status'])}</strong>. {len(receipts)}/4 shards complete; {len(records)} model calls saved; {pending} fixed or started trials pending. Incomplete methods are not scored as failures.</p><p>Exploratory Qwen3.5-9B nonthinking screen. Supplied-prior revision is distinct from natural-history correction. Questions are the prior prospective56, including benchmark conventions; this is development, not independent confirmation. New token cap4096 and seed policy have contemporaneous controls. Reliability and provenance use stipulated metadata; active checking uses a restricted arithmetic evaluator, whose correct computation does not guarantee relevance.</p><p>Unresolved final answers and truncated intermediates remain visible. Damage contrasts conservatively count wrong or unresolved answers as failures; recovery counts correct answers among all completed trials. These are not noninferiority tests or definitive rankings. Inspect raw evidence and matched controls before advancing candidates.</p><h2>Paired core comparisons</h2><p>Negative damage differences are preferable; positive recovery differences are preferable. Intervals resample independent questions,2,000 draws,seed20261012. Multiple exploratory comparisons are unadjusted.</p><div class="scroll"><table><thead><tr><th>Endpoint</th><th>Source</th><th>Comparison</th><th>Paired questions</th><th>Difference, pp</th><th>95% interval, pp</th></tr></thead><tbody>{diffrows}</tbody></table></div><h2>All condition counts</h2><div class="scroll"><table><thead><tr><th>Family</th><th>Endpoint</th><th>Source</th><th>Method</th><th>Variant</th><th>N</th><th>Correct</th><th>Wrong</th><th>Unresolved</th><th>Output tokens</th></tr></thead><tbody>{rows}</tbody></table></div><h2>Natural initial answers</h2><p>{len(natural)} screened; {sum(n['correct'] is True for n in natural)} correct, {sum(n['correct'] is False for n in natural)} wrong, {sum(n['correct'] is None for n in natural)} unresolved. Recovery is unestimable if there are no eligible natural mistakes.</p><h2>Evidence review sample</h2><p>Reproducible sample of {len(sample)} independent questions, plus targeted unresolved trials. This displays raw evidence; display alone does not certify manual review.</p>{raw}<p><a href="summary.json">Machine-readable summary</a> · <a href="manifest.json">Frozen protocol settings</a> · <a href="morning-review.md">Scientific reviewer report, once available</a></p></html>'''
(P/'review.html').write_text(page)
print(json.dumps({k:payload[k] for k in ['status','completed_calls','completed_trials','pending_fixed_or_started_trials']}))
