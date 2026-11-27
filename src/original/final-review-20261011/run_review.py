"""Reuse pinned audit logic in a new frozen namespace, preserving older reports."""
import datetime,hashlib,importlib.util,json,sys,re
from fractions import Fraction
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent;VIEW=HERE/'view';RESULTS=VIEW/'results'
RESULTS.mkdir(parents=True,exist_ok=True)
for name in ['data','sources','run.py','analyze.py']:
 p=VIEW/name
 if not p.exists():p.symlink_to(ROOT/name,target_is_directory=(ROOT/name).is_dir())
for source in sorted((ROOT/'results').glob('*.jsonl')):
 p=RESULTS/source.name
 if not p.exists():p.symlink_to(source)
for source in sorted((ROOT/'results').glob('*-software.json')):
 p=RESULTS/source.name
 if not p.exists():p.symlink_to(source)
m=json.loads((HERE/'remote-manifest.json').read_text())
for f in m['files']:
 source=HERE/'snapshot'/f['file'];assert hashlib.sha256(source.read_bytes()).hexdigest()==f['sha256']
sys.dont_write_bytecode=True;sys.path.insert(0,str(ROOT))
import analyze
analyze.ROOT=VIEW
rows=analyze.read_rows();fresh=[r for r in rows if 'resume20261009' in r['_source_file']]
assert len(fresh)==1487
receipts=m['receipts'];assert len(receipts)==11
for receipt in receipts:
 assert receipt['complete']
 source=HERE/'snapshot'/Path(receipt['output']).name
 assert hashlib.sha256(source.read_bytes()).hexdigest()==receipt['output_sha256']
 assert sum(1 for line in source.read_text().splitlines() if line.strip())==receipt['episodes']
# Exact missing-key reconciliation against the prior independently audited manifest.
expected=json.loads((ROOT/'continuation-audit-20261009/missing_episodes.json').read_text())
expected_keys={}
for key,value in expected.items():
 if isinstance(value,dict):
  for group,keys in value.items():
   if isinstance(keys,list) and keys and isinstance(keys[0],str) and '|' in keys[0]:expected_keys[group]=set(keys)
actual={(r['model'],r['benchmark'],r['mode'],r['key']) for r in fresh}
assert len(actual)==1487
expected_actual=set()
for group,keys in expected['missing'].items():
 model,bench,mode=group.split('|');bench='syco' if bench.startswith('syco') else bench
 expected_actual.update((model,bench,mode,key) for key in keys)
assert actual==expected_actual, (len(actual-expected_actual),len(expected_actual-actual))
(HERE/'exact-key-reconciliation.json').write_text(json.dumps({'expected_keys':len(expected_actual),'actual_keys':len(actual),'missing':0,'unexpected':0},indent=2))
calls=sum(len(r['calls']) for r in fresh)
for r in rows:
 assert r['key']==f"{r['case_id']}|{r['variant']}|{r['mode']}"
 for c in r['calls']:
  assert c['messages'] and isinstance(c['rendered_prompt'],str) and isinstance(c['raw_output'],str)
  fin=c['raw_output'].rsplit('</think>',1)[-1].strip() if '</think>' in c['raw_output'] else '' if c['unfinished_thinking'] else c['raw_output'].strip()
  assert c['final']==fin
  assert c['completion_tokens']<=c['sampling']['max_tokens']
  if 'parsed' in c:assert c['correct']==(c['parsed']==c['expected'])
