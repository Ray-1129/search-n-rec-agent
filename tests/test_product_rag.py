import asyncio,json,unittest
from unittest.mock import patch
from rag.knowledge import product_knowledge,retrieve_evidence
from rag.service import ProductQuestion,answer_product_question
from retrieval.llm import LLMRecall,LLMResponseError
from test_query_understanding import request

class RagTests(unittest.TestCase):
    def req(self,question='材质是什么',mode='llm'):
        return ProductQuestion(product_id='SIM0017601',question=question,mode=mode)
    def client(self,result,finish='stop'):
        def transport(payload):
            self.assertEqual(payload['response_format'],{'type':'json_object'})
            self.assertIn('JSON Schema',payload['messages'][0]['content'])
            return {'choices':[{'finish_reason':finish,'message':{'content':json.dumps(result)}}]}
        return LLMRecall(model='fixture',transport=transport)
    def result(self):
        return {'status':'answered','claims':[{'text':'模拟资料记载的材质为304不锈钢。','citations':[{'source_id':'SIM0017601:attributes.material','quote':'304不锈钢'}]}]}
    def test_real_catalog_retrieval(self):
        docs=retrieve_evidence('SIM0017601','材质是什么')
        self.assertTrue(any(d['field']=='attributes.material' for d in docs))
        self.assertTrue(all(d['product_id']=='SIM0017601' and d['synthetic'] for d in docs))
        self.assertTrue(all(len(d['content_sha256'])==64 for d in docs))
    def test_grounded_answer(self):
        r=answer_product_question(self.req(),self.client(self.result()))
        self.assertEqual(r['status'],'answered')
        self.assertIn('[SIM0017601:attributes.material]',r['answer'])
    def test_fake_quote_or_cross_product_rejected(self):
        for source,quote in [('SIM0004001:attributes.material','304不锈钢'),('SIM0017601:attributes.material','支持电磁炉')]:
            r=self.result();r['claims'][0]['citations'][0]={'source_id':source,'quote':quote}
            with self.assertRaises(LLMResponseError):answer_product_question(self.req(),self.client(r))
    def test_no_evidence_never_calls_model(self):
        c=self.client({});c.transport=lambda _:self.fail('no API call expected')
        with patch('rag.service.retrieve_evidence',return_value=[]):
            r=answer_product_question(self.req(),c)
        self.assertEqual(r['status'],'insufficient_evidence')
    def test_model_abstention(self):
        r=answer_product_question(self.req(),self.client({'status':'insufficient_evidence','claims':[]}))
        self.assertEqual(r['status'],'insufficient_evidence')
        self.assertEqual(r['claims'],[])
    def test_invalid_structure_and_truncation(self):
        for r in [{'status':'answered','claims':[]},{'status':'answered','claims':[{'text':'yes','citations':[]}]}]:
            with self.assertRaises(LLMResponseError):answer_product_question(self.req(),self.client(r))
        with self.assertRaises(LLMResponseError):answer_product_question(self.req(),self.client(self.result(),'length'))
    def test_extractive_is_not_llm(self):
        c=self.client({});c.transport=lambda _:self.fail('no API call expected')
        r=answer_product_question(self.req(mode='extractive'),c)
        self.assertEqual(r['status'],'evidence_only')
        self.assertEqual(r['claims'],[])
    def test_induction_not_invented_in_knowledge(self):
        self.assertFalse(any('电磁炉' in s['text'] for s in product_knowledge('SIM0017601')))
    def test_api(self):
        status,body=asyncio.run(request('/product/ask',{'product_id':'SIM0017601','question':'材质是什么','mode':'extractive'}))
        self.assertEqual(status,200);self.assertTrue(body['sources'])
        self.assertEqual(asyncio.run(request('/product/ask',{'product_id':'missing','question':'材质','mode':'extractive'}))[0],404)
        for payload in [{'question':'材质'}, {'product_id':'SIM0017601','question':' '},{'product_id':'SIM0017601','question':'材质','top_k':True}]:
            self.assertEqual(asyncio.run(request('/product/ask',payload))[0],422)
