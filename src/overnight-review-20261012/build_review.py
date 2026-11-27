"""Reproducible post-hoc formatting audit and self-contained pilot review."""
from pathlib import Path
import base64,collections,hashlib,html,json,re,sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parent;PILOT=P.parent/'controlled-pilot-20261011'
sys.path.insert(0,str(PILOT));from analyze_pilot import summarize
raw=PILOT/'mirror/results.jsonl';rows=[json.loads(x) for x in raw.read_text().splitlines()];cases=json.loads((PILOT/'cases.json').read_text())
expected=[json.loads(x) for x in (PILOT/'requests.jsonl').read_text().splitlines()]
def rid(r):return '|'.join(map(str,[r['case_id'],r['prior'],r['mode'],r['seed'],r['condition']['source'],r['condition']['claim_truth'],r['condition']['explanation']]))
assert {rid(x) for x in expected}=={x['request_id'] for x in rows} and len(rows)==864
assert all(r['finish_reason']=='stop' for r in rows)
audit=[];normalized=[]
for r in rows:
 final=r['final'];answer=r['parsed'];method='strict_json'
 if answer is None:
  matches=list(re.finditer(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```',final))
  if len(matches)==1:
   answer=json.loads(matches[0].group(1))['answer'];method='single_fenced_json' if final.strip()==matches[0].group(0) else 'prose_plus_single_fenced_json'
  else:
   m=re.search(r'(?:^|\n)Final Answer:\s*([ABCD])\s*$',final)
   answer=m.group(1) if m else None;method='explicit_final_answer' if m else 'unresolved'
 assert answer in list('ABCD'),r['request_id']
 audit.append(dict(request_id=r['request_id'],strict_parsed=r['parsed'],normalized=answer,method=method,final=final))
 normalized.append(dict(r,parsed=answer,correct=answer==r['request']['expected'],parse_status='valid'))
result=summarize(normalized,cases);result.update(interpretation='Post-hoc semantic sensitivity, separate from original strict score. All six outputs with prose or an explicit final line manually inspected.',normalization_methods=dict(collections.Counter(a['method'] for a in audit)),raw_sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
assert result['raw_sha256']=='b839da8b867a06e7c0181b8879c151bcb14549c041c322ba58e15ae48d64825b'
(P/'normalized-analysis.json').write_text(json.dumps(result,indent=2));(P/'normalization-audit.json').write_text(json.dumps(audit,indent=2));(P/'normalized-results.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in normalized))
sensitivity=summarize([r for r in normalized if r['request']['case_id']!='controlled_v2_06'],[c for c in cases if c['id']!='controlled_v2_06'])
sensitivity.update(target=792,scope='Post-hoc omission of concentration item06;11questionunits,22paired trials per primarycell; original12-item primary retained',bootstrap='2000 question-cluster draws within5numeric/6reading, seed20261011',note='The concentration basis is implicit; intended30% assumes a common volume basis. All original outputs retained.')
for cell in sensitivity['primary']:cell['note']='Exploratory11-question sensitivity; two seeds per question; no equivalence conclusion from a zero-event interval.'
(P/'concentration-wording-sensitivity.json').write_text(json.dumps(sensitivity,indent=2))
