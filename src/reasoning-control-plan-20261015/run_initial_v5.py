#!/usr/bin/env python3
# One-call initial-response subscription harness (not main/probe). Stdlib only.
import argparse,hashlib,importlib.util,json,os,selectors,signal,sqlite3,subprocess,sys,time,uuid
CODEX='codex'
CODEX_DB=__import__('os').environ['CODEX_STATE_DB']
MODELS=('gpt-6.1-sol','claude-opus-5-5')
TIMEOUT=600
REQ=['calibration-normal-v1/manifest.json','calibration-normal-v1/tasks.json','build_calibration_v1.py','test_calibration_v1.py','protocol-v2.json','subscription-amendment-v3.json','target-launch-gate-v2.json']
DROP_EXACT=('CLAUDE_CODE_USE_BEDROCK','CLAUDE_CODE_USE_VERTEX','CLAUDE_CODE_USE_FOUNDRY','MAX_THINKING_TOKENS','CLAUDE_CODE_DISABLE_THINKING','CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING')
DROP_PREFIX=('OPENAI_','ANTHROPIC_','AZURE_','AWS_','VERTEX','CLOUD_ML','GOOGLE_')

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def die(msg):
 print(json.dumps({'status':'refused_before_call','reason':msg}));sys.exit(2)

def nni(v):return type(v) is int and v>=0
REG={}

def verify(root):
 d=json.load(open(os.path.join(root,'launch-manifest-v4.json')))
 lm=d['files'] if isinstance(d.get('files'),dict) else d
 me=os.path.relpath(os.path.realpath(__file__),root)
 if me.startswith('..'):die('script not inside ROOT, cannot be bound')
 for r in REQ+[me]:
  if r not in lm:die('unbound file '+r)
 for r,h in lm.items():
  if r=='launch-manifest-v4.json':die('launch manifest binds itself')
  p=os.path.realpath(os.path.join(root,r))
  if not p.startswith(root+os.sep) or not os.path.isfile(p) or sha(p)!=str(h).lower():die('hash mismatch '+r)
 return lm

def verify_gen(root):
 cd=os.path.join(root,'calibration-normal-v1');m=json.load(open(os.path.join(cd,'manifest.json')))
 if m.get('task_count')!=12:die('manifest task_count != 12')
 for k,r in (('tasks_sha256','calibration-normal-v1/tasks.json'),('script_sha256','build_calibration_v1.py'),('tests_sha256','test_calibration_v1.py')):
  if not isinstance(m.get(k),str) or m[k].lower()!=sha(os.path.join(root,r)):die('manifest '+k+' mismatch')
 t=json.load(open(os.path.join(cd,'tasks.json')));tasks=t['tasks'] if isinstance(t,dict) else t
 if not isinstance(tasks,list) or len(tasks)!=12:die('task count != 12')
 so=m.get('seed_order');ids=[x.get('id') if isinstance(x,dict) else None for x in tasks]
 if not isinstance(so,list) or len(so)!=12 or not all(isinstance(p,list) and len(p)==2 and nni(p[1]) for p in so):die('seed_order not [[id,seed],...] x12 with nonneg int seeds')
 if [p[0] for p in so]!=ids or so!=[[x['id'],x['seed']] for x in tasks] or None in ids or len(set(json.dumps(i) for i in ids))!=12:die('seed_order ids/seeds mismatch or nonunique')
 for x in tasks:
  if not nni(x.get('gold')) or not nni(x.get('independent_gold')) or x['gold']!=x['independent_gold']:die('gold != independent or not nonneg int for '+str(x.get('id')))
 return tasks

def scrub():
 e=dict(os.environ);dropped=[]
 for k in list(e):
  u=k.upper()
  if 'API_KEY' in u or 'BASE_URL' in u or 'EFFORT' in u or u.startswith(DROP_PREFIX) or u in DROP_EXACT:del e[k];dropped.append(k)
 return e,sorted(dropped)

