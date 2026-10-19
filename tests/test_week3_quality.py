import unittest
from agent.quality import assess_quality, requested_features
from agent.planned_pipeline import run_planned_pipeline
from agent.state import AgentState
from test_week3_tools import registry, product, rank

QUERY = '100元以内防漏的儿童水杯'

def cup(pid, evidence=False):
    p=product(pid)
    p.update(category='儿童水杯',title='防漏儿童水杯' if evidence else '儿童水杯')
    return p

class QualityTests(unittest.TestCase):
    def run_case(self, evidence=False, fail=False):
        products={str(i):cup(str(i),evidence) for i in range(5)}
        # Initial products must match the same current catalog facts; quality evidence
        # comes from additional products, not changing catalog values during a request.
        products.update({'new'+str(i):cup('new'+str(i),True) for i in range(5)})
        def stable_search(a):
            if fail and a.query.startswith('防漏 '):
                from retrieval.vector_search import VectorUnavailable
                raise VectorUnavailable('missing')
            values=[cup(('new' if evidence and a.query.startswith('防漏 ') else '')+str(i),
                        evidence and a.query.startswith('防漏 ')) for i in range(5)]
            return {'results':values,'returned_count':5}
        products.update({str(i):cup(str(i)) for i in range(5)})
        return run_planned_pipeline(QUERY,top_k=5,
            registry=registry(search_products=stable_search,rerank_products=rank),current_catalog=products)

    def test_quality_retry_success(self):
        s=self.run_case(True)
        self.assertEqual(s.status,'completed')
        self.assertGreater(s.retry_count,0)
        self.assertTrue(s.quality_history[-1]['passed'])
        self.assertEqual(len(s.results),5)
        self.assertTrue(all(p.product_id.startswith('new') for p in s.results))
        self.assertIn('¥80.00',s.answer)
        self.assertTrue(s.validation_report.passed)
        self.assertEqual(AgentState.model_validate_json(s.model_dump_json()),s)

    def test_exhaustion_withholds_unsupported(self):
        s=self.run_case()
        self.assertEqual(s.retry_count,2)
        self.assertEqual(s.results,[])
        self.assertEqual(s.status,'completed')
        self.assertIn('不代表全库',s.answer)
        self.assertEqual(s.routing_history[-1]['reason'],'quality_retry_exhausted')

    def test_failure_has_explanation_without_results(self):
        s=self.run_case(fail=True)
        self.assertEqual(s.status,'failed')
        self.assertEqual(s.results,[])
        self.assertEqual(s.answer,s.error.message)

    def test_negation_and_provenance_are_not_evidence(self):
        self.assertEqual(requested_features('不要防漏的水杯'),[])
        p=cup('1');p['sources']=['防漏'];p['description']='不支持防漏'
        self.assertFalse(assess_quality(QUERY,[p])['passed'])
        p['description']='';p['attributes']={'防漏':False}
        self.assertFalse(assess_quality(QUERY,[p])['passed'])
        self.assertTrue(assess_quality('儿童水杯',[p])['passed'])

if __name__=='__main__':unittest.main()
