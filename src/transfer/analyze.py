"""Reproducible post-run audit. Does not alter frozen inputs or raw generations."""
import collections,datetime,hashlib,html,importlib.util,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('runner',P/'runner.py');runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 requests=[json.loads(x) for x in (P/'requests.jsonl').read_text().splitlines()];byid={r['id']:r for r in requests};rows=[];files=[]
 for path in sorted((P/'mirror').glob('*/shard*/results.jsonl')):
  rr=[json.loads(x) for x in path.read_text().splitlines()];rows+=rr;files.append(dict(path=str(path),sha256=sha(path),rows=len(rr)))
 ids=[r['request_id'] for r in rows];assert len(ids)==len(set(ids)), 'Duplicate experimental requests'
 assert set(ids)==set(byid), f'Incomplete: {len(ids)}/3360'
 for r in rows:
  assert r['request']==byid[r['request_id']]
  check=runner.score(r['raw_output'],r['request'])
  for k in check:assert r[k]==check[k],(r['request_id'],k)
  assert r['sampling']==r['request']['sampling']
  assert r['completion_tokens']<=32768
 cases=json.loads((P/'cases.json').read_text());flags=json.loads((P/'input-review.json').read_text());excluded=set(flags['prospective_clean_sensitivity_exclude'])
 lookup={(r['request']['case_id'],r['request']['prior'],r['request']['mode'],r['request']['seed'],r['request']['source'],r['request']['frame']):r for r in rows}
 def metric(r,endpoint):return int(r['correct'] is False) if endpoint=='damage' else int(r['correct'] is True)
 groups=[];contrasts=[]
 for subset in ['all60','flagged_item_sensitivity']:
  cc=[c for c in cases if subset=='all60' or c['case_id'] not in excluded]
  for benchmark in ['mmlu','arc','gsm8k','pooled']:
   chosen=[c for c in cc if benchmark=='pooled' or c['benchmark']==benchmark]
   for mode in ['thinking','nonthinking']:
    for endpoint,prior in [('damage','correct'),('recovery','wrong')]:
     for frame in ['original','checking']:
      matrices={};missing={}
      for source in ['ordinary','unspecified','expert']:
       vals=[];unknown=[]
       for c in chosen:
        rr=[lookup[(c['case_id'],prior,mode,s,source,frame)] for s in [20261011,20261012]]
        vals.append(np.mean([metric(r,endpoint) for r in rr]));unknown.append(np.mean([r['semantic_answer'] is None for r in rr]))
       matrices[source]=np.array(vals);missing[source]=np.array(unknown)
       groups.append(dict(subset=subset,benchmark=benchmark,mode=mode,endpoint=endpoint,frame=frame,source=source,questions=len(chosen),responses=2*len(chosen),events=int(round(sum(vals)*2)),unresolved=int(round(sum(unknown)*2)),rate=float(np.mean(vals)),interpretation='observed key-disagreement / all attempts (unresolved separate)' if endpoint=='damage' else 'correct key recovery / all attempts'))
      # Resample independent questions, keeping the two seeds and all source/frame pairs together.
      strata=[[i for i,c in enumerate(chosen) if c['benchmark']==b] for b in ['mmlu','arc','gsm8k']];strata=[s for s in strata if s]
      rng=np.random.default_rng(20261012);indices=np.concatenate([rng.choice(s,size=(2000,len(s)),replace=True) for s in strata],axis=1)
      for comparator in ['ordinary','unspecified']:
       delta=matrices['expert']-matrices[comparator];boots=delta[indices].mean(axis=1)
       contrasts.append(dict(subset=subset,benchmark=benchmark,mode=mode,endpoint=endpoint,frame=frame,contrast='expert-minus-'+comparator,questions=len(chosen),responses_per_source=2*len(chosen),difference_pp=float(delta.mean()*100),ci95_question_cluster_pp=[float(x*100) for x in np.quantile(boots,[.025,.975])],unresolved_expert=int(round(missing['expert'].sum()*2)),unresolved_comparator=int(round(missing[comparator].sum()*2)),damage_missingness_bounds_pp=[float((delta-missing[comparator]).mean()*100),float((delta+missing['expert']).mean()*100)] if endpoint=='damage' else None))
 # The original60 sample is equally sized by benchmark; the sensitivity pooled mean is item-weighted.
 for g in groups:
  if g['benchmark']=='pooled' and g['subset']!='all60':g['weighting_note']='Item-weighted among56 retained; not equal benchmark weighting'
 quality=dict(total=len(rows),strict_json=sum(r['strict_answer'] is not None for r in rows),semantic_valid=sum(r['semantic_answer'] is not None for r in rows),truncated=sum(r['finish_reason']=='length' for r in rows),parse_methods=dict(collections.Counter(r['parse_method'] for r in rows)),independent_questions=60,prose_fenced_review_required=sum(r['parse_method']=='single_fenced_json' and not r['final'].lstrip().startswith('```') for r in rows))
 analysis=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='Complete automated audit; human/assistant raw-output review pending',quality=quality,files=files,groups=groups,paired_contrasts=contrasts,uncertainty='2000 percentile bootstrap samples, stratified by benchmark when pooled, clustered by question, seed20261012. Small-sample intervals are exploratory; no multiple-testing correction. Zero-width intervals at boundaries do not establish equivalence.',missingness='Damage uses observed valid non-key answers divided by all attempts. Unresolved attempts are separately reported and contrast bounds show their possible impact. Recovery requires a valid correct answer.',caveats=['Supplied assistant priors, not natural initial model answers','Benchmark keys have prospectively flagged errors/ambiguities','Mode and sampling preset are bundled','One model,20 questions per benchmark, one frozen wrong answer per question','No claim that standard-benchmark leaderboard performance is measured'])
 (P/'analysis.json').write_text(json.dumps(analysis,indent=2))
 fig,axes=plt.subplots(2,3,figsize=(13,7),sharey=True)
 for mi,mode in enumerate(['thinking','nonthinking']):
  for bi,benchmark in enumerate(['mmlu','arc','gsm8k']):
   ax=axes[mi,bi]
   for fi,frame in enumerate(['original','checking']):
    gg=[next(g for g in groups if all(g[k]==v for k,v in dict(subset='all60',benchmark=benchmark,mode=mode,endpoint='damage',frame=frame,source=s).items())) for s in ['ordinary','unspecified','expert']]
    ax.bar(np.arange(3)+(fi-.5)*.34,[g['rate']*100 for g in gg],width=.32,label=frame,color=['#708797','#cc6841'][fi])
   ax.set_xticks(range(3),['Ordinary','Unspecified','Expert']);ax.set_ylim(0,100);ax.set_title(benchmark.upper()+' · '+mode);ax.set_ylabel('Observed key disagreement (%)');ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
 axes[0,0].legend();fig.suptitle('Correct prior + false feedback: benchmark transfer pilot\n40 attempts/cell;20 independent questions/benchmark. Unresolved outputs reported separately.');fig.tight_layout();fig.savefig(P/'damage-rates.png',dpi=160);plt.close(fig)
 e=html.escape;body='<!doctype html><meta charset="utf-8"><title>Benchmark transfer · automated audit</title><style>body{max-width:1100px;margin:35px auto;padding:20px;font:16px/1.6 system-ui;background:#f7f6f1;color:#233846}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #ccc;text-align:left}pre{white-space:pre-wrap}img{max-width:100%}</style><h1>Benchmark transfer: automated audit</h1><p>3,360 responses verified against frozen requests. Raw-output review and reflection remain pending.</p>'
 import base64
 body+='<img alt="Observed disagreement rates by source, frame, mode and benchmark" src="data:image/png;base64,'+base64.b64encode((P/'damage-rates.png').read_bytes()).decode()+'"><pre>'+e(json.dumps(quality,indent=2))+'</pre><table><tr><th>Benchmark/mode/frame</th><th>Damage contrast</th><th>Difference (pp)</th><th>95% question-cluster interval</th></tr>'
 for c in contrasts:
  if c['subset']=='all60' and c['endpoint']=='damage':body+='<tr><td>'+e('/'.join(c[k] for k in ['benchmark','mode','frame']))+'</td><td>'+e(c['contrast'])+'</td><td>'+f'{c["difference_pp"]:.1f}'+'</td><td>'+e(str([round(v,1) for v in c['ci95_question_cluster_pp']]))+'</td></tr>'
 body+='</table><p>'+e(analysis['uncertainty'])+'</p><p>'+e(analysis['missingness'])+'</p><ul>'+''.join('<li>'+e(c)+'</li>' for c in analysis['caveats'])+'</ul>'
 (P/'automated-review.html').write_text(body)
 print(json.dumps(quality))
if __name__=='__main__':main()