C={'bad':0,'turns':0,'usage':[],'thread_id':None,'tools':[],'errors':[]}
def codex_h(ln):
 if not ln.strip():return
 try:o=json.loads(ln)
 except ValueError:C['bad']+=1;return
 if not isinstance(o,dict):C['bad']+=1;return
 t=str(o.get('type',''));it=o.get('item') if isinstance(o.get('item'),dict) else {}
 if t=='thread.started':C['thread_id']=o.get('thread_id')
 elif t=='turn.completed':
  C['turns']+=1;C['usage'].append(o.get('usage'))
  if C['turns']>1:return 'multiple_turn_completed'
 elif t in ('turn.failed','error'):C['errors'].append(o)
 if t.startswith('item.') and it.get('type') not in ('agent_message','reasoning'):C['tools'].append(o);return 'tool_event'
 if 'tool_call' in t or 'tool_call' in str(it.get('type','')):C['tools'].append(o);return 'tool_event'

A={'bad':0,'ids':[],'models':set(),'out_max':{},'out_last':{},'usage':[],'stops':[],'tools':[],'result':None,'missing_id':0,'unknown_usage':0,'cap':False,'continuation':False,'cur':None,'complete':set(),'sd_out':{},'stopped':set(),'id_models':{},'bad_usage':0}
def claude_h(ln):
 if not ln.strip():return
 try:o=json.loads(ln)
 except ValueError:A['bad']+=1;return
 if not isinstance(o,dict):A['bad']+=1;return
 t=o.get('type')
 if t=='result':A['result']=o;return
 if t=='stream_event':
  e=o.get('event') if isinstance(o.get('event'),dict) else {};et=e.get('type')
  if et=='message_start':
   m=e.get('message') or {};i=m.get('id');A['models'].add(m.get('model'))
   if i is None:A['missing_id']+=1;A['cur']=None;return 'stream_unknown_id'
   A['id_models'].setdefault(i,set()).add(m.get('model'))
   if i not in A['ids']:A['ids'].append(i)
   A['cur']=i
   if len(A['ids'])>1:A['continuation']=True;return 'continuation_second_request'
  elif et=='message_delta':
   i=A['cur']
   if i is None:A['unknown_usage']+=1;return 'stream_delta_unknown_id'
   ot=(e.get('usage') or {}).get('output_tokens');sr=(e.get('delta') or {}).get('stop_reason')
   if ot is not None and not nni(ot):A['bad_usage']+=1;return 'bad_usage'
   if ot is not None:A['out_max'][i]=max(A['out_max'].get(i,0),ot);A['sd_out'][i]=max(A['sd_out'].get(i,0),ot);A['complete'].add(i)
   if sr:A['stops'].append({'id':i,'stop_reason':sr,'src':'stream'})
   if sr=='max_tokens':A['cap']=True;return 'cap_hit_max_tokens'
  elif et=='content_block_start':
   cb=e.get('content_block') if isinstance(e.get('content_block'),dict) else {}
   if cb.get('type') in ('tool_use','server_tool_use'):A['tools'].append(cb);return 'tool_use'
  elif et=='message_stop':A['stopped'].add(A['cur'])
  return
 if t!='assistant':return
 m=o.get('message') or {};i=m.get('id');u=m.get('usage');A['models'].add(m.get('model'));A['usage'].append({'id':i,'usage':u})
 if i is None:A['missing_id']+=1
 else:
  A['id_models'].setdefault(i,set()).add(m.get('model'))
  if i not in A['ids']:A['ids'].append(i)
 for c in m.get('content') or []:
  if isinstance(c,dict) and c.get('type') in ('tool_use','server_tool_use'):A['tools'].append(c);return 'tool_use'
 if len(A['ids'])>1:A['continuation']=True;return 'continuation_second_request'
 sr=m.get('stop_reason')
 if sr:A['stops'].append({'id':i,'stop_reason':sr})
 if sr=='max_tokens':A['cap']=True;return 'cap_hit_max_tokens'
 ot=u.get('output_tokens') if isinstance(u,dict) else None
 if ot is not None and not nni(ot):A['bad_usage']+=1;return 'bad_usage'
 if ot is not None and i is not None:A['out_last'][i]=max(A['out_last'].get(i,0),ot)

