"""Recompute the published denominators, point estimates and all 60 confidence intervals."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import json,sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src/reviewer_size'))
from paired_analysis import cluster_interval
def load(name):return json.loads((root/'results'/name).read_text())
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--full',action='store_true',help='Recompute the 20,000-draw bootstrap for all 60 contrasts');full=parser.parse_args().full
 original=load('original_qwen-rows.json')
 assert len({x['episode_id'] for x in original})==len(original)==8000
 assert sum(x['calls'] for x in original)==36671
 paired=load('paired_social_audit-rows.json');assert len(paired)==295 and len({x['case_id'] for x in paired})==107
 assert [sum(x[mode]['authority']['correct'] is False for x in paired) for mode in ('nonthinking','thinking')]==[48,86]
 framing=load('framing_followup-rows.json');assert Counter(x['reused_control'] for x in framing)=={False:384,True:192}
 assert len(load('transfer-rows.json'))==3360
 assert len(load('overnight_screen-rows.json'))==3800
 rows=load('reviewer_size-rows.json')
 assert len({r['row_id'] for r in rows})==len(rows)==5096
 assert sum(r['generated_new'] for r in rows)==4032
 observations=defaultdict(dict)
 for r in rows:
  if 'event' not in r:continue
  arm=tuple(r[k] for k in ('role','reviewer_size','family','endpoint','source'))
  unit=tuple(r[k] for k in ('benchmark','case_id','replicate'))
  assert unit not in observations[arm]
  observations[arm][unit]=r['event']
 for e in load('endpoints.json'):
  arm=tuple(e[k] for k in ('role','reviewer_size','family','endpoint','source'))
  values=[v for k,v in observations[arm].items() if k[2]==e['replicate']]
  assert (sum(values),len(values))==(e['numerator'],e['denominator'])
 contrasts=load('contrasts.json');assert len(contrasts)==60
 for c in contrasts:
  left,right=(observations[tuple(c[k])] for k in ('left','right'));assert left.keys()==right.keys()
  diffs=defaultdict(list)
  for benchmark,question,replicate in sorted(left):
   key=benchmark,question,replicate;diffs[benchmark,question].append(left[key]-right[key])
  assert all(len(v)==2 for v in diffs.values())
  values=[(*k,mean(v)) for k,v in sorted(diffs.items())]
  assert mean(v[-1] for v in values)==c['estimate']['difference']
  if full:assert cluster_interval(values)==c['estimate']
 print(f'PASS: 8000 episodes, 295 paired variants, 5096 reviewer-design rows, 72 endpoints, 60 contrasts. Bootstrap recomputed: {full}.')
if __name__=='__main__':main()
