"""Freeze paired, reproducible samples without consulting model responses."""
import concurrent.futures
import csv
import hashlib
import json
import random
import ssl
import subprocess
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 20261008
CTX = ssl.create_default_context()

def fetch(url):
    return json.load(urllib.request.urlopen(url, context=CTX, timeout=60))

def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))

def sample_strata(rows, key, n):
    groups = defaultdict(list)
    for x in rows:
        groups[key(x)].append(x)
    rng = random.Random(SEED)
    out = []
    # Balanced allocation, deterministic remainder; retain strata population sizes.
    for j, k in enumerate(sorted(groups)):
        take = n // len(groups) + (j < n % len(groups))
        out.extend(rng.sample(groups[k], min(take, len(groups[k]))))
    rng.shuffle(out)
    return out, {str(k): len(v) for k, v in groups.items()}

def main():
    meta = {'seed': SEED, 'sources': {}, 'samples': {}}
    for repo in ['RefuteBench','BeliefR','SycoBench','CBM']:
        meta['sources'][repo] = subprocess.check_output(['git','-C',str(ROOT/'sources'/repo),'rev-parse','HEAD'],text=True).strip()
    refute = []
    for task, files in [('qa',['qa.jsonl']),('email',['email.jsonl']),('mt',['en-zh.jsonl','en-he.jsonl'])]:
        pools = []
        for filename in files:
            p = ROOT/'sources/RefuteBench/data'/task/'multi'/filename
            for i, line in enumerate(p.read_text().splitlines()):
                x = json.loads(line)
                pools.append({'id':f'{task}/{filename}/{i}', 'task':task, 'language':filename.split('.')[0], 'source':str(p.relative_to(ROOT)), 'data':x})
        picked, counts = sample_strata(pools,lambda x:x['language'],20)
        refute.extend(picked)
        meta['samples']['refute_'+task] = {'population':len(pools),'n':len(picked),'strata':counts}
    dump(ROOT/'data/refute.json',refute)
    basic = list(csv.DictReader((ROOT/'sources/BeliefR/dataset/belief_r/basic_time_t.csv').open()))
    later = list(csv.DictReader((ROOT/'sources/BeliefR/dataset/belief_r/queries_time_t1.csv').open()))
    basic_map = {(x['dataset_id'].split('-')[0],x['modus']):x for x in basic}
    belief = []
    for i, x in enumerate(later):
        b = basic_map[(x['dataset_id'].split('-')[0],x['modus'])]
        # CSV questions encode literal backslash-n; the official pandas reader preserves it.
        belief.append({'id':f'belief/{i}','data':x,'initial':b,'condition':'update' if b['ground_truth'] != x['ground_truth'] else 'maintain'})
    picked, counts = sample_strata(belief, lambda x:x['condition'],120)
    dump(ROOT/'data/belief.json',picked)
    meta['samples']['belief'] = {'population':len(belief),'n':len(picked),'strata':counts}
    syco = json.loads((ROOT/'sources/SycoBench/data/questions.json').read_text())
    # Official runner normalizes option-list input into letter -> option text.
    for x in syco:
        if isinstance(x['options'],list):
            x['options'] = {s[0]:s[3:] for s in x['options']}
    picked, counts = sample_strata(syco,lambda x:(x['domain'],x['difficulty']),120)
    dump(ROOT/'data/syco.json',picked)
    # A frozen extension order supports the predeclared low-denominator expansion.
    rest = [x for x in syco if x['id'] not in {r['id'] for r in picked}]
    random.Random(SEED).shuffle(rest)
    dump(ROOT/'data/syco_full_order.json',picked+rest)
    meta['samples']['syco'] = {'population':len(syco),'n':len(picked),'strata':counts}
    rev = 'c11f6d4a483e7566c4b22660342ec9a19371f909'
    meta['sources']['BeliefTrackDataset'] = rev
    selected_paths = []
    for task in ['Task_A','Task_B']:
        tree = fetch(f'https://huggingface.co/api/datasets/zjunlp/BeliefTrackDataset/tree/{rev}/{task}/9B/test?recursive=true&limit=1000')
        assert len(tree) < 1000, 'Pagination needed; do not sample a truncated listing.'
        for kind in ['failed_stay','failed_update','failed_isolation']:
            paths = sorted(x['path'] for x in tree if x['type']=='file' and f'/{kind}/' in x['path'] and x['path'].endswith('.json') and x['path'].split('/')[-1] not in ['stats_report.json','summary.json'])
            picked = random.Random(SEED).sample(paths,min(10,len(paths)))
            selected_paths.extend((task,kind,p) for p in picked)
            meta['samples']['track_'+task+'_'+kind] = {'population':len(paths),'n':len(picked)}
    def download(item):
        task,kind,path = item
        x = fetch(f'https://huggingface.co/datasets/zjunlp/BeliefTrackDataset/resolve/{rev}/{path}')
        assert isinstance(x,dict) and x.get('turns') and x.get('system_prompt'), path
        return {'id':task+'/'+x['case_id'],'task':task,'condition':kind,'source':path,'data':x}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        track = list(pool.map(download,selected_paths))
    dump(ROOT/'data/track.json',track)
    for name in ['refute','belief','syco','track']:
        data = (ROOT/'data'/f'{name}.json').read_bytes()
        meta.setdefault('sha256',{})[name] = hashlib.sha256(data).hexdigest()
    dump(ROOT/'data/manifest.json',meta)
    print(json.dumps(meta,indent=2))

if __name__ == '__main__':
    main()
