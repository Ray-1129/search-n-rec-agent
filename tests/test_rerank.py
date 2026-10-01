import asyncio
import unittest
from unittest.mock import patch
from ranking.reranker import rerank_products,RerankerUnavailable
from ranking.service import compare_rerank
from test_query_understanding import request

class Scorer:
    def score(self,q,ps):
        return [float(i) for i in range(len(ps))]

class RerankTests(unittest.TestCase):
    def products(self,n=50):
        return [dict(product_id=str(i),title='奶锅',score=1/(i+1)) for i in range(n)]
    def test_same_pool_and_rank_metadata(self):
        ps=self.products()
        r=compare_rerank('奶锅',scorer=Scorer(),recall=lambda q,k:ps)
        self.assertEqual(r['candidate_count'],50)
        self.assertEqual(len(r['reranked_results']),10)
        self.assertEqual(r['hybrid_results'][0]['product_id'],'0')
        self.assertEqual(r['reranked_results'][0]['product_id'],'49')
        self.assertEqual(r['reranked_results'][0]['recall_rank'],50)
        self.assertEqual(ps[0]['score'],1)
        self.assertNotIn('rerank_score',ps[0])
    def test_empty_no_load(self):
        with patch('ranking.reranker.get_reranker') as load:
            self.assertEqual(rerank_products('奶锅',[]),[])
        load.assert_not_called()
    def test_invalid_score_rejected(self):
        for scores in [[float('nan')],[],[float('inf')]]:
            class Bad:
                def score(self,*args):return scores
            with self.assertRaises(RerankerUnavailable):rerank_products('奶锅',self.products(1),scorer=Bad())
    def test_unique_bounded(self):
        for ps in [self.products(51),self.products(1)*2]:
            with self.assertRaises(ValueError):rerank_products('奶锅',ps,scorer=Scorer())
    def test_ties_stable_and_short_pool(self):
        class Same:
            def score(self,q,ps):return [0]*len(ps)
        r=rerank_products('奶锅',self.products(3),scorer=Same())
        self.assertEqual([p['product_id'] for p in r],['0','1','2'])
    def test_filtered_pool_preserved(self):
        ps=self.products(2)
        with patch('ranking.service.filtered_search',return_value={'results':ps,'analysis':{},'hard_filters_applied':True}) as search:
            r=compare_rerank('奶锅',filtered=True,mode='rules',scorer=Scorer())
        search.assert_called_once_with('奶锅',50,'rules','hybrid')
        self.assertTrue(r['hard_filters_applied'])
        self.assertEqual(len(r['reranked_results']),2)
    def test_api_validation_and_missing_model(self):
        self.assertEqual(asyncio.run(request('/search/rerank',{'query':'奶锅','top_k':51}))[0],422)
        with patch('backend.rerank.compare_rerank',side_effect=RerankerUnavailable()):
            self.assertEqual(asyncio.run(request('/search/rerank',{'query':'奶锅'}))[0],503)

    def test_pipeline_complete_and_clarification(self):
        context={'results':self.products(2),'analysis':{'intent':{'status':'ready'}},
                 'hard_filters_applied':True,'queries':['奶锅','宝宝奶锅'],
                 'candidate_count_before_filter':20,'candidate_count_after_filter':2}
        with patch('ranking.service.filtered_search',return_value=context):
            r=compare_rerank('奶锅',filtered=True,scorer=Scorer())
        self.assertEqual([s['stage'] for s in r['pipeline']],['Query','Intent','Rewrite Query','Recall','Filter','Rerank','Results'])
        self.assertEqual(r['pipeline'][4]['before'],20)
        self.assertEqual(r['pipeline'][2]['queries'],['奶锅','宝宝奶锅'])
        context.update(results=[],analysis={'intent':{'status':'clarify'}},hard_filters_applied=False,queries=[])
        with patch('ranking.service.filtered_search',return_value=context):
            r=compare_rerank('想买点东西',filtered=True,scorer=Scorer())
        self.assertEqual(r['pipeline'][5]['status'],'skipped')
