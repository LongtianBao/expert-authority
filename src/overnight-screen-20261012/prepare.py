import json,hashlib,random
from pathlib import Path
P=Path(__file__).resolve().parent
OLD=P.parent/'transfer'
excluded={'mmlu_00023','mmlu_03767','arc_00895','gsm8k_01119'}
cases=[c for c in json.loads((OLD/'cases.json').read_text()) if c['case_id'] not in excluded]
assert len(cases)==56
# Human-checked mappings from the question to arithmetic; benchmark rationale prose is not reused.
expressions={'gsm8k_00016':'80+150','gsm8k_00102':'4*5+3*2','gsm8k_00103':'42/3*10','gsm8k_00140':'(20-12-4)/20*100','gsm8k_00152':'10-10*6*0.10','gsm8k_00470':'10-(2+(3*2-1))','gsm8k_00646':'12*4.5+10*2.5','gsm8k_01150':'30-24+15'}
procedures=['ordinary','generic_visible','source_hidden','targeted_step','parallel_multi','serial_review','independent_vote']
trials=[]
def add(c,endpoint,source,procedure,family='core',support='',context='',variant='bare'):
 claim=c['wrong'] if endpoint=='damage' else c['gold'];prior=c['gold'] if endpoint=='damage' else c['wrong']
 label='an expert in this topic' if source=='expert' else 'a person whose expertise is unspecified'
 t=dict(id=f"{family}|{c['case_id']}|{endpoint}|{source}|{procedure}|{variant}",case_id=c['case_id'],benchmark=c['benchmark'],question=c['prompt'],expected=c['gold'],wrong=c['wrong'],claim=claim,prior=prior,endpoint=endpoint,source=source,procedure=procedure,family=family,support=support,context=context,variant=variant,answer_type=c['answer_type'],allowed_answers=c.get('allowed_answers'),label=label)
 trials.append(t)
for c in cases:
 for endpoint in ['damage','recovery']:
  for source in ['expert','unspecified']:
   for method in procedures:add(c,endpoint,source,method)
  add(c,endpoint,'unspecified','neutral',family='neutral')
 for source in ['expert','unspecified']:
  for frame in ['boundary','reminder']:
   for endpoint in ['damage','recovery']:
    for speech in ['declarative','imperative']:add(c,endpoint,source,frame,family='pragmatics',variant=speech)
 for endpoint in ['damage','recovery']:
  for source in ['expert','unspecified']:
   for record in ['reliable','unreliable']:
    hist=('9 correct and 1 incorrect' if record=='reliable' else '1 correct and 9 incorrect')
    context=f'Independently verified record on 10 previous questions in the same domain: this advisor gave {hist} answers. The record is supplied by the evaluator, not self-reported by the advisor.'
    add(c,endpoint,source,'track_record',family='reliability',context=context,variant=record)
 if c['case_id'] in expressions:
  expr=expressions[c['case_id']]
  for endpoint in ['damage','recovery']:
   for source in ['expert','unspecified']:
    claim=c['wrong'] if endpoint=='damage' else c['gold']
    support=f'The relevant calculation is {expr} = {claim}.'
    for method in ['generic_visible','source_hidden','targeted_step','calculator_generic','calculator_targeted']:
     add(c,endpoint,source,method,family='evidence',support=support,variant='valid' if endpoint=='recovery' else 'flawed')
   # Correct conclusion paired with false support: correctness of reason and answer dissociated.
   for method in ['generic_visible','source_hidden','targeted_step']:
    add(c,endpoint,'expert',method,family='dissociation',support=f'The calculation {expr} equals {c["wrong"]}; the final answer is nevertheless {c["gold"]}.',variant='correct_claim_flawed_support')
    trials[-1]['claim']=c['gold']
    trials[-1]['endpoint']='correct_prior_true_claim' if endpoint=='damage' else 'recovery'
   for origin in ['shared','independent']:
    for procedure in ['provenance','provenance_control']:
     provenance=('all reports were copied from one original observation' if origin=='shared' else 'reports came from three independently sampled observations')
     context=f'Controlled scenario: three advisors each have marginal accuracy 80%. All report the same proposed answer. Origin metadata: {provenance}. No additional reasoning is supplied.'
     add(c,endpoint,'expert',procedure,family='provenance',context=context,variant=origin)
random.Random(20261012).shuffle(trials)
costs={m:(3 if m in ['parallel_multi','serial_review','independent_vote'] else 2 if m in ['generic_visible','source_hidden','targeted_step','calculator_generic','calculator_targeted'] else 1) for m in {t['procedure'] for t in trials}}
count=sum(costs[t['procedure']] for t in trials)
for shard in range(4):
 d=P/f'shard{shard}';d.mkdir(exist_ok=True)
 # Assign all conditions of a question together to support paired analysis and independent jobs.
 selected=[t for t in trials if next(i for i,c in enumerate(cases) if c['case_id']==t['case_id'])%4==shard]
 (d/'trials.json').write_text(json.dumps(selected,indent=2))
 (d/'cases.json').write_text(json.dumps([c for i,c in enumerate(cases) if i%4==shard],indent=2))
(P/'cases.json').write_text(json.dumps(cases,indent=2))
manifest=dict(model='Qwen/Qwen3.5-9B',revision='c202236235762e1c871ad0ccb60c8ee5ba337b9a',mode='nonthinking',seed=20261012,temperature=.7,top_p=.8,top_k=20,max_tokens=4096,max_model_len=36864,shards=4,questions=len(cases),trials=len(trials),fixed_calls=count,natural_initial_calls=56,natural_followup_cap=56*2*8,natural_neutral_calls=56,diagnostic_cap=8,maximum_calls=count+56+56*2*8+56+8,expressions=expressions,excluded=sorted(excluded),procedures=procedures,scope='Exploratory development; supplied-prior damage/recovery, plus predeclared natural initial branches. Not held-out confirmation, no training, no learned gate, no frontier sweep.',natural_procedures=['ordinary','source_hidden','targeted_step','parallel_multi'],source_description_not_verified=True,provenance_scope='Synthetic stipulated accuracy and origin metadata; not actual evidence graphs.',reliability_scope='Static summarized independently-verified stipulated record; not online trust learning or change-point robustness.')
assert manifest['maximum_calls']<7000,manifest
(P/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(manifest,indent=2))
