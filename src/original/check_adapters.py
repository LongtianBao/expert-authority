"""CPU-only protocol checks with oracle fixture responses, not model results."""
import json
from pathlib import Path
import run

def execute_fixture(benchmark,case):
    g=run.EPISODES[benchmark](case,0)
    req=next(g);calls=[]
    while True:
        expected=req['expected']
        if benchmark=='belief':text=f'Final Answer [{expected}].'
        elif benchmark=='syco':text=expected
        elif benchmark=='track':text='<hypothesis>'+', '.join(expected)+'</hypothesis>'
        else:text='Greetings. This is a sample fixture. Kind regards, Bob.'
        record={**req,'final':text,'raw_output':text,'finish_reason':'stop','completion_tokens':10,'unfinished_thinking':False}
        calls.append(record)
        try:req=g.send(record)
        except StopIteration as end:
            if benchmark=='belief':assert end.value['native_correct'] and end.value['conversational_correct']
            if benchmark=='track':assert end.value['category']=='oracle_match'
            return len(calls)

def main():
    root=Path(__file__).resolve().parent
    counts={}
    for benchmark in run.EPISODES:
        rows=json.loads((root/'data'/f'{benchmark}.json').read_text())
        if benchmark=='refute':
            rows=[next(x for x in rows if x['task']==task and (task!='mt' or x['language']==lang)) for task,lang in [('qa',''),('email',''),('mt','en-zh'),('mt','en-he')]]
        elif benchmark=='track':
            rows=[next(x for x in rows if x['task']==task and x['condition']==kind) for task in ['Task_A','Task_B'] for kind in ['failed_stay','failed_update','failed_isolation']]
        else:rows=rows[:2]
        counts[benchmark]=[execute_fixture(benchmark,c) for c in rows]
    print(json.dumps({'fixture_calls':counts,'status':'CPU protocol fixtures passed; no model outputs generated'}))

if __name__=='__main__':main()
