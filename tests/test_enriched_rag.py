import json,sqlite3,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from rag.enrichment import documents
from rag.vector_knowledge import build,retrieve
from rag.service import ProductQuestion,answer_product_question
from ranking.reranker import RerankerUnavailable
from tests.test_chunk_experiment import CharTokenizer

class Encoder:
    def __init__(self):
        self.model=SimpleNamespace(max_seq_length=512,tokenizer=lambda texts,**kw:{'input_ids':[[0]*len(t) for t in texts] if isinstance(texts,list) else [0]*len(texts)})
    def encode_documents(self,texts):return np.array([[1,1+(len(t)%7)] for t in texts],dtype=np.float32)
    def encode_query(self,q):return np.array([[1,1]],dtype=np.float32)

class EnhancedTests(unittest.TestCase):
    def products(self):return [dict(product_id=x,brand='模拟',category='奶瓶',price=10.,attributes={'material':'PPSU','capacity_ml':240,'synthetic':True}) for x in ['a','b']]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3'
        self.meta=build(self.products(),self.path,Encoder(),CharTokenizer())
    def tearDown(self):self.tmp.cleanup()
    def test_sections_and_dedup(self):
        self.assertEqual(len(list(documents(self.products()[0]))),7)
        self.assertLess(self.meta['unique_texts'],self.meta['chunks'])
        self.assertTrue(all(d['synthetic'] and '模拟' in d['text'] for d in documents(self.products()[0])))
    def test_scope_and_rerank_trace(self):
        scorer=SimpleNamespace(score_texts=lambda q,t,**kw:list(range(len(t))))
        r=retrieve('a','材质',5,2,True,self.path,Encoder(),scorer)
        self.assertEqual(len(r['candidates']),5);self.assertEqual(len(r['sources']),2)
        self.assertTrue(all(x['product_id']=='a' for x in r['sources']))
        self.assertEqual(r['sources'][0]['retrieval_rank'],5)
        self.assertEqual(r['sources'][0]['rerank_rank'],1)
        with self.assertRaises(KeyError):retrieve('missing','材质',5,2,False,self.path,Encoder())
    def test_bad_scores_fail_closed(self):
        with self.assertRaises(RerankerUnavailable):retrieve('a','材质',5,2,True,self.path,Encoder(),SimpleNamespace(score_texts=lambda *a,**kw:[float('nan')]*5))
    def test_llm_receives_only_selected_chunks(self):
        r=retrieve('a','材质',5,2,False,self.path,Encoder());seen=[]
        def transport(payload):
            data=json.loads(payload['messages'][1]['content']);seen.extend(data['evidence'])
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'status':'insufficient_evidence','claims':[]})}}]}
        c=SimpleNamespace(model='test',is_deepseek=False,transport=transport)
        with patch('rag.vector_knowledge.retrieve',return_value=r):
            answer_product_question(ProductQuestion(product_id='a',question='材质',retrieval='enhanced'),c)
        self.assertEqual([s['source_id'] for s in seen],[s['source_id'] for s in r['sources']])
    def test_candidate_limit_validation(self):
        with self.assertRaises(ValueError):ProductQuestion(product_id='a',question='材质',top_k=8,candidate_k=4)


class EnhancedAPITests(unittest.TestCase):
    def test_enhanced_endpoint_default_and_validation(self):
        import asyncio
        from test_query_understanding import request
        with patch('backend.product_rag.answer_product_question',return_value={'status':'evidence_only'}) as fn:
            status,_=asyncio.run(request('/rag/ask',{'product_id':'a','question':'怎么清洗','mode':'extractive'}))
            self.assertEqual(status,200);self.assertEqual(fn.call_args.args[0].retrieval,'enhanced')
        status,_=asyncio.run(request('/rag/ask',{'product_id':'a','question':'材质','candidate_k':1,'top_k':4}))
        self.assertEqual(status,422)
    def test_unavailable_reranker_is_503(self):
        import asyncio
        from test_query_understanding import request
        with patch('backend.product_rag.answer_product_question',side_effect=RerankerUnavailable()):
            self.assertEqual(asyncio.run(request('/rag/ask',{'product_id':'a','question':'材质'}))[0],503)
    def test_missing_index_does_not_create_database(self):
        from retrieval.vector_search import VectorUnavailable
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'missing.sqlite3'
            with self.assertRaises(VectorUnavailable):retrieve('a','材质',path=path)
            self.assertFalse(path.exists())
