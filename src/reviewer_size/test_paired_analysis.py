import unittest
from paired_analysis import cluster_interval
class PairedQuestionIntervals(unittest.TestCase):
    def test_constant_paired_difference_is_preserved_across_strata(self):
        r=cluster_interval([('arc','a',.25),('arc','b',.25),('gsm8k','c',.25)],draws=100)
        self.assertEqual((r['difference'],r['questions'],r['lower_95'],r['upper_95']),(.25,3,.25,.25))
if __name__=='__main__':unittest.main()
