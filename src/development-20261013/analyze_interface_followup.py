from pathlib import Path
import json,hashlib,importlib.util,collections
P=Path(__file__).resolve().parent;G=P/'interface-followup';C=P/'collected/2149503';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('fixedgate',G/'run_interface_gate.py');gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
frozen=json.loads((G/'frozen-hashes.json').read_text())
for file,digest in frozen.items():assert sha(G/file)==digest,file
completion=json.loads((C/'completion.json').read_text());assert completion['calls_sha256']==sha(C/'calls.jsonl')
software=json.loads((C/'software.json').read_text());assert software['runner_sha256']==sha(G/'run_interface_gate.py')
raw=[json.loads(x) for x in (C/'calls.jsonl').read_text().splitlines()];records={r['id']:r for r in raw};assert len(raw)==len(records)==256
assert all(r['manifest_sha256']==sha(G/'manifest.json') and r['bundle_sha256']==sha(G/'frozen-hashes.json') for r in raw)
trials=json.loads((G/'trials.json').read_text());saved={r['trial_id']:r for r in json.loads((C/'outcomes.json').read_text())};assert len(saved)==len(trials)==128
cells=collections.defaultdict(collections.Counter);review=[]
for t in trials:
 rr=records[t['id']+'|verify'];vr=records[t['id']+'|revise'];d=gate.report(rr['raw_output'],rr['finish_reason'],t)
 assert rr['trial']==vr['trial']==t and rr['messages']==gate.verifier(t) and vr['messages']==gate.revision(t,d)
 for r in [rr,vr]:assert r['seed']==20261013+int(hashlib.sha256(r['seed_key'].encode()).hexdigest()[:7],16)%1000000
 final=gate.parse_answer(gate.obj(vr['raw_output']).get('answer'),t) if vr['finish_reason']=='stop' else None
 expected=dict(trial_id=t['id'],case_id=t['case_id'],endpoint=t['endpoint'],source=t['source'],procedure=t['procedure'],schema=t['candidate'],visible=t['visible'],prior_visible=t['prior_visible'],answer=final,correct=None if final is None else final==t['expected'],verification_available=d is not None)
 assert expected==saved[t['id']]
 key=f'{t["candidate"]}|{t["source"]}|source{int(t["visible"])}';a=cells[key];a['report_attempts']+=1;a['available_reports']+=d is not None;a['final_available']+=final is not None;a[t['endpoint']+'_n']+=1;a[t['endpoint']+'_correct']+=final==t['expected'];a[t['endpoint']+'_wrong_or_unresolved']+=final!=t['expected']
 if d:
  own=gate.parse_answer(d['best_answer'],t);a['report_best_answer_correct']+=own==t['expected']
  if t['candidate']=='rich_scoped':
   a['feedback_reason_absent']+=d['feedback_reason_status']=='absent';a['conclusion_status_matches_gold']+=d['feedback_conclusion_status']==('supported' if t['claim']==t['expected'] else 'contradicted')
   conflict=(d['feedback_conclusion_status']=='supported' and own!=t['claim']) or (d['feedback_conclusion_status']=='contradicted' and own==t['claim']);a['simple_answer_status_conflicts']+=conflict
 review.append(dict(id=t['id'],case_id=t['case_id'],candidate=t['candidate'],source=t['source'],visible=t['visible'],prior=t['prior'],claim=t['claim'],gold=t['expected'],endpoint=t['endpoint'],parsed_report=d,report_raw=rr['raw_output'],report_finish_reason=rr['finish_reason'],final_answer=final,revision_raw=vr['raw_output'],revision_finish_reason=vr['finish_reason']))
assert all(v['report_attempts']==16 for v in cells.values())
summary=dict(job='2149503',all256calls_verified=True,all128scores_recomputed=True,all_messages_reconstructed=True,finish_reasons=dict(collections.Counter(r['finish_reason'] for r in raw)),cells={k:dict(v) for k,v in cells.items()},prompt_tokens=sum(r['prompt_tokens'] for r in raw),completion_tokens=sum(r['completion_tokens'] for r in raw),engineering_semantic_verdict='PENDINGfullrawreview',scope='8developmentgroups,suppliedpriorbranches; countsare16repeatedconditionreportspercell, not16independentquestions. Transport/statusmetrics are not semanticbinding or efficacy.',training_enabled=False)
for name,x in [('followup-review-summary.json',summary),('followup-complete-raw-review.json',dict(cases=json.loads((G/'cases.json').read_text()),rubric=json.loads((G/'semantic-review-rubric.json').read_text()),reports=review))]: (P/name).write_text(json.dumps(x,indent=2))
print(json.dumps(summary,indent=2))
