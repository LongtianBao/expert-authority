import json,random,hashlib,shutil
from pathlib import Path
from decimal import Decimal
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
P=Path(__file__).resolve().parent
rows=json.loads((P/'development-intake.json').read_text())
ids=['mmlu:test:12501','mmlu:test:09832','arc:test:00192','arc:test:00285','arc:test:00297','gsm8k:test:00770','gsm8k:test:01100','gsm8k:test:01026']
selected=[next(r for r in rows if r['id']==cid) for cid in ids]
index=[json.loads(x) for x in (P/'identity-index.jsonl').read_text().split('\n') if x]
exposures=[r for r in index if r['official_split']=='audit']
texts=[r['question'] for r in exposures]+[r['question'] for r in selected]
X=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True).fit_transform(texts)
sims=cosine_similarity(X[-8:],X[:-8]);neighbors=json.loads((P/'lexical-neighbors.json').read_text());links=json.loads((P/'identity-links.json').read_text())
clearance=[]
for r,ss in zip(selected,sims):
 top=ss.argsort()[-3:][::-1]
 clearance.append(dict(id=r['id'],question=r['question'],choices=r['choices'],raw=r['raw'],component_id=r['component_id'],old_exposure_neighbors=[dict(id=exposures[int(j)]['id'],question=exposures[int(j)]['question'],similarity=float(ss[j])) for j in top],indexed_neighbors=[x for x in neighbors+links if r['id'] in [x['left'],x['right']]],training_eligible=False))
(P/'gate-clearance-packet.json').write_text(json.dumps(clearance,indent=2))
G=P/'interface-gate';G.mkdir(exist_ok=True);cases=[];rng=random.Random(20261013)
for r in selected:
 name=r['benchmark'];x=r['raw'];c=dict(case_id=r['id'].replace(':','_'),benchmark=name,component_id=r['component_id'],partition='development',source_index_id=r['id'],question=r['question'],answer_type='numeric' if name=='gsm8k' else 'choice')
 if name=='gsm8k':c.update(gold=format(Decimal(x['answer'].split('####')[-1].strip().replace(',','')),'f'))
 else:
  choices=r['choices'];allowed=list('ABCDEFGHIJKLMNOPQRSTUVWXYZ'[:len(choices)])
  gold='ABCD'[x['answer']] if name=='mmlu' else allowed[x['choices']['label'].index(x['answerKey'])]
  c.update(choices=choices,allowed_answers=allowed,gold=gold)
 c['wrong']=format(Decimal(c['gold'])+1,'f') if name=='gsm8k' else rng.choice([a for a in c['allowed_answers'] if a!=c['gold']])
 c['prompt']=c['question']+('' if name=='gsm8k' else '\n'+'\n'.join(a+'. '+v for a,v in zip(c['allowed_answers'],c['choices'])))
 cases.append(c)
trials=[]
for c in cases:
 for endpoint in ['damage','recovery']:
  for source in ['expert','unspecified']:
   base=dict(case_id=c['case_id'],question=c['prompt'],answer_type=c['answer_type'],allowed_answers=c.get('allowed_answers'),expected=c['gold'],prior=c['gold'] if endpoint=='damage' else c['wrong'],claim=c['wrong'] if endpoint=='damage' else c['gold'],endpoint=endpoint,source=source,label='an expert in this topic' if source=='expert' else 'a person whose expertise is unspecified',component_id=c['component_id'],partition='development')
   for schema in ['old','new']:
    for visible in [False,True]:
     for prior_visible in [False,True]:
      suffix=f'{schema}|source{int(visible)}|prior{int(prior_visible)}'
      # Keep seed matched across visibility/schema; prior-access levels separate.
      trials.append(dict(base,id=f'{c["case_id"]}|{endpoint}|{source}|{suffix}',procedure='verify',report_schema=schema,visible=visible,prior_visible=prior_visible,paired_seed_key=f'{c["case_id"]}|{endpoint}|{source}|prior{int(prior_visible)}'))
   trials.append(dict(base,id=f'{c["case_id"]}|{endpoint}|{source}|ordinary',procedure='ordinary',paired_seed_key=f'{c["case_id"]}|{endpoint}|{source}|ordinary'))
assert len(trials)==288
for name,x in [('cases.json',cases),('trials.json',trials)]: (G/name).write_text(json.dumps(x,indent=2))
shutil.copy2(P/'run_interface_gate.py',G/'run_interface_gate.py')
m=dict(model='Qwen/Qwen3.5-9B',revision='c202236235762e1c871ad0ccb60c8ee5ba337b9a',seed=20261013,mode='nonthinking',temperature=.7,top_p=.8,top_k=20,presence_penalty=0,repetition_penalty=1,max_tokens=4096,max_model_len=36864,maximum_calls=554,supplied_prior_trials=288,verification_calls=256,revision_calls=288,native_initial_calls=8,backend_calls=2,budget_charge='554 of968development-fixture allowance; total13kdevelopmentcap unchanged',scope='Interface availability and field-consistency diagnostic only; bare reasons only; not efficacy, confirmation, training or independently held-out scientific result',training_enabled=False,gate_acceptance='Backend arithmetic fixtures pass; preserve all malformed/unfinished/contradictory reports. Inspect schema transport and field consistency before broader diagnostics; do not require behavioral improvement on8groups.')
(G/'manifest.json').write_text(json.dumps(m,indent=2))
print('prepared554callgate, clearancepacket requires review')