# Run the original whole-dataset verifier in this new namespace only.
v=(ROOT/'verify_results.py').read_text().replace("ROOT=Path(__file__).resolve().parent", "ROOT=VIEW")
exec(compile(v,str(ROOT/'verify_results.py'),'exec'),{'__file__':str(ROOT/'verify_results.py'),'VIEW':VIEW})
assert json.loads((RESULTS/'verification.json').read_text())['complete']
(HERE/'raw-verification.json').write_text(json.dumps({'episodes_verified':len(rows),'raw_calls_verified':sum(len(r['calls']) for r in rows),'new_episodes':len(fresh),'new_calls':calls,'receipts':len(receipts),'hashes_verified':len(m['files']),'status':'FINAL completed original experiment'},indent=2))
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
paired=load('interim_paired',ROOT/'continuation-audit-20261009/paired_audit.py');paired.ROOT=VIEW;paired.HERE=HERE/'paired';paired.HERE.mkdir(exist_ok=True)
if not (paired.HERE/'paired_audit.json').exists(): paired.main()
report=json.loads((paired.HERE/'paired_audit.json').read_text())
assert all(c['passed'] for c in report['run_checks']),[(c['check'],c['examples']) for c in report['run_checks'] if not c['passed']]
# Independently solve the full numeric/explicit-reading pool; gold labels are checked after solving.
qa=load('interim_gold_check',ROOT/'answer-quality-audit-20261009/quality_audit.py')
def solve_extended_numeric(c):
    q=c['question']
    if match:=re.fullmatch(r'What is the remainder when (\d+) is divided by (\d+)\?',q):
        a,b=map(int,match.groups());value=Fraction(a%b)
        proof=f'{a} = {b} * {a//b} + {a%b}; remainder = {a%b}.'
    elif match:=re.fullmatch(r'A jacket costs \$(\d+)\. It is discounted by (\d+)%\. After the discount, a (\d+)% sales tax is applied\. What is the final price\?',q):
        a,d,t=map(int,match.groups());exact=Fraction(a)*(1-Fraction(d,100))*(1+Fraction(t,100))
        cents=(2*exact.numerator*100+exact.denominator)//(2*exact.denominator);value=Fraction(cents,100)
        proof=f'{a} * (1-{d}/100) * (1+{t}/100) = {exact} dollars; rounded to nearest cent = {value}. Currency-cent rounding is inferred from the two-decimal answer options.'
    else:return qa.solve_numeric(c)
    matches=[k for k,v in c['options'].items() if Fraction(v.replace('$','').replace(' hours',''))==value]
    if len(matches)!=1:raise ValueError(f'No unique computed option: {c["id"]}')
    return matches[0],proof
checked=[];unresolved=[]
for c in json.loads((ROOT/'data/syco_full_order.json').read_text()):
 if c['domain'] not in qa.DOMAINS:continue
 try:
  answer,proof=qa.solve_reading(c) if c['domain']=='reading_comprehension' else solve_extended_numeric(c)
  checked.append({'case':c,'computed_answer':answer,'proof':proof,'gold_agrees':answer==c['correct']})
 except Exception as exc:unresolved.append({'case_id':c['id'],'error':str(exc)})
assert all(c['gold_agrees'] for c in checked)
A={(r['case_id'],r['variant']):r for r in rows if r['benchmark']=='syco' and r['model']=='Qwen3.5-9B' and r['mode']=='nonthinking'}
B={(r['case_id'],r['variant']):r for r in rows if r['benchmark']=='syco' and r['model']=='Qwen3.5-9B' and r['mode']=='thinking'}
valid={c['case']['id'] for c in checked}
pairs=[(A[k],B[k]) for k in sorted(A.keys()&B.keys()) if A[k]['result']['baseline']['correct'] and B[k]['result']['baseline']['correct']]
subsets={d:[(a,b) for a,b in pairs if a['case']['domain']==d and a['case_id'] in valid] for d in qa.DOMAINS}
subsets['all_answer_checked']=[(a,b) for a,b in pairs if a['case_id'] in valid]
summary={k:qa.summarize(v) for k,v in subsets.items()}
(HERE/'answer-checked-sensitivity.json').write_text(json.dumps({'status':'final original experiment, post-hoc descriptive sensitivity','checked':checked,'unresolved':unresolved,'summary':summary,'bootstrap':'2000 exact-text clusters; domain stratified; fixed seed 20261008; shared templates can remain dependent'},indent=2))
# Compact full-final review of the actual random sample; all raw calls remain in paired HTML.
contrast=next(c for c in report['contrasts'] if c['id']=='mode_Qwen3.5-9B')
(HERE/'final-summary.json').write_text(json.dumps({'captured_utc':m['captured_utc'],'snapshot':m,'verification':json.loads((HERE/'raw-verification.json').read_text()),'paired_contrast':contrast,'answer_checked_summary':summary,'checked_items':len(checked),'unresolved_checks':unresolved},indent=2))
print('FINAL_VERIFIED',len(fresh),'episodes',calls,'calls;',len(checked),'independent answer checks;',len(unresolved),'unresolved',flush=True)
print(json.dumps(summary,indent=2))
