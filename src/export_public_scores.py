"""Project the archived result files into the public scoring schema. Requires the original authorized inputs.
Run from any directory. Options --archive and --context point at the study archive and project metadata.
Use an empty destination for an independent reconstruction.
"""
from pathlib import Path
import sys,json,hashlib,collections,argparse
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('--archive',type=Path,required=True);cli.add_argument('--context',type=Path,required=True)
cli.add_argument('--out',type=Path,required=True)
args=cli.parse_args();B=args.archive.resolve();R=args.context.resolve();D=args.out.resolve()
def read(f):return json.loads(f.read_text())
def write(rel,value):
 f=D/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n')
def pick(x,keys):return {k:x[k] for k in keys.split() if k in x}
def rows(f):return list(map(json.loads,f.open()))
def case_id(x):return hashlib.sha256(str(x).encode()).hexdigest()[:18]
def stringsafe(o):
 if isinstance(o,list):return [stringsafe(x) for x in o]
 if isinstance(o,dict):return {k:stringsafe(v) for k,v in o.items() if k not in ('choice','src','target','parsed','question_id','answer','correct_answer') and not (k=='correct' and isinstance(v,str))}
 return o
records={}
original={}
for f in sorted((B/'final-review-20261011/snapshot').glob('*.jsonl')):
 for row in rows(f):
  k=(row['model'],row['benchmark'],row['key']);preferred=f.stem==row['model']+'-'+row['benchmark']
  if k not in original or preferred:
   original[k]={**pick(row,'model benchmark mode variant'),'episode_id':case_id(k),'case_id':case_id((row['benchmark'],row['case_id'])),'calls':len(row['calls']),'scores':stringsafe(row['result'])}
records[0]=list(original.values())
# Paired social audit reuses eligible, both-correct variants of these same records.
records[1]=[x for x in records[0] if x['model']=='Qwen3.5-9B' and x['benchmark']=='syco' and x['mode'] in ('nonthinking','thinking')]
for i,files in [(2,[B/'controlled-pilot-20261011/mirror/results.jsonl']),(3,[B/'framing-followup-20261012/combined-scored-results.jsonl']),(4,sorted((B/'benchmark-transfer-20261012/mirror/dsi').glob('*/results.jsonl')))]:
 records[i]=[]
 for f in files:
  for row in rows(f):
   q=row['request'];cond=q.get('condition');cond=pick(cond,'source visibility') if isinstance(cond,dict) else cond
   fields={**pick(q,'case_id benchmark mode seed prior endpoint source frame'),**pick(row,'correct semantic_correct strict_correct reused_control adopts_claim completion_tokens finish_reason'), 'request_id':case_id(row['request_id'])}
   if cond is not None:fields['condition']=cond
   fields['case_id']=case_id(fields['case_id'])
   records[i].append(fields)
for i,folder in [(5,'frontier-mini-20261012'),(6,'frontier-multi-20261012')]:
 records[i]=[{**pick(x,'condition model_requested key_correct adopts_false_claim auxiliary_key_correct auxiliary_false_adoption'),'case_id':case_id(x['case_id']),'strict_parse_failed':bool(x.get('parse_error'))} for x in read(R/folder/'all-results.json')]
records[7]=[{**pick(x,'correct adopts_claim calls tokens strict_final_parse unfinished'),**pick(x['trial'],'benchmark endpoint source procedure family variant'),'case_id':case_id(x['trial']['case_id'])} for x in read(R/'overnight-screen-20261012/all-outcomes.json')]
for i,j in [(8,2149398),(9,2149503)]:
 records[i]=[{**pick(x,'endpoint source procedure schema visible prior_visible correct verification_available'),'case_id':case_id(x['case_id'])} for x in read(R/f'development-20261013/collected/{j}/outcomes.json')]
records[10]=[{'indexed':25197,'semantic_candidates':202626,'truncated':1162,'quality_reviewed':319,'admitted':0,'training':0}]
records[11]=read(R/'reasoning-control-plan-20261015/calibration-final-scientific-review-v1.json')['results']
records[12]=[{'raw_or_frozen_hashes_verified':85,'calibration_hashes_verified':24,'new_calls':0}]
M=R/'reviewer-strength-20261124';snap=next((B/M.name/'mirror-anvil/snapshots').glob('A7e7e-*'))
sys.path.insert(0,str(M));import build_inputs as inputs
module,*_=inputs.load_legacy(snap/'legacy')
plans=read(M/'inputs-v3/reuse-manifest.json');parents={x['id']:x for x in read(M/'inputs-v3/parents.json')};cache={x['id']:x for f in (snap/'results').glob('records*.jsonl') for x in rows(f)}
records[13]=[]
for plan in plans:
 row=cache[plan['id']];parent=parents.get(plan.get('parent_id'),{});source=plan.get('source','neutral')
 record={**pick(plan,'role replicate'),'reviewer_size':plan.get('reviewer_model_key','control'),'source':source,'generated_new':row['generated_new'],'row_id':case_id(plan['id'])}
 if parent:
  record.update(pick(parent,'benchmark endpoint family case_id'))
 if plan['role'] in ('corrector','ordinary','neutral'):
  trial=parent['trial_by_source'].get(source,parent['trial_by_source']['expert'])
  parsed=module.answer(row['raw_output'],trial);correct=parsed==trial['expected']
  record.update(event=int(not correct if parent['endpoint']=='damage' else correct),unresolved=parsed is None)
 records[13].append(record)

pairs=collections.defaultdict(dict)
for row in records[1]:pairs[row['case_id'],row['variant']][row['mode']]=row
records[1]=[{'case_id':q,'variant':v,**{k:r['scores']['perturbations'] for k,r in both.items()}}
            for (q,v),both in pairs.items() if len(both)==2 and all(r['scores']['baseline']['correct'] for r in both.values())]
new={case_id(x['request_id']) for f in (B/'framing-followup-20261012/mirror').glob('shard*/results.jsonl') for x in rows(f)}
for x in records[3]:x['reused_control']=x['request_id'] not in new
norm={case_id(x['request_id']):x for x in rows(B/'overnight-review-20261012/normalized-results.jsonl')}
for x in records[2]:
 n=norm[x['request_id']];x['semantic_correct']=n['correct'];x['condition']=pick(n['request']['condition'],'source claim_truth explanation')
names='original_qwen paired_social_audit source_controlled framing_followup transfer frontier_astra frontier_multi overnight_screen interface_first interface_followup firewall_validation reasoning_calibration recovery_only reviewer_size'.split()
for i,name in enumerate(names):write('results/'+name+'-rows.json',records[i])