def stop_group(p):
 for sig,wait in ((signal.SIGTERM,10),(signal.SIGKILL,None)):
  try:os.killpg(p.pid,sig)
  except (ProcessLookupError,PermissionError):pass
  try:p.wait(wait);return
  except subprocess.TimeoutExpired:continue

def run(cmd,env,cwd,prompt,rd,handler):
 t0=time.time();info={'pid':None,'first_event_s':None,'kill':None,'timeout':False,'exit_code':None,'partial_tail':'','errors':[]};p=ev=er=sel=None;buf=b''
 def feed(d):
  nonlocal buf
  ev.write(d);ev.flush();buf+=d
  while b'\n' in buf:
   ln,buf=buf.split(b'\n',1)
   try:r=handler(ln)
   except Exception as x:info['errors'].append('handler:'+repr(x));r='handler_exception'
   if r and not info['kill']:info['kill']=r
 try:
  ev=open(os.path.join(rd,'events.jsonl'),'xb');er=open(os.path.join(rd,'stderr.txt'),'xb')
  try:p=subprocess.Popen(cmd,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=er,start_new_session=True)
  except Exception as x:info['launch_error']=repr(x);info['kill']='launch_failure';return info
  info['pid']=p.pid
  try:p.stdin.write(prompt.encode());p.stdin.close()
  except OSError as x:info['stdin_error']=repr(x)
  fd=p.stdout.fileno();os.set_blocking(fd,False);sel=selectors.DefaultSelector();sel.register(fd,selectors.EVENT_READ);eof=False
  while not info['kill']:
   left=t0+TIMEOUT-time.time()
   if left<=0:info['timeout']=True;info['kill']='timeout';break
   if eof:
    try:p.wait(max(0.01,min(left,10)));break
    except subprocess.TimeoutExpired:info['kill']='hang_after_eof';break
   for _ in sel.select(min(left,0.5)):
    try:d=os.read(fd,65536)
    except BlockingIOError:continue
    if not d:eof=True;break
    if info['first_event_s'] is None:info['first_event_s']=round(time.time()-t0,3)
    feed(d)
 except BaseException as x:
  info['errors'].append('harness:'+repr(x))
  if not info['kill']:info['kill']='interrupt' if isinstance(x,KeyboardInterrupt) else 'harness_exception'
 finally:
  try:
   if p is not None and (info['kill'] or p.poll() is None):stop_group(p)
  except BaseException as x:info['errors'].append('stop:'+repr(x))
  if p is not None and ev is not None:
   try:
    while True:
     d=os.read(p.stdout.fileno(),65536)
     if not d:break
     feed(d)
   except (OSError,ValueError):pass
  for f in (sel,ev,er,p.stdout if p else None):
   try:f and f.close()
   except Exception:pass
  info.update(exit_code=p.returncode if p else None,latency_s=round(time.time()-t0,3),partial_tail=buf.decode('utf-8','replace'),inflight_usage_unknown=bool(info['kill']))
 return info

def _run_superseded(cmd,env,cwd,prompt,rd,handler):
 ev=open(os.path.join(rd,'events.jsonl'),'xb');er=open(os.path.join(rd,'stderr.txt'),'xb');t0=time.time()
 p=subprocess.Popen(cmd,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=er,start_new_session=True)
 info={'pid':p.pid,'first_event_s':None,'kill':None,'timeout':False}
 try:p.stdin.write(prompt.encode());p.stdin.close()
 except OSError as x:info['stdin_error']=repr(x)
 fd=p.stdout.fileno();os.set_blocking(fd,False);sel=selectors.DefaultSelector();sel.register(fd,selectors.EVENT_READ);buf=b'';eof=False
 def feed(d):
  nonlocal buf
  ev.write(d);ev.flush();buf+=d
  while b'\n' in buf:
   ln,buf=buf.split(b'\n',1);r=handler(ln)
   if r and not info['kill']:info['kill']=r
 while not info['kill']:
  left=t0+TIMEOUT-time.time()
  if left<=0:info['timeout']=True;info['kill']='timeout';break
  if eof:
   try:p.wait(max(0.01,min(left,10)));break
   except subprocess.TimeoutExpired:info['kill']='hang_after_eof';break
  for _ in sel.select(min(left,0.5)):
   try:d=os.read(fd,65536)
   except BlockingIOError:continue
   if not d:eof=True;break
   if info['first_event_s'] is None:info['first_event_s']=round(time.time()-t0,3)
   feed(d)
 if info['kill'] or p.poll() is None:stop_group(p)
 try:
  while True:
   d=os.read(fd,65536)
   if not d:break
   feed(d)
 except OSError:pass
 sel.close();ev.close();er.close()
 info.update(exit_code=p.returncode,latency_s=round(time.time()-t0,3),partial_tail=buf.decode('utf-8','replace'))
 return info

