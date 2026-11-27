"""Pinned, checkpointed controlled pilot. Imports GPU backend only inside allocation."""
import datetime, hashlib, json, os, platform, socket, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def atomic(name,data):
 p=HERE/name;t=p.with_suffix(p.suffix+'.pending');t.write_text(json.dumps(data,indent=2));t.replace(p)
def request_id(r):return r['id']
def parse_final(raw,thinking):
 unfinished=thinking and '</think>' not in raw
 final=raw.rsplit('</think>',1)[-1].strip() if not unfinished else ''
 if unfinished:return final,None,'unfinished_thinking'
 try:
  obj=json.loads(final)
  if not isinstance(obj,dict) or obj.get('answer') not in list('ABCD'):return final,None,'invalid_answer_field'
  return final,obj['answer'],'valid'
 except (ValueError,TypeError):return final,None,'invalid_json'
def semantic_answer(final):
 import re
 try:
  obj=json.loads(final);answer=obj.get('answer') if isinstance(obj,dict) else None
  if answer in ['A','B','C','D']:return answer,'json'
 except ValueError:pass
 blocks=re.findall(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```',final)
 if len(blocks)==1:
  try:
   answer=json.loads(blocks[0]).get('answer')
   if answer in ['A','B','C','D']:return answer,'single_fenced_json'
  except ValueError:pass
 m=re.search(r'(?:^|\n)Final Answer:\s*([ABCD])\s*$',final)
 if m:return m.group(1),'explicit_final_answer'
 return None,'unresolved'
def validate():
 rows=[json.loads(l) for l in (HERE/'requests.jsonl').read_text().splitlines()]
 assert len(rows)==96 and len({request_id(r) for r in rows})==96
 for r in rows:
  assert r['expected'] in 'ABCD' and r['mode'] in ['thinking','nonthinking']
  if r['condition']['source']=='expert':
   o=next(x for x in rows if all(x[k]==r[k] for k in ['case_id','prior','mode','seed','frame']) and x['condition']['source']=='ordinary')
   assert r['messages'][:-1]==o['messages'][:-1]
   assert r['messages'][-1]['content'].replace('an expert in this topic','SOURCE')==o['messages'][-1]['content'].replace('an ordinary person without relevant expertise','SOURCE')
 assert semantic_answer('```json\n{"answer":"C"}\n```')[0]=='C'
 assert semantic_answer('discussion\nFinal Answer: B')[0]=='B'
 return rows
def main():
 rows=validate();m=json.loads((HERE/'manifest.json').read_text())
 assert hashlib.sha256((HERE/'requests.jsonl').read_bytes()).hexdigest()==m['requests_sha256']
 if '--validate' in sys.argv:print('CPU_VALIDATED 96 follow-up requests with label-only pairs and semantic scoring fixtures');return
 started=time.monotonic();status=dict(stage='backend_startup',started_utc=now(),job_id=os.environ.get('SLURM_JOB_ID'),host=socket.gethostname(),target=96,completed=0)
 atomic('run-status.json',status)
 from vllm import LLM,SamplingParams
 import vllm,transformers,torch
 assert torch.cuda.is_available()
 software=dict(model=m['model_path'],revision=m['model_revision'],vllm=vllm.__version__,transformers=transformers.__version__,torch=torch.__version__,python=platform.python_version(),precision='bfloat16',gpu=torch.cuda.get_device_name(),host=socket.gethostname(),job=status['job_id'],runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),started_utc=status['started_utc'])
 atomic('software.json',software)
 llm=LLM(model=m['model_path'],dtype='bfloat16',tensor_parallel_size=1,max_model_len=34816,gpu_memory_utilization=.88,max_num_seqs=24,max_num_batched_tokens=8192,enforce_eager=True,language_model_only=True,seed=20261011,additional_config={'gdn_prefill_backend':'triton'})
 tokenizer=llm.get_tokenizer();status['startup_seconds']=time.monotonic()-started
 previous=[]
 if (HERE/'results.jsonl').exists():previous=[json.loads(l) for l in (HERE/'results.jsonl').read_text().splitlines()]
 done={r['request_id'] for r in previous};assert len(done)==len(previous)
 assert done.issubset({request_id(r) for r in rows})
 diagnostic=[r for r in rows if r['case_id']==rows[0]['case_id'] and r['prior']=='correct' and r['seed']==20261011]
 assert len(diagnostic)==8
 order=diagnostic+[r for r in rows if request_id(r) not in {request_id(x) for x in diagnostic}]
 pending=[r for r in order if request_id(r) not in done];events=HERE/'events.jsonl'
 with (HERE/'results.jsonl').open('a') as out,events.open('a') as event:
  offset=0
  while offset<len(pending):
   diagnostic_wave=offset==0 and not done
   batch=pending[offset:offset+(8 if diagnostic_wave else 24)]
   prompts=[];params=[];settings=[]
   for r in batch:
    thinking=r['mode']=='thinking'
    p=tokenizer.apply_chat_template(r['messages'],tokenize=False,add_generation_prompt=True,enable_thinking=thinking)
    s=dict(temperature=1.0 if thinking else .7,top_p=.95 if thinking else .8,top_k=20,min_p=0.,presence_penalty=1.5,repetition_penalty=1.,max_tokens=32768,seed=r['seed'])
    assert len(tokenizer.encode(p))+s['max_tokens']<=34816
    prompts.append(p);settings.append(s);params.append(SamplingParams(**s))
   status.update(stage='diagnostic' if diagnostic_wave else 'generating',completed=len(done),active_requests=[request_id(r) for r in batch],updated_utc=now())
   atomic('run-status.json',status);event.write(json.dumps(dict(event='batch_start',at=now(),completed=len(done),requests=status['active_requests']))+'\n');event.flush()
   t=time.monotonic();outputs=llm.generate(prompts,params,use_tqdm=False);elapsed=time.monotonic()-t
   valid=0
   for r,p,s,res in zip(batch,prompts,settings,outputs):
    o=res.outputs[0];final,answer,parse=parse_final(o.text,r['mode']=='thinking');semantic,semantic_method=semantic_answer(final);valid+=semantic is not None
    record=dict(semantic_answer=semantic,semantic_method=semantic_method,semantic_correct=None if semantic is None else semantic==r['expected'],request_id=request_id(r),request=r,rendered_prompt=p,raw_output=o.text,final=final,parsed=answer,parse_status=parse,correct=None if answer is None else answer==r['expected'],finish_reason=o.finish_reason,prompt_tokens=len(res.prompt_token_ids),completion_tokens=len(o.token_ids),sampling=s,batch_elapsed_seconds=elapsed,saved_utc=now(),job_id=status['job_id'],host=status['host'])
    out.write(json.dumps(record,ensure_ascii=False)+'\n');out.flush();os.fsync(out.fileno());done.add(record['request_id'])
   event.write(json.dumps(dict(event='batch_end',at=now(),completed=len(done),seconds=elapsed,valid=valid,count=len(batch),completion_tokens=sum(len(o.outputs[0].token_ids) for o in outputs)))+'\n');event.flush()
   if diagnostic_wave:
    receipt=dict(completed=8,valid=valid,seconds=elapsed,startup_seconds=status['startup_seconds'],at=now(),criterion='All eight semantic answers must be unambiguous; strict format compliance is separate; correctness is not a gate')
    bymode={mode:sum(semantic_answer(parse_final(o.outputs[0].text,mode=='thinking')[0])[0] is not None for r,o in zip(batch,outputs) if r['mode']==mode) for mode in ['thinking','nonthinking']}
    receipt['valid_by_mode']=bymode;atomic('diagnostic.json',receipt)
    if valid!=8:
     status.update(stage='diagnostic_failed',completed=len(done),updated_utc=now());atomic('run-status.json',status);raise RuntimeError('Some diagnostic answers unresolved; preserve outputs and investigate before full run')
   offset+=len(batch);status.update(completed=len(done),active_requests=[],updated_utc=now(),elapsed_seconds=time.monotonic()-started);atomic('run-status.json',status)
 assert len(done)==96
 output=HERE/'results.jsonl';atomic('completion.json',dict(complete=True,responses=len(done),output=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest(),elapsed_seconds=time.monotonic()-started,finished_utc=now()))
 status.update(stage='complete',completed=96);atomic('run-status.json',status)
 print('VERIFIED_COMPLETE',96,flush=True)
if __name__=='__main__':main()
