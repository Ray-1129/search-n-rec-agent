import unittest
from agent.planned_pipeline import run_planned_pipeline
from agent.state import AgentState
from agent.routing import retry_tasks,decide_route
from agent.query_enhancement import analyze_query
from retrieval.vector_search import VectorUnavailable
from test_week3_tools import registry,rank,product,QUERY
class RoutingTests(unittest.TestCase):
    def run_case(self,counts,fail=False):
        calls=[]
        def search(a):
            phase=0 if a.query==QUERY or '无涂层' in a.query else 1
            if a.top_k==300:phase=2
            calls.append((a.query,a.top_k))
            if fail and phase==1:raise VectorUnavailable('missing')
            values=[product('P'+str(i)) for i in range(counts[phase])]
            return {'results':values,'returned_count':len(values)}
        s=run_planned_pipeline(QUERY,registry=registry(search_products=search,rerank_products=rank),
            current_catalog={'P'+str(i):product('P'+str(i)) for i in range(12)})
        return s,calls
    def test_enough_no_retry(self):
        s,c=self.run_case([5,8,10]);self.assertEqual(s.retry_count,0);self.assertEqual(len(s.results),5)
        self.assertEqual(s.routing_history[-1]['action'],'rerank')
    def test_first_retry_succeeds(self):
        s,c=self.run_case([2,5,10]);self.assertEqual(s.retry_count,1);self.assertEqual(len(s.results),5)
        self.assertEqual(s.search_rounds[-1]['qualified_count'],5)
        self.assertEqual(len(c),len(set(c)))
        self.assertEqual(AgentState.model_validate_json(s.model_dump_json()),s)
    def test_second_retry_and_no_duplicate_votes(self):
        s,c=self.run_case([2,2,2]);self.assertEqual(s.retry_count,2);self.assertEqual(s.status,'completed')
        self.assertEqual(len(s.results),2);self.assertEqual(len(c),len(set(c)))
        # Each route appears once in the fused provenance, even after depth replacement.
        self.assertTrue(all(len(p.sources)==len(set(p.sources)) for p in s.candidates))
        self.assertEqual(s.routing_history[-1]['reason'],'retry_limit')
    def test_zero(self):
        s,c=self.run_case([0,0,0]);self.assertEqual(s.retry_count,2);self.assertEqual(s.results,[])
        self.assertEqual(s.step_history[4].status,'skipped');self.assertTrue(s.validation_report.passed)
        self.assertEqual(s.routing_history[-1]['action'],'finish_empty')
    def test_retry_failure_preserves_prior(self):
        s,c=self.run_case([2,5,10],True);self.assertEqual(s.status,'failed');self.assertEqual(s.retry_count,1)
        self.assertEqual(len(s.filtered_candidates),2);self.assertEqual(s.results,[])
        self.assertEqual(s.search_rounds[-1]['status'],'failed')
        self.assertEqual(s.routing_history[-1]['action'],'stop')
    def test_stops_and_default_isolation(self):
        a=run_planned_pipeline('今天是什么日子');b=run_planned_pipeline('想买点东西')
        self.assertEqual(a.retry_count,0);self.assertEqual(b.retry_count,0)
        self.assertEqual(a.routing_history[-1]['action'],'stop');self.assertEqual(a.search_rounds,[])
        old=AgentState(query='奶锅');self.assertEqual(old.routing_history,[])
        a.routing_history.append({'x':1});self.assertNotIn({'x':1},b.routing_history)
    def test_strategy_only_known_conditions(self):
        i=analyze_query(QUERY,mode='rules').intent
        tasks=retry_tasks(i,QUERY,[],'hybrid',set(),1)
        self.assertLessEqual(len(tasks),5);self.assertTrue(all(t['depth']==150 for t in tasks))
        self.assertNotIn('玻璃',' '.join(t['query'] for t in tasks))
        used={(t['query'],t['method'],t['depth']) for t in tasks}
        self.assertFalse(any((t['query'],t['method'],t['depth']) in used for t in retry_tasks(i,QUERY,[],'hybrid',used,1)))
        self.assertEqual(decide_route('ready',4,2)[0],'rerank')
    def test_hard_filter_all_rounds(self):
        def search(a):
            values=[product('good',80),product('expensive',150),product('coated',80,True)]
            return {'results':values,'returned_count':3}
        s=run_planned_pipeline(QUERY,registry=registry(search_products=search,rerank_products=rank),current_catalog={'good':product('good')})
        self.assertEqual(s.retry_count,2);self.assertEqual([p.product_id for p in s.results],['good'])
        self.assertEqual(s.intent.price_max,100);self.assertFalse(s.intent.coating)
if __name__=='__main__':unittest.main()