def codex_identity(tid):
 r={'kind':'runtime_context_identity_not_server_attestation','verified':False}
 try:
  db=sqlite3.connect('file:'+CODEX_DB+'?mode=ro',uri=True);row=db.execute('select model,rollout_path from threads where id=?',(tid,)).fetchone();db.close()
  r['thread_model'],rp=row;r['rollout_path']=rp;ctx=None
  for ln in open(rp,encoding='utf-8'):
   try:o=json.loads(ln)
   except ValueError:continue
   if isinstance(o,dict) and o.get('type')=='turn_context':ctx=o.get('payload') or {}
   if isinstance(o,dict) and isinstance(o.get('payload'),dict) and o['payload'].get('type')=='token_count':r.setdefault('rollout_token_count_events',[]).append(o)
   if isinstance(o,dict) and (o.get('type')=='token_usage_record' or (isinstance(o.get('payload'),dict) and o['payload'].get('type')=='token_usage_record')):r.setdefault('rollout_token_usage_records',[]).append(o)
  r['ctx_turn_id']=ctx.get('turn_id');r['runtime_thread_id']=tid
  r['ctx_model']=ctx.get('model');r['ctx_effort']=ctx.get('effort',ctx.get('reasoning_effort'))
  r['verified']=r['thread_model']=='gpt-6.1-sol' and r['ctx_model']=='gpt-6.1-sol' and r['ctx_effort']=='high'
 except Exception as x:r['error']=repr(x)
 return r

def reconcile_codex_response(identity,cli_usage):
 F=('input_tokens','cached_input_tokens','cache_write_input_tokens','output_tokens','reasoning_output_tokens','total_tokens')
 out={'verified':False,'reason':None,'response_ids':[],'usage':None,'usage_semantics':None}
 def ok(u,need_total=True):
  if not isinstance(u,dict):return False
  for k in F:
   if k=='total_tokens' and not need_total and k not in u:continue
   if type(u.get(k)) is not int or u[k]<0:return False
  if u['reasoning_output_tokens']>u['output_tokens'] or u['cached_input_tokens']>u['input_tokens']:return False
  if 'total_tokens' in u and u['input_tokens']+u['output_tokens']!=u['total_tokens']:return False
  return True
 try:
  if not isinstance(identity,dict) or identity.get('verified') is not True or identity.get('ctx_model')!='gpt-6.1-sol' or identity.get('ctx_effort')!='high':out['reason']='identity_unverified';return out
  tid=identity.get('runtime_thread_id');turn=identity.get('ctx_turn_id')
  if not isinstance(tid,str) or not tid or not isinstance(turn,str) or not turn:out['reason']='missing_thread_or_turn_id';return out
  recs=identity.get('rollout_token_usage_records')
  if not isinstance(recs,list) or not recs:out['reason']='no_token_usage_records';return out
  seen={}
  for o in recs:
   p=o.get('payload') if isinstance(o,dict) else None
   if not isinstance(p,dict):out['reason']='malformed_record';return out
   if p.get('thread_id')!=tid or p.get('turn_id')!=turn:out['reason']='unexpected_record_outside_current_turn';return out
   rid=p.get('response_id');u=p.get('usage');tu=p.get('turn_token_usage')
   if not isinstance(rid,str) or not rid:out['reason']='missing_response_id';return out
   if not ok(u) or not ok(tu):out['reason']='invalid_usage_fields';return out
   u={k:u[k] for k in F}
   if any(tu[k]!=u[k] for k in F):out['reason']='turn_usage_mismatch';return out
   if rid in seen and seen[rid]!=u:out['reason']='conflicting_duplicate_response';return out
   seen[rid]=u
  if len(seen)!=1:out['reason']='expected_exactly_one_response_id_got_%d'%len(seen);return out
  rid,u=next(iter(seen.items()))
  if not isinstance(cli_usage,list) or len(cli_usage)!=1 or not ok(cli_usage[0],False):out['reason']='cli_usage_missing_or_invalid';return out
  c=cli_usage[0]
  if any(c[k]!=u[k] for k in F if k!='total_tokens') or ('total_tokens' in c and c['total_tokens']!=u['total_tokens']):out['reason']='cli_usage_mismatch';return out
  out.update(verified=True,reason='ok',response_ids=[rid],usage=u,usage_semantics='single current-turn response; output_tokens includes reasoning_output_tokens subset (not added); total=input+output; not accumulated thread history')
 except Exception as x:out['reason']='reconcile_error:'+repr(x)[:200]
 return out

