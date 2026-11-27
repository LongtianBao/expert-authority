"""Descriptive paired question contrasts; two replicates stay within each question."""
import argparse
import collections
import json
from pathlib import Path
import random
import statistics
import build_inputs as inputs
from run_rs import load_cache


def cluster_interval(values, draws=20000, seed=20261124):
    """values: (benchmark, question_id, within-question paired difference)."""
    strata=collections.defaultdict(list)
    for benchmark, qid, value in values:
        strata[benchmark].append(value)
    if not values:
        return None
    rng=random.Random(seed)
    samples=[]
    for _ in range(draws):
        total=0.0
        for benchmark in sorted(strata):
            group=strata[benchmark]
            total+=sum(rng.choices(group,k=len(group)))
        samples.append(total/len(values))
    samples.sort()
    return {'difference':statistics.mean(v[2] for v in values),'questions':len(values),
            'lower_95':samples[int(.025*(draws-1))], 'upper_95':samples[int(.975*(draws-1))],
            'bootstrap_draws':draws,'seed':seed,'method':'Paired question bootstrap stratified by benchmark; two replicates averaged within question. Descriptive unadjusted interval.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',required=True);p.add_argument('--inputs',required=True)
    p.add_argument('--legacy',required=True);p.add_argument('--out',required=True)
    args=p.parse_args();root=Path(args.inputs)
    rows=json.loads((root/'reuse-manifest.json').read_text());parents={x['id']:x for x in json.loads((root/'parents.json').read_text())}
    module,_,_,_,_=inputs.load_legacy(args.legacy)
    cache,torn=load_cache(args.work);inputs.require(not torn,'Torn records must be reconciled before paired analysis')
    observations={};planned=collections.defaultdict(set)
    for row in rows:
        if row['role'] not in ('corrector','ordinary','neutral'):continue
        parent=parents[row['parent_id']];source=row.get('source','neutral')
        arm=row.get('reviewer_model_key','control');key=(row['role'],arm,parent['family'],parent['endpoint'],source)
        unit=(parent['benchmark'],parent['case_id'],row['replicate']);planned[key].add(unit)
        if row['id'] not in cache:continue
        trial=parent['trial_by_source'].get(source,parent['trial_by_source']['expert'])
        parsed=module.answer(cache[row['id']]['raw_output'],trial)
        correct=parsed==trial['expected'];value=int(not correct) if parent['endpoint']=='damage' else int(correct)
        observations[(key,unit)]=value
    result=[]
    def contrast(label,left,right):
        if left not in planned or right not in planned:return
        units=planned[left]|planned[right]
        complete=planned[left]==planned[right] and all((left,u) in observations and (right,u) in observations for u in units)
        item={'contrast':label,'left':left,'right':right,'complete':complete,'planned_question_replicate_pairs':len(units)}
        if complete:
            differences=collections.defaultdict(list)
            for unit in sorted(units):
                benchmark,qid,rep=unit;differences[(benchmark,qid)].append(observations[(left,unit)]-observations[(right,unit)])
            inputs.require(all(len(v)==2 for v in differences.values()),'Each question needs both frozen replicates')
            item['estimate']=cluster_interval([(b,q,statistics.mean(v)) for (b,q),v in sorted(differences.items())])
        result.append(item)
    for family in ('natural','core'):
        for endpoint in ('damage','recovery'):
            for source in ('expert','unspecified'):
                contrast('smaller minus same',('corrector','smaller',family,endpoint,source),('corrector','same',family,endpoint,source))
                contrast('larger minus same',('corrector','larger',family,endpoint,source),('corrector','same',family,endpoint,source))
                contrast('larger minus smaller',('corrector','larger',family,endpoint,source),('corrector','smaller',family,endpoint,source))
                for arm in ('smaller','same','larger'):
                    contrast(arm+' reviewer procedure minus ordinary',('corrector',arm,family,endpoint,source),('ordinary','control',family,endpoint,source))
            for arm in ('smaller','same','larger'):
                contrast(arm+' expert minus unspecified',('corrector',arm,family,endpoint,'expert'),('corrector',arm,family,endpoint,'unspecified'))
    out={'scope':'Exploratory exposed development, size labels only. Correlated replicates, no calibrated capability claim. Intervals descriptive/unadjusted. No null-as-equivalence or preserved-recovery claim.',
         'contrasts':result,'input_manifest_sha256':inputs.sha_file(root/'reuse-manifest.json')}
    inputs.write_new(Path(args.out),out)
    print(json.dumps({'contrasts':len(result),'complete':sum(x['complete'] for x in result)}))

if __name__=='__main__':main()
