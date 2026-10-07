import unittest
from evaluation.chunk_experiment import chunk_document,covered,evidence_recall,ndcg,validate,run
class CharTokenizer:
    def __call__(self,text,**kwargs):
        return {'input_ids':list(range(len(text))),'offset_mapping':[(i,i+1) for i in range(len(text))]}
class ChunkTests(unittest.TestCase):
    def test_split_roundtrip_offsets(self):
        doc={'doc_id':'d','source':'test fixture','text':'这是测试用文档，不是真实商品资料。'}
        chunks=chunk_document(doc,CharTokenizer(),5)
        self.assertEqual(''.join(c['text'] for c in chunks),doc['text'])
        self.assertTrue(all(c['tokens']<=5 for c in chunks))
        for c in chunks:self.assertEqual(c['text'],doc['text'][c['start']:c['end']])
    def test_overlap_and_bounds(self):
        cs=chunk_document({'doc_id':'d','text':'abcdefgh'},CharTokenizer(),4,2)
        self.assertEqual([c['text'] for c in cs],['abcd','cdef','efgh'])
        with self.assertRaises(ValueError):chunk_document({'doc_id':'d','text':'abc'},CharTokenizer(),4,4)
    def test_evidence_union_not_duplicate_counting(self):
        e={'doc_id':'d','start':2,'end':8}
        self.assertTrue(covered(e,[{'doc_id':'d','start':0,'end':5},{'doc_id':'d','start':5,'end':10}]))
        self.assertFalse(covered(e,[{'doc_id':'d','start':0,'end':4},{'doc_id':'d','start':5,'end':10}]))
        self.assertEqual(evidence_recall([e],[{'doc_id':'other','start':0,'end':10}]),0)
    def test_ndcg_known_order(self):
        self.assertEqual(ndcg([3,2,0],[3,2,0],3),1)
        self.assertLess(ndcg([0,2,3],[3,2,0],3),1)
        self.assertIsNone(ndcg([0],[0],1))
    def fixture(self):
        docs=[{'doc_id':'d','source':'unit test','text':'容量为一百毫升。材质为玻璃。'}]
        qs=[{'question_id':'q','question':'容量','split':'dev','answerable':True,'scope_doc_ids':['d'],
             'review_status':'pending','evidence':[{'doc_id':'d','start':0,'end':8,'quote':'容量为一百毫升。'}]}]
        return docs,qs
    def test_draft_budget_manual_metric_missing(self):
        ds,qs=self.fixture();r=run(ds,qs,CharTokenizer(),sizes=[8,16],ks=[1,3],budget=8)
        self.assertEqual(r['benchmark_status'],'DRAFT_NOT_GOLDEN')
        self.assertIsNone(r['configurations'][0]['metrics']['1']['ndcg_human'])
        self.assertLessEqual(r['configurations'][1]['records'][0]['budget_context_tokens'],8)
    def test_wrong_span_and_split_leakage(self):
        ds,qs=self.fixture();qs[0]['evidence'][0]['quote']='wrong'
        with self.assertRaises(ValueError):validate(ds,qs)
        ds,qs=self.fixture();qs.append(dict(qs[0],question_id='q2',split='test'))
        with self.assertRaises(ValueError):validate(ds,qs)
    def test_manual_grades(self):
        ds,qs=self.fixture();qs[0]['chunk_grades']={'8':{'d:8:0:0':3,'d:8:0:8':0}}
        r=run(ds,qs,CharTokenizer(),sizes=[8],ks=[1])
        self.assertEqual(r['configurations'][0]['metrics']['1']['ndcg_human'],1)


class VectorChunkTests(unittest.TestCase):
    def encoder(self, limit=16):
        from types import SimpleNamespace
        import numpy as np
        def tok(texts, **kwargs):
            def ids(t):return [0]*(len(t)+2)
            return {'input_ids':[ids(t) for t in texts] if isinstance(texts,list) else ids(texts)}
        return SimpleNamespace(model=SimpleNamespace(max_seq_length=limit,tokenizer=tok),
            encode_documents=lambda texts:np.array([[1.,0.] if '容量' in t else [0.,1.] for t in texts]),
            encode_query=lambda q:np.array([[1.,0.]]))
    def test_vector_ranking_and_report(self):
        ds,qs=ChunkTests().fixture()
        r=run(ds,qs,CharTokenizer(),sizes=[8],ks=[1],method='vector',encoder=self.encoder(128))
        self.assertEqual(r['retriever'],'vector')
        self.assertEqual(r['configurations'][0]['records'][0]['retrieved'][0]['start'],0)
        self.assertEqual(r['configurations'][0]['metrics']['1']['evidence_recall'],1)
    def test_special_tokens_must_fit(self):
        ds,qs=ChunkTests().fixture()
        with self.assertRaisesRegex(ValueError,'including special tokens'):
            run(ds,qs,CharTokenizer(),sizes=[8],method='vector',encoder=self.encoder(8))
    def test_query_must_fit(self):
        ds,qs=ChunkTests().fixture()
        with self.assertRaisesRegex(ValueError,'Query exceeds'):
            run(ds,qs,CharTokenizer(),sizes=[8],method='vector',encoder=self.encoder(10))