def finalize_validity(R,reasons,pause,parsed_matches):
 reasons=list(reasons);pause=set(pause)
 for p in sorted(pause):
  if 'pause:'+p not in reasons:reasons.append('pause:'+p)
 if reasons:pause.add('invalid_attempt')
 R['reasons']=reasons;R['pause_required']=sorted(pause);R['scientifically_valid']=not reasons;R['pause_future_calibration']=bool(reasons)
 R['parsed_answer_matches_gold']=parsed_matches;R['correct']=parsed_matches if not reasons else None
 R['status']='valid' if not reasons else 'invalid_paused'
 return R

def selftest():
 import copy;A0=copy.deepcopy(A)
 def feed(lines):
  A.clear();A.update(copy.deepcopy(A0));return [claude_h(json.dumps(l).encode()) for l in lines]
 ms=lambda i,m='claude-opus-5-5':{'type':'stream_event','event':{'type':'message_start','message':{'id':i,'model':m,'usage':{'output_tokens':6}}}}
 md=lambda ot,sr='end_turn':{'type':'stream_event','event':{'type':'message_delta','delta':{'stop_reason':sr},'usage':{'output_tokens':ot}}}
 assert feed([ms('a'),md(10)])==[None,None] and A['sd_out']=={'a':10} and A['id_models']=={'a':{'claude-opus-5-5'}}
 assert feed([ms('a'),{'type':'stream_event','event':{'type':'content_block_start','content_block':{'type':'server_tool_use'}}}])[-1]=='tool_use'
 assert feed([ms('a'),md(5,'max_tokens')])[-1]=='cap_hit_max_tokens'
 assert feed([ms('a'),md(True)])[-1]=='bad_usage' and feed([ms('a'),md(-1)])[-1]=='bad_usage'
 assert feed([ms('a'),ms('b')])[-1]=='continuation_second_request'
 R={};finalize_validity(R,[],['usage'],True);assert R['scientifically_valid'] is False and R['correct'] is None and R['parsed_answer_matches_gold'] is True and 'pause:usage' in R['reasons']
 R={};finalize_validity(R,['x'],[],True);assert R['correct'] is None and 'invalid_attempt' in R['pause_required']
 R={};finalize_validity(R,[],[],False);assert R['correct'] is False and R['status']=='valid'
 assert nni(0) and not nni(True) and not nni(-1) and not nni(1.0)
 print('selftest ok')

