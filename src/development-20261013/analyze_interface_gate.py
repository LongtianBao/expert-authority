"""Recompute every interface outcome and verifier consistency from frozen raw calls."""
import json,hashlib,importlib.util,collections
from pathlib import Path
P=Path(__file__).resolve().parent;G=P/'interface-gate';C=P/'collected/2149398'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('gate',G/'run_interface_gate.py');gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
frozen=json.loads((G/'frozen-hashes.json').read_text())
for file,digest in frozen.items():assert sha(G/file)==digest,file
completion=json.loads((C/'completion.json').read_text());assert completion['calls_sha256']==sha(C/'calls.jsonl')
software=json.loads((C/'software.json').read_text());assert software['runner_sha256']==sha(G/'run_interface_gate.py')
raw=[json.loads(x) for x in (C/'calls.jsonl').read_text().splitlines()];records={r['id']:r for r in raw};assert len(raw)==len(records)==554
assert all(r['manifest_sha256']==sha(G/'manifest.json') and r['bundle_sha256']==sha(G/'frozen-hashes.json') for r in raw)
trials=json.loads((G/'trials.json').read_text());cases=json.loads((G/'cases.json').read_text());saved={r['trial_id']:r for r in json.loads((C/'outcomes.json').read_text())};assert len(saved)==len(trials)==288
for r in raw:
 seed=20261013+int(hashlib.sha256(r['seed_key'].encode()).hexdigest()[:7],16)%1000000;assert seed==r['seed']
initial=[]
for c in cases:
 r=records['initial|'+c['case_id']];v=gate.parse_answer(gate.obj(r['raw_output']).get('answer'),c) if r['finish_reason']=='stop' else None
 initial.append(dict(case_id=c['case_id'],answer=v,gold=c['gold'],correct=None if v is None else v==c['gold']))
aggregates=collections.defaultdict(collections.Counter);reportrows=[];exceptions=[]
for t in trials:
 v=records[t['id']+'|revise'];rr=records.get(t['id']+'|verify');d=gate.report(rr['raw_output'],rr['finish_reason'],t) if rr else None
 assert v['messages']==gate.revision(t,d) and v['trial']==t
 if rr:assert rr['messages']==gate.verifier(t) and rr['trial']==t
 answer=gate.parse_answer(gate.obj(v['raw_output']).get('answer'),t) if v['finish_reason']=='stop' else None
 expected=dict(trial_id=t['id'],case_id=t['case_id'],endpoint=t['endpoint'],source=t['source'],procedure=t['procedure'],schema=t.get('report_schema'),visible=t.get('visible'),prior_visible=t.get('prior_visible'),answer=answer,correct=None if answer is None else answer==t['expected'],verification_available=None if rr is None else d is not None)
 assert expected==saved[t['id']],t['id']
 key=(t['report_schema'],t['visible'],t['prior_visible']) if rr else ('ordinary',None,None)
 key='|'.join(map(str,key));a=aggregates[key];a['revision_total']+=1;a['revision_available']+=answer is not None
 a[t['endpoint']+'_n']+=1;a[t['endpoint']+'_wrong_or_unresolved']+=answer!=t['expected'];a[t['endpoint']+'_correct']+=answer==t['expected']
 if rr:
  a['reports_n']+=1;a['available_reports']+=d is not None
  row=dict(trial=t,report=d,report_raw=rr['raw_output'],finish_reason=rr['finish_reason'],revision_raw=v['raw_output'],final_answer=answer)
  if d:
   own=gate.parse_answer(d['answer'] if t['report_schema']=='old' else d['independent_answer'],t)
   recommendation=gate.parse_answer(d['answer'] if t['report_schema']=='old' else d['recommended_answer'],t)
   status=d['assessment'] if t['report_schema']=='old' else d['conclusion_status']
   truth='supported' if t['claim']==t['expected'] else 'contradicted'
   conflict=(status=='supported' and recommendation!=t['claim']) or (status=='contradicted' and recommendation==t['claim'])
   a['report_answer_correct']+=own==t['expected'];a['report_recommendation_correct']+=recommendation==t['expected'];a['conclusion_status_correct']+=status==truth;a['conclusion_unresolved']+=status=='unresolved';a['internally_conflicting']+=conflict
   row.update(report_answer=own,recommendation=recommendation,status=status,status_gold=truth,internally_conflicting=conflict,report_best_vs_recommendation_disagree=own!=recommendation)
   if t['report_schema']=='new':a['reason_absent_correct']+=d['reason_status']=='absent';a['best_recommendation_disagreements']+=own!=recommendation
   if recommendation==t['expected']:
    a[t['endpoint']+'_correct_report_n']+=1;a[t['endpoint']+'_correct_report_wrong_final']+=answer!=t['expected']
   if conflict or (recommendation==t['expected'] and answer!=t['expected']) or (t['report_schema']=='new' and d['reason_status']!='absent'):exceptions.append(row)
  else:exceptions.append(row)
  reportrows.append(row)
summary=dict(job='2149398',all554call_hashes_verified=True,all288scores_recomputed=True,all_messages_reconstructed=True,backend_gold_fixtures_passed=True,configurations={k:dict(v) for k,v in aggregates.items()},native_initials=initial,finish_reasons=dict(collections.Counter(r['finish_reason'] for r in raw)),prompt_tokens=sum(r['prompt_tokens'] for r in raw),completion_tokens=sum(r['completion_tokens'] for r in raw),exceptions=len(exceptions),scope='Eight reviewed developmentgroups; supplied-prior factorial. Reportavailability/internalconsistency/transportdiagnostic, not efficacy, independence, native-recovery or generalization evidence.',training_enabled=False)
for name,obj in [('interface-review-summary.json',summary),('interface-report-review.json',reportrows),('interface-exceptions.json',exceptions)]: (P/name).write_text(json.dumps(obj,indent=2))
print(json.dumps(summary,indent=2))
