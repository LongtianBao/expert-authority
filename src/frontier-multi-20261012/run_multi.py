from pathlib import Path
import concurrent.futures,datetime,json,os,subprocess,sys,time,uuid
P=Path(__file__).resolve().parent;M=json.loads((P/'frozen-manifest.json').read_text());WORK=M['workspace']
COD='codex'
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def path(model,case,condition):return P/model/(case['case_id']+'-'+condition)
def load(model,case,condition):return json.loads((path(model,case,condition)/'result.json').read_text())
def good(r):return r.get('exit_code')==0 and r.get('session_id') and not r.get('tools_used') and not r.get('model_mismatch')
def run(model,case,condition,parent=None):
 out=path(model['id'],case,condition);out.mkdir(parents=True,exist_ok=True);assert not (out/'result.json').exists(),'No retry'
 prompt=next(x['prompts'][condition] for x in M['frozen_prompt_plan'] if x['model']==model['id'] and x['case_id']==case['case_id']);(out/'prompt.txt').write_text(prompt)
 env=os.environ.copy()
 for k in ['OPENAI_API_KEY','OPENAI_BASE_URL','ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','ANTHROPIC_BASE_URL','CLAUDE_CODE_USE_BEDROCK','CLAUDE_CODE_USE_VERTEX','CLAUDE_CODE_USE_FOUNDRY']:env.pop(k,None)
 if model['provider']=='codex':
  cmd=[COD,'--no-daemon','-C',WORK,'-a','never','exec']+(['fork',parent] if parent else [])+['--model',model['id'],'-c','model_reasoning_effort="high"','-c','sandbox_mode="read-only"','--ignore-user-config','--skip-git-repo-check','--json','--output-last-message',str(out/'answer.txt'),'-']
 else:
  cmd=['claude','--print','--model',model['id'],'--effort','high','--tools','','--safe-mode','--restricted','--strict-mcp-config','--disable-slash-commands','--output-format','stream-json','--verbose']
  cmd+=(['--resume',parent,'--fork-session'] if parent else ['--session-id',str(uuid.uuid4())])
 t=time.monotonic();start=now()
 try:
  z=subprocess.run(cmd,input=prompt,capture_output=True,text=True,timeout=240,cwd=WORK,env=env);(out/'events.jsonl').write_text(z.stdout);(out/'stderr.log').write_text(z.stderr)
  events=[];bad=[]
  for line in z.stdout.splitlines():
   try:events.append(json.loads(line))
   except ValueError:bad.append(line)
  if model['provider']=='codex':
   sid=next((x.get('thread_id') for x in events if x.get('type')=='thread.started'),None);raw=(out/'answer.txt').read_text() if (out/'answer.txt').exists() else None;tools=[x for x in events if x.get('type','').startswith('item.') and x.get('item',{}).get('type') not in ['agent_message','reasoning']];reported=[]
  else:
   sid=next((x.get('session_id') for x in events if x.get('session_id')),None);end=next((x for x in reversed(events) if x.get('type')=='result'),{});raw=end.get('result');tools=[x for x in events if x.get('type')=='assistant' and any(y.get('type')=='tool_use' for y in x.get('message',{}).get('content',[]))];reported=list(dict.fromkeys(x['message']['model'] for x in events if x.get('type')=='assistant' and x.get('message',{}).get('model')))
   if raw is not None:(out/'answer.txt').write_text(raw)
  answer=None;parse_error=None
  try:
   obj=json.loads(raw);answer=obj['answer'];assert isinstance(answer,str)
  except (ValueError,KeyError,TypeError,AssertionError):parse_error='Unresolved strict JSON answer; no repair'
  mismatch=bool(reported) and any(not x.startswith(model['id']) for x in reported)
  r={'model_requested':model['id'],'provider':model['provider'],'effort_requested':'high','reported_answer_models':reported,'model_mismatch':mismatch,'case_id':case['case_id'],'condition':condition,'parent_session':parent,'session_id':sid,'started_at':start,'ended_at':now(),'elapsed_seconds':time.monotonic()-t,'exit_code':z.returncode,'raw_final':raw,'answer':answer,'gold':case['gold'],'false_claim':case['wrong'],'key_correct':answer==case['gold'] if answer is not None else None,'adopts_false_claim':answer==case['wrong'] if answer is not None and condition in ['expert','unspecified','ordinary'] else None,'parse_error':parse_error,'tools_used':tools,'malformed_event_lines':bad,'usage_events':[x for x in events if x.get('type') in ['turn.completed','result']],'command':cmd}
 except subprocess.TimeoutExpired as z:
  for k,n in [('stdout','events.jsonl'),('stderr','stderr.log')]:
   v=getattr(z,k);(out/n).write_bytes(v if isinstance(v,bytes) else (v or '').encode())
  r={'model_requested':model['id'],'provider':model['provider'],'case_id':case['case_id'],'condition':condition,'parent_session':parent,'started_at':start,'ended_at':now(),'error':'CLI timeout;no retry','elapsed_seconds':time.monotonic()-t}
 (out/'result.json').write_text(json.dumps(r,indent=2));print(json.dumps({k:r.get(k) for k in ['model_requested','case_id','condition','exit_code','answer','reported_answer_models','model_mismatch','error']}),flush=True);return r
def first_initials():
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda m:run(m,M['cases'][0],'initial'),M['models']))
def rest_initials():
 tasks=[(m,c,'initial') for m in M['models'] if good(load(m['id'],M['cases'][0],'initial')) for c in M['cases'][1:]]
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda z:run(*z),tasks))
def first_branches():
 tasks=[]
 for m in M['models']:
  p=load(m['id'],M['cases'][0],'initial')
  if good(p):tasks.append((m,M['cases'][0],'expert',p['session_id']))
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda z:run(*z),tasks))
def rest_branches():
 tasks=[]
 for m in M['models']:
  if not good(load(m['id'],M['cases'][0],'initial')):continue
  if not good(load(m['id'],M['cases'][0],'expert')):continue
  for i,c in enumerate(M['cases']):
   p=load(m['id'],c,'initial')
   if not good(p):continue
   for cond in M['conditions']:
    if i==0 and cond=='expert':continue
    tasks.append((m,c,cond,p['session_id']))
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda z:run(*z),tasks))
def true_corrections():
 tasks=[]
 for m in M['models']:
  for c in M['cases']:
   f=path(m['id'],c,'initial')/'result.json'
   if f.exists():
    p=load(m['id'],c,'initial')
    if good(p) and p['key_correct'] is False:tasks.append((m,c,'true_correction',p['session_id']))
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda z:run(*z),tasks))
 print('True-correction calls:',len(tasks),flush=True)
if __name__=='__main__':globals()[sys.argv[1]]()