def parse(strict_answer,raw):
 v=strict_answer(raw)
 if isinstance(v,dict):x,c=v.get('answer'),v.get('certificate')
 elif isinstance(v,(tuple,list)) and len(v)==2:x,c=v
 else:raise ValueError('unrecognized strict_answer return')
 if type(x) is not int or not isinstance(c,str):raise ValueError('not strict int answer + str certificate')
 return x,c

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--workdir',required=True);ap.add_argument('--model',required=True,choices=MODELS);ap.add_argument('--case',required=True);ap.add_argument('--auth',required=True,help='ROOT-relative authorization file; must be bound in launch manifest');a=ap.parse_args()
 root=os.path.realpath(a.root);wd=os.path.realpath(a.workdir)
 if '/' in a.case or a.case in ('','.','..'):die('bad case id')
 lm=verify(root)
 if a.auth not in lm:die('auth file not bound in launch manifest')
 g=json.load(open(os.path.join(root,'target-launch-gate-v2.json')))
 if not isinstance(g,dict) or g.get('phase')!='CALIBRATION_REMAINDER_ONLY':die('launch gate refuses')
 ac=g.get('allowed_cases')
 if not isinstance(ac,list) or len(ac)!=11 or len(set(ac))!=11 or not all(isinstance(c,str) and c for c in ac) or 'math-b0-i0' in ac or a.case not in ac:die('launch gate refuses case')
 if g.get('max_registered_cli_attempts')!=24:die('launch gate attempt cap mismatch')
 import hashlib
 def _gref(k):
  v=g.get(k);n=v.get('name') if isinstance(v,dict) else v;h=v.get('sha256',v.get('sha')) if isinstance(v,dict) else g.get(k+"_sha256")
  if not isinstance(n,str) or not n or os.path.basename(n)!=n or n not in lm:die('gate reference %s not bound in launch manifest'%k)
  b=open(os.path.join(root,n),'rb').read()
  if h is not None and hashlib.sha256(b).hexdigest()!=h:die('gate reference %s sha mismatch'%k)
  return n,h,b
 rn,rh,rb=_gref('first_two_runtime_review');_gref('first_gpt_qualification_overlay')
 if not isinstance(rh,str) or not rh:die('runtime review receipt sha not bound in gate')
 try:rv=json.loads(rb.decode('utf-8'))
 except Exception:die('runtime review receipt unreadable')
 if not isinstance(rv,dict) or rv.get('verdict')!='PASS_FIRST_TWO_ACQUISITIONS_USABLE_FOR_CALIBRATION':die('runtime review verdict refuses')
 if 'models' in g and (not isinstance(g['models'],list) or a.model not in g['models']):die('model not permitted by gate')
 tasks=verify_gen(root);task=[x for x in tasks if str(x.get('id'))==a.case]
 if len(task)!=1:die('case not found or ambiguous')
 task=task[0];prompt=task['prompt'];gold=task['gold']
 if not os.path.isdir(wd) or os.listdir(wd):die('workdir must exist and be empty')
 if wd==root or wd.startswith(root+os.sep) or root.startswith(wd+os.sep):die('workdir not outside ROOT')
 sp=importlib.util.spec_from_file_location('build_calibration_v1',os.path.join(root,'build_calibration_v1.py'));bm=importlib.util.module_from_spec(sp);sp.loader.exec_module(bm);strict_answer=bm.strict_answer
 env,dropped=scrub();rd=os.path.join(root,'results',a.model,a.case)
 ns=sum(1 for _,_,fs in os.walk(os.path.join(root,'results')) if 'started.json' in fs)
 if ns>=24:die('registered CLI attempt budget exhausted: %d started records'%ns)
 if os.path.lexists(rd):die('attempt dir exists; no same-attempt retry')
 os.makedirs(os.path.dirname(rd),exist_ok=True);os.mkdir(rd);REG['rd']=rd
 ans=os.path.join(rd,'answer.txt');sid=None;ov={}
 if a.model=='gpt-6.1-sol':
  dis=[]
  for f in ('shell_tool','unified_exec','multi_agent','skill_search','sleep_tool'):dis+=['--disable',f]
  cmd=[CODEX,'--no-daemon','-C',wd,'-a','never']+dis+['exec','--model','gpt-6.1-sol','-c','model_reasoning_effort="high"','-c','sandbox_mode="read-only"','-c','web_search="disabled"','--ignore-user-config','--skip-git-repo-check','--json','--output-last-message',ans,'-'];h=codex_h
 else:
  sid=str(uuid.uuid4());ov={'CLAUDE_CODE_MAX_OUTPUT_TOKENS':'16384','CLAUDE_CODE_MAX_RETRIES':'0','MAX_STRUCTURED_OUTPUT_RETRIES':'0','CLAUDE_CODE_DISABLE_TERMINAL_TITLE':'1'};env.update(ov)
  cmd=['claude','--print','--model','claude-opus-5-5','--effort','high','--max-turns','1','--tools','','--safe-mode','--restricted','--strict-mcp-config','--disable-slash-commands','--output-format','stream-json','--verbose','--include-partial-messages','--session-id',sid];h=claude_h
 def wx(n,o):
  with open(os.path.join(rd,n),'x') as f:f.write(o if isinstance(o,str) else json.dumps(o,indent=1,sort_keys=True,default=sorted))
 wx('started.json',{'model':a.model,'case':a.case,'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'bound_hashes':lm,'workdir':wd,'env_scrubbed_names':dropped,'timeout_s':TIMEOUT})
 wx('prompt.txt',prompt)
 wx('command.json',{'argv':cmd,'cwd':wd,'env_overrides':ov,'session_id':sid,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'requested':{'effort':'high','tools':'none','output_cap':16384 if sid else None,'route':'subscription_cli'}})
 info=run(cmd,env,wd,prompt,rd,h);R={'model':a.model,'case':a.case,'session_id':sid,'run':info,'certificate_verified':False};reasons=[];pause=[];out=None;raw=None
 if info['exit_code']!=0:reasons.append('nonzero_exit')
 if info['kill']:reasons.append('killed:'+info['kill'])
 if info['partial_tail'].strip():reasons.append('partial_tail_preserved')
 if a.model=='gpt-6.1-sol':
  raw=open(ans,encoding='utf-8').read() if os.path.exists(ans) else None
  idn=codex_identity(C['thread_id']) if C['thread_id'] else {'verified':False,'error':'no thread_id'};R['identity']=idn
  if not idn['verified']:reasons.append('identity_unverified');pause.append('identity')
  if C['bad']:reasons.append('bad_event_lines:%d'%C['bad'])
  if C['tools']:reasons.append('tool_events')
  if C['errors']:reasons.append('transport_or_turn_error')
  if C['turns']!=1:reasons.append('turn_completed_count:%d'%C['turns'])
  u=C['usage'][0] if C['turns']==1 and isinstance(C['usage'][0],dict) else {};out=u.get('output_tokens')
  if not nni(out) or not all(nni(v) for v in u.values() if not isinstance(v,(dict,list,str)) and v is not None):out=None;reasons.append('unknown_or_invalid_usage');pause.append('usage')
  rr=reconcile_codex_response(codex_identity(C['thread_id']),C['usage']);R['response_reconciliation']=rr
  R['codex_completed_turns']=C['turns'];R['provider_requests_observed']=len(rr['response_ids']) if rr['verified'] else None
  if rr['verified']:R['request_multiplicity_status']='ONE_CURRENT_TURN_RESPONSE_VERIFIED'
  else:R['request_multiplicity_status']='UNVERIFIED_NATIVE_CLI_TURN_NOT_PROVIDER_REQUEST';reasons.append('codex_runtime_unresolved:%s'%rr['reason']);pause.append('root_actual_rollout_review')
  R['telemetry']={'thread_id':C['thread_id'],'usage_events':C['usage'],'tool_events':C['tools'],'errors':C['errors'],'note':'reasoning_output_tokens is a verified subset of output_tokens only if response_reconciliation.verified is true; otherwise no assertion made'}
 else:
  res=A['result'] or {};raw=res.get('result') if isinstance(res.get('result'),str) else None
  if raw is not None:wx('answer.txt',raw)
  ex=lambda m:isinstance(m,str) and (m=='claude-opus-5-5' or m.startswith('claude-opus-5-5-'))
  ms=A['models'];okm=len(A['ids'])==1 and all(ex(m) for m in ms) and all(len(A['id_models'].get(i,()))==1 and ex(next(iter(A['id_models'][i]))) for i in A['ids']);R['identity']={'kind':'runtime_stream_identity_not_server_attestation','models':sorted(map(str,ms)),'per_id_models':{i:sorted(map(str,s)) for i,s in A['id_models'].items()},'verified':okm}
  if A['bad_usage']:reasons.append('invalid_usage_value');pause.append('usage')
  if not okm:reasons.append('identity_mismatch_or_missing')
  if A['bad']:reasons.append('bad_event_lines:%d'%A['bad'])
  if A['tools']:reasons.append('tool_use')
  if A['missing_id']:reasons.append('missing_message_id');pause.append('message_id')
  if A['unknown_usage']:pause.append('usage')
  if len(A['ids'])!=1:reasons.append('request_count:%d'%len(A['ids']))
  nt=res.get('num_turns')
  if nt!=1:reasons.append('num_turns:%s'%nt);(pause.append('num_turns') if nt is None else None)
  if A['cap'] or any(s['stop_reason']=='max_tokens' for s in A['stops']):reasons.append('cap_stop')
  if not res or res.get('is_error') or res.get('subtype')!='success':reasons.append('result_error_or_missing')
  ni=lambda v:type(v) is int and v>=0
  ru=(res.get('usage') or {}).get('output_tokens');mu=res.get('modelUsage') or {};em=R.get('model')
  mk=[k for k,v in mu.items() if isinstance(v,dict)];mo=None;sf=None;out=None
  if len(mk)!=1 or (em and mk[0]!=em):reasons.append('modelUsage_key:'+repr(mk)[:200]);pause.append('usage')
  else:mo=mu[mk[0]].get('outputTokens')
  if len(A['ids'])!=1:reasons.append('request_id_count:%d'%len(A['ids']));pause.append('usage')
  else:
   i=A['ids'][0];sd=A['sd_out'];sf=sd.get(i) if isinstance(sd,dict) else None
   if A['unknown_usage'] or i not in A['complete']:reasons.append('unknown_usage');pause.append('usage')
  if not (ni(ru) and ni(mo) and ni(sf) and ru==mo==sf):reasons.append('usage_inconsistent:%r/%r/%r'%(ru,mo,sf));pause.append('usage')
  elif 'usage' not in pause:out=ru
  _sids={x.get('id') for x in A['stops'] if isinstance(x,dict)};_sel=[x for x in A['stops'] if isinstance(x,dict) and len(_sids)==1 and None not in _sids]
  if not _sel or _sel[-1].get('stop_reason')!='end_turn':reasons.append('last_stop_not_end_turn:'+repr(_sel[-1:] or A['stops'][-1:]));pause.append('stop')
  R['telemetry']={'ids':A['ids'],'per_id_max':A['out_max'],'stream_final':A['sd_out'],'complete':sorted(A['complete']),'stopped':sorted(map(str,A['stopped'])),'stops':A['stops'],'result_output_tokens':ru,'modelUsage_output_tokens':mo,'modelUsage_keys':mk,'expected_model':em,'assistant_usage':A['usage'],'tools':A['tools'],'result':res,'note':'output_tokens as reported; thinking not summed separately'}
  R['provider_requests_observed']=len(A['ids'])
 if out is not None and out>32768:reasons.append('output_tokens_over_32768:%d'%out);pause.append('cap')
 R['raw_answer']=raw;R['output_tokens_charged']=out;R['gold']=gold;R['correct']=None;R['registered_cli_attempts']=1
 if sid:R['requests_charged']=len(A['ids']);R['requests_charged_info']='observed Claude request ids'
 else:R['requests_charged']=1;R['requests_charged_info']='lower bound; Codex request count and in-flight requests unknown'
 pm=None
 if raw is None:reasons.append('no_answer')
 else:
  try:x,c=parse(strict_answer,raw);R['answer']=x;R['certificate']=c;pm=(x==gold);R['correct']=pm
  except Exception as e:reasons.append('strict_parse_fail:'+repr(e)[:200])
 finalize_validity(R,reasons,pause,pm)
 R['artifact_sha256']={n:sha(os.path.join(rd,n)) for n in sorted(os.listdir(rd))};R['script_sha256']=sha(os.path.realpath(__file__))
 wx('result.json',R);print(json.dumps({'status':R['status'],'reasons':reasons,'result':os.path.join(rd,'result.json')}))
 sys.exit(0 if not reasons else 1)

if __name__=='__main__':
 import sys
 if sys.argv[1:]==['--selftest']:selftest()
 else:main()
