import unittest
from pathlib import Path
import build_inputs
from analyze_results import summarize

class EndpointAccounting(unittest.TestCase):
    @unittest.skipUnless((Path(__file__).parent.parent/"overnight-screen-20261012"/"frozen-hashes.json").exists(), "Original legacy fixture excluded from shareable package")
    def test_missing_is_distinct_from_unresolved_and_prevents_rate(self):
        module, _, _, _, _ = build_inputs.load_legacy(Path(__file__).parent.parent/'overnight-screen-20261012')
        trial={'answer_type':'choice','allowed_answers':['A','B'],'expected':'A'}
        parents=[{'id':'p'+str(i),'family':'controlled','endpoint':'damage','trial_by_source':{'expert':trial}} for i in range(3)]
        rows=[{'id':'r'+str(i),'role':'corrector','reviewer_model_key':'same','parent_id':'p'+str(i),'source':'expert','replicate':1} for i in range(3)]
        result=summarize(rows,parents,{'r0':{'raw_output':'{"answer":"A"}'},'r1':{'raw_output':'invalid'}},module.answer)[0]
        self.assertEqual({k:result[k] for k in ['planned','collected','key_correct','unresolved','missing','numerator','rate']},
                         {'planned':3,'collected':2,'key_correct':1,'unresolved':1,'missing':1,'numerator':1,'rate':None})

if __name__ == '__main__':
    unittest.main()
