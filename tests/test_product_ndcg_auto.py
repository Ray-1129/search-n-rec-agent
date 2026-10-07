import unittest
from evaluation.chunk_experiment import ndcg
from evaluation.product_ndcg_auto import check

class NDCGTests(unittest.TestCase):
    def test_ranking_and_zero_ideal(self):
        self.assertEqual(ndcg([3,2,1,0],[3,2,1,0],4),1)
        self.assertLess(ndcg([0,1,2,3],[3,2,1,0],4),1)
        self.assertIsNone(ndcg([0,0],[0,0],4))
    def test_full_pool_ideal(self):
        self.assertLess(ndcg([1,0],[3,2,1,0],4),ndcg([1,0],[1,0],4))
    def test_missing_and_boolean_grades_rejected(self):
        with self.assertRaises(ValueError):check({'grades':[]},['C0'])
        with self.assertRaises(ValueError):check({'grades':[{'id':'C0','grade':True,'reason':'x'}]},['C0'])
        self.assertEqual(check({'grades':[{'id':'C0','grade':3,'reason':'x'}]},['C0'])[0]['grade'],3)
