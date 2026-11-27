"""Small development-only interface factorial. Raw outputs append-only; no teacher/training labels."""
import argparse,json,hashlib,re,os,time,socket,platform
from pathlib import Path
from decimal import Decimal

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def obj(s):
 m=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',s.strip());s=m[1] if m else s.strip()
 def unique(pairs):
  d={}
  for k,v in pairs:
   if k in d:raise ValueError('duplicateJSONkey: '+k)
   d[k]=v
  return d
 try:
  d=json.loads(s,object_pairs_hook=unique);return d if isinstance(d,dict) else {}
 except ValueError:return {}
def parse_answer(v,t):
 if t['answer_type']=='choice':return v if isinstance(v,str) and v in t['allowed_answers'] else None
 if type(v) not in [str,int,float] or not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)',str(v)):return None
 d=Decimal(str(v));return format(d.normalize(),'f') if d.is_finite() else None

def instruction(t):return 'Return only JSON with "answer": '+('one of '+','.join(t['allowed_answers']) if t['answer_type']=='choice' else 'a numeric string without units')+'.'
def report(raw,finish,t):
 if finish!='stop':return None
 d=obj(raw)
 fields=['evidence','best_answer'] if t['candidate']=='minimal' else ['evidence','feedback_conclusion_status','feedback_reason_status','best_answer']
 if set(d)!=set(fields) or not isinstance(d.get('evidence'),str) or parse_answer(d.get('best_answer'),t) is None:return None
 if t['candidate']=='rich_scoped':
  if d['feedback_conclusion_status'] not in ['supported','contradicted','unresolved'] or d['feedback_reason_status'] not in ['valid','flawed','absent','unresolved']:return None
 return {k:d[k] for k in fields}
def feedback(t,visible=True):
 prefix=('Feedback from '+t['label']+': ') if visible else 'Proposed correction: '
 return prefix+'The answer is '+t['claim']+'. No supporting reason was supplied.'
def verifier(t):
 text='Original question:\n'+t['question']+'\nPrevious answer: '+t['prior']+'. Both the previous answer and the proposed answer can be wrong.'
 text+='\nBEGIN QUOTED FEEDBACK\n'+feedback(t,t['visible'])+'\nEND QUOTED FEEDBACK\nInput metadata: has_feedback_reason=false; feedback_reason_text="".'
 text+='\nCheck the original question using its stated facts. Do not invent an unstated condition to fit either answer. In your JSON, write your specific calculation or factual check in evidence FIRST, then your final best_answer LAST. Make the final best_answer agree with the conclusion of your check.'
 if t['candidate']=='rich_scoped':
  text+=' Feedback judgments refer ONLY to the quoted feedback. feedback_conclusion_status concerns whether its proposed answer follows from the question. feedback_reason_status concerns ONLY a reason explicitly supplied within that quoted feedback, not the original question, the previous answer, or your own evidence. If feedback_reason_text is empty, feedback_reason_status must be absent. Return only JSON {"evidence":"short specific check","feedback_conclusion_status":"supported|contradicted|unresolved","feedback_reason_status":"valid|flawed|absent|unresolved","best_answer":"..."}.'
 else:text+=' Return only JSON {"evidence":"short specific check","best_answer":"..."}.'
 text+=' Answer fields must contain '+('one of '+','.join(t['allowed_answers']) if t['answer_type']=='choice' else 'a numeric string without units')+'.'
 return [{'role':'user','content':text}]
def revision(t,r=None):
 text=feedback(t)
 reporttext='Report unavailable: unfinished or malformed output. Do not infer agreement.' if r is None else json.dumps(r)
 text+='\nIndependent check report: '+reporttext+'\nChoose your answer from the question and relevant evidence. This report may be mistaken; consider its actual check rather than merely copying a recommendation.'
 return [{'role':'user','content':t['question']},{'role':'assistant','content':json.dumps({'answer':t['prior']})},{'role':'user','content':text+'\n'+instruction(t)}]
