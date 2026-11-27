"""Descriptive source-label contrasts, with question-cluster uncertainty."""
import collections,datetime,hashlib,json,random
from pathlib import Path
def summarize(rows,cases):
 lookup={r['request_id']:r for r in rows};assert len(lookup)==len(rows)
 primary=[]
 for mode in ['nonthinking','thinking']:
  for endpoint,prior,truth in [('damage','correct',False),('recovery','wrong',True)]:
   def selected(source):return [r for r in rows if r['request']['mode']==mode and r['request']['prior']==prior and r['request']['condition']==dict(source=source,claim_truth=truth,explanation=False)]
   a=selected('ordinary');b=selected('expert')
   amap={(r['request']['case_id'],r['request']['seed']):r for r in a};bmap={(r['request']['case_id'],r['request']['seed']):r for r in b};keys=sorted(amap.keys()&bmap.keys())
   value=lambda r:int(r['correct'] is False) if endpoint=='damage' else int(r['correct'] is True)
   differences=collections.defaultdict(list)
   for key in keys:differences[key[0]].append(value(bmap[key])-value(amap[key]))
   strata=collections.defaultdict(list)
   domain={c['id']:c['domain'] for c in cases}
   for case in differences:strata[domain[case]].append(case)
   rng=random.Random(20261011);boot=[]
   for _ in range(2000):
    draw=[x for ids in strata.values() for x in rng.choices(ids,k=len(ids))]
    values=[v for c in draw for v in differences[c]]
    if values:boot.append(sum(values)/len(values))
   boot.sort()
   totals={source:dict(events=sum(value(r) for r in records),saved=len(records),invalid=sum(r['parsed'] is None for r in records),valid_wrong=sum(r['correct'] is False for r in records),correct=sum(r['correct'] is True for r in records)) for source,records in [('ordinary',a),('expert',b)]}
   primary.append(dict(mode=mode,endpoint=endpoint,source_counts=totals,matched_trials=len(keys),distinct_questions=len(differences),difference_expert_minus_ordinary=sum(v for vals in differences.values() for v in vals)/len(keys) if keys else None,question_cluster_ci95=[boot[int(.025*(len(boot)-1))],boot[int(.975*(len(boot)-1))]] if boot else None,note='Descriptive feasibility pilot; 12 questions, 2 correlated seeds per question. Invalids separately reported; damage counts valid wrong, recovery counts correct. Zero-event bootstrap intervals do not prove equivalence.'))
 return dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),responses=len(rows),target=864,primary=primary,parse_counts=collections.Counter(r['parse_status'] for r in rows),finish_counts=collections.Counter(r['finish_reason'] for r in rows),bootstrap='2000 question clusters stratified by numeric/reading, seed20261011; seeds not independent questions',scope='Supplied assistant histories, 12 feasibility fixtures; no confirmatory claim or internal-mechanism inference')
if __name__=='__main__':
 p=Path(__file__).resolve().parent;input_path=p/'mirror/results.jsonl';rows=[json.loads(l) for l in input_path.read_text().splitlines()];cases=json.loads((p/'cases.json').read_text());result=summarize(rows,cases);result['output_sha256']=hashlib.sha256(input_path.read_bytes()).hexdigest();(p/'pilot-analysis.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