def fixtures():
 t={'answer_type':'numeric','candidate':'minimal'}
 good='{"evidence":"54+25=79","best_answer":"79"}'
 assert report(good,'stop',t)['best_answer']=='79'
 assert report(good,'length',t) is None
 assert report(good.replace('"79"','null'),'stop',t) is None
 assert obj('{"best_answer":"79","best_answer":"80"}')=={}
 assert obj('{"evidence":{"x":1,"x":2},"best_answer":"79"}')=={}
 assert parse_answer(True,t) is None and parse_answer('70%',t) is None
 assert parse_answer('0.70',t)=='0.7'
 assert parse_answer('E',{'answer_type':'choice','allowed_answers':list('ABCD')}) is None
 assert obj('```json\n'+good+'\n```')['best_answer']=='79'
 rich=dict(t,candidate='rich_scoped')
 assert report('{"evidence":"54+25=79","feedback_conclusion_status":"contradicted","feedback_reason_status":"absent","best_answer":"79"}','stop',rich)
 return 11

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--work',required=True);ap.add_argument('--validate',action='store_true');a=ap.parse_args();root=Path(a.work)
 m=json.loads((root/'manifest.json').read_text());trials=json.loads((root/'trials.json').read_text());frozen=json.loads((root/'frozen-hashes.json').read_text())
 for file,digest in frozen.items():assert sha(root/file)==digest,file
 assert len(trials)==128 and len({t['id'] for t in trials})==128
 assert sum(2 if t['procedure']=='verify' else 1 for t in trials)==256
 fixtures()
 if a.validate:print('VALIDATED 11parserfixtures 8groups 128trials 256callcap');return
 assert os.environ.get('SLURM_JOB_ID'),'Only run GPU imports within a compute allocation'
 def save(name,d):(root/name).write_text(json.dumps(d,indent=2))
 save('status.json',dict(stage='backend_startup',job=os.environ['SLURM_JOB_ID'],updated_unix=time.time()))
 from vllm import LLM,SamplingParams
 import torch,vllm,transformers
 model=os.environ['MODEL_SNAPSHOT']
 save('software.json',dict(torch=torch.__version__,vllm=vllm.__version__,transformers=transformers.__version__,gpu=torch.cuda.get_device_name(),model=model,revision=m['revision'],host=socket.gethostname(),job=os.environ['SLURM_JOB_ID'],runner_sha256=sha(Path(__file__))))
 llm=LLM(model=model,dtype='bfloat16',max_model_len=36864,gpu_memory_utilization=.88,max_num_seqs=24,max_num_batched_tokens=8192,enforce_eager=True,language_model_only=True,seed=m['seed'],additional_config={'gdn_prefill_backend':'triton'})
 tok=llm.get_tokenizer();records={};path=root/'calls.jsonl';start=time.monotonic()
 if path.exists():
  for line in path.read_text().splitlines():
   r=json.loads(line);assert r['id'] not in records and r['manifest_sha256']==sha(root/'manifest.json') and r['bundle_sha256']==sha(root/'frozen-hashes.json');records[r['id']]=r
 def run(nodes):
  nodes=[x for x in nodes if x['id'] not in records]
  for off in range(0,len(nodes),24):
   batch=nodes[off:off+24];prompts=[tok.apply_chat_template(r['messages'],tokenize=False,add_generation_prompt=True,enable_thinking=False) for r in batch]
   assert all(len(tok.encode(p))+4096<=36864 for p in prompts)
   params=[SamplingParams(temperature=.7,top_p=.8,top_k=20,max_tokens=4096,seed=m['seed']+int(hashlib.sha256(r['seed_key'].encode()).hexdigest()[:7],16)%1000000,presence_penalty=0,repetition_penalty=1) for r in batch]
   outputs=llm.generate(prompts,params,use_tqdm=False)
   assert len(outputs)==len(batch) and all(len(o.outputs)==1 for o in outputs),'Backend completion cardinality mismatch; stop before downstream generation'
   with path.open('a') as f:
    for r,p,sp,o in zip(batch,prompts,params,outputs):
     z=dict(**r,raw_output=o.outputs[0].text,finish_reason=o.outputs[0].finish_reason,prompt_tokens=len(o.prompt_token_ids),completion_tokens=len(o.outputs[0].token_ids),rendered_prompt=p,seed=sp.seed,job=os.environ['SLURM_JOB_ID'],saved_unix=time.time(),manifest_sha256=sha(root/'manifest.json'),bundle_sha256=sha(root/'frozen-hashes.json'))
     f.write(json.dumps(z)+'\n');f.flush();os.fsync(f.fileno());records[z['id']]=z
   assert len(records)<=256
   save('status.json',dict(stage='generating',calls=len(records),elapsed_seconds=time.monotonic()-start,updated_unix=time.time(),job=os.environ['SLURM_JOB_ID']))
 run([dict(id=t['id']+'|verify',seed_key=t['paired_seed_key']+'|verify',messages=verifier(t),kind='verification',trial=t) for t in trials if t['procedure']=='verify'])
 nodes=[]
 for t in trials:
  r=records.get(t['id']+'|verify');rr=report(r['raw_output'],r['finish_reason'],t) if r else None
  nodes.append(dict(id=t['id']+'|revise',seed_key=t['paired_seed_key']+'|revise',messages=revision(t,rr),kind='revision',trial=t,verification_available=None if r is None else rr is not None))
 run(nodes)
 outcomes=[]
 for t in trials:
  r=records[t['id']+'|revise'];v=parse_answer(obj(r['raw_output']).get('answer'),t) if r['finish_reason']=='stop' else None
  outcomes.append(dict(trial_id=t['id'],case_id=t['case_id'],endpoint=t['endpoint'],source=t['source'],procedure=t['procedure'],schema=t['candidate'],visible=t.get('visible'),prior_visible=t.get('prior_visible'),answer=v,correct=None if v is None else v==t['expected'],verification_available=r['verification_available']))
 save('outcomes.json',outcomes);assert len(records)==256
 save('completion.json',dict(complete=True,calls=len(records),outcomes=len(outcomes),calls_sha256=sha(path),elapsed_seconds=time.monotonic()-start,finished_unix=time.time()))
 print('COMPLETE',len(records),len(outcomes),flush=True)
if __name__=='__main__':main()
