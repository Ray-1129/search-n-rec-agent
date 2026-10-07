import json
import unittest
from unittest.mock import patch
from agent.planner import generate_plan, PlanBody
from agent.planned_pipeline import run_planned_pipeline, validate_results
from agent.state import AgentState
from tools.agent_tools import ProductRecord
from retrieval.llm import LLMRecall, LLMUnavailable
from test_week3_tools import registry, recall, rank, product, QUERY

def client(body=None,finish='stop'):
    if body is None:
        body={'steps':[s.model_dump() for s in generate_plan(QUERY).steps]}
    return LLMRecall(model='fixture',provider='compatible',transport=lambda p:{'choices':[{'finish_reason':finish,
        'message':{'content':json.dumps(body) if not isinstance(body,str) else body}}]})

class PlannerTests(unittest.TestCase):
    def test_six_steps_and_profile(self):
        for user in (None,'U0001'):
            p=generate_plan(QUERY,user)
            self.assertEqual(len(p.steps),6)
            self.assertEqual(p.steps[1].skip,user is None)
        p=generate_plan(QUERY,mode='llm',client=client())
        self.assertEqual(p.source,'llm-json-validated')

    def test_invalid_plans_never_search(self):
        base={'steps':[s.model_dump() for s in generate_plan(QUERY).steps]}
        malformed=[]
        for change in ('missing','order','action','skip','method','profile','extra'):
            b=json.loads(json.dumps(base))
            if change=='missing': b['steps'].pop()
            if change=='order': b['steps'][0],b['steps'][2]=b['steps'][2],b['steps'][0]
            if change=='action': b['steps'][2]['action']='execute_shell'
            if change=='skip': b['steps'][3]['skip']=True
            if change=='method': b['steps'][0]['method']='hybrid'
            if change=='profile': b['steps'][1]['skip']=False
            if change=='extra': b['budget']=1
            malformed.append(b)
        malformed.extend(['```json\n{}\n```','not json'])
        for b in malformed:
            with self.subTest(body=b),patch('agent.planned_pipeline.analyze_query',side_effect=AssertionError('must not execute')):
                s=run_planned_pipeline(QUERY,planner_mode='llm',planner_client=client(b))
                self.assertEqual(s.status,'failed');self.assertEqual(s.tool_history,[])
        s=run_planned_pipeline(QUERY,planner_mode='llm',planner_client=client(finish='length'))
        self.assertEqual(s.error.code,'planning_failed')

    def test_plan_only_and_unavailable(self):
        with patch('agent.planned_pipeline.analyze_query',side_effect=AssertionError('must not understand')):
            s=run_planned_pipeline(QUERY,plan_only=True)
            self.assertEqual(s.status,'initialized')
            self.assertTrue(all(r.status=='pending' for r in s.step_history))
        c=client();c.transport=lambda p:(_ for _ in ()).throw(LLMUnavailable('secret'))
        s=run_planned_pipeline(QUERY,planner_mode='llm',planner_client=c)
        self.assertEqual(s.status,'failed');self.assertIsNone(s.plan)
        self.assertNotIn('secret',s.model_dump_json())

class PlannedExecutionTests(unittest.TestCase):
    def reg(self,**handlers):
        return registry(search_products=recall,vector_search=recall,rerank_products=rank,**handlers)

    def test_methods_and_execution_order(self):
        events=[]
        for method in ('hybrid','bm25','vector'):
            b={'steps':[s.model_dump() for s in generate_plan(QUERY,'U0001').steps]}
            b['steps'][2]['method']=method
            current={p['product_id']:p for p in recall(None)['results']}
            s=run_planned_pipeline(QUERY,'U0001',registry=self.reg(),planner_mode='llm',planner_client=client(b),
                current_catalog=current,on_plan=lambda p:events.append('plan'))
            self.assertEqual(s.status,'completed',s.error)
            self.assertTrue(s.validation_report.passed)
            self.assertEqual(len(s.results),10)
            self.assertTrue(all(r.status=='completed' for r in s.step_history))
            self.assertEqual(s.step_history[2].summary['method'],method)
            self.assertEqual(s.retry_count,0)
            self.assertEqual(AgentState.model_validate_json(s.model_dump_json()),s)
        self.assertEqual(events,['plan']*3)

    def test_skips_and_empty_results(self):
        s=run_planned_pipeline('今天是什么日子')
        self.assertEqual(s.status,'out_of_scope')
        self.assertEqual(s.step_history[0].status,'completed')
        self.assertTrue(all(r.status=='skipped' for r in s.step_history[1:]))
        s=run_planned_pipeline('想买点东西')
        self.assertEqual(s.status,'clarify')
        s=run_planned_pipeline(QUERY,registry=registry(search_products=lambda a:{'results':[],'returned_count':0}))
        self.assertEqual(s.status,'completed')
        self.assertEqual(s.step_history[1].status,'skipped')
        self.assertEqual(s.step_history[4].status,'skipped')
        self.assertTrue(s.validation_report.passed)

    def test_tool_failure_step_record(self):
        s=run_planned_pipeline(QUERY,'missing')
        self.assertEqual(s.status,'failed')
        self.assertEqual(s.step_history[1].status,'failed')
        self.assertEqual(s.tool_history[-1].status,'failed')
        self.assertIsNotNone(s.intent)
        self.assertTrue(all(r.status=='skipped' for r in s.step_history[2:]))

    def test_invalid_results_withheld(self):
        def bad_rank(a):
            return {'results':[product('outsider')],'returned_count':1,'input_count':len(a.products)}
        reg=registry(search_products=recall,rerank_products=bad_rank)
        s=run_planned_pipeline(QUERY,registry=reg,current_catalog={p['product_id']:p for p in recall(None)['results']})
        self.assertEqual(s.status,'failed');self.assertEqual(s.results,[])
        self.assertEqual(s.error.code,'result_validation_failed')
        self.assertTrue(s.validation_report.rejected_results)
        self.assertEqual(s.step_history[-1].status,'failed')

    def test_validator_duplicate_stale_and_hard_constraints(self):
        from agent.query_enhancement import analyze_query
        s=AgentState(query=QUERY,intent=analyze_query(QUERY,mode='rules').intent,
            filtered_candidates=[ProductRecord(**product())],results=[ProductRecord(**product()),ProductRecord(**product())])
        self.assertFalse(validate_results(s,10,{'P1':product()}).passed)
        s.results=[ProductRecord(**product())]
        for changed in (product(price=150),product(coating=True)):
            self.assertFalse(validate_results(s,10,{'P1':changed}).passed)
        self.assertFalse(validate_results(s,0,{'P1':product()}).passed)
        s.filtered_candidates=[ProductRecord(**product(f'P{i}')) for i in range(51)]
        s.results=[ProductRecord(**product('P50'))]
        self.assertFalse(validate_results(s,10,{'P50':product('P50')}).passed)

    def test_validation_source_failure_withholds_results(self):
        with patch('agent.planned_pipeline.catalog', side_effect=OSError('missing')):
            s=run_planned_pipeline(QUERY,registry=self.reg())
        self.assertEqual(s.status,'failed')
        self.assertEqual(s.results,[])
        self.assertFalse(s.validation_report.passed)
        self.assertTrue(s.validation_report.rejected_results)

    def test_old_state_and_defaults(self):
        s=AgentState.model_validate({'query':QUERY})
        self.assertIsNone(s.plan);self.assertEqual(s.step_history,[])
        a=run_planned_pipeline(QUERY,plan_only=True)
        b=run_planned_pipeline(QUERY,plan_only=True)
        a.step_history[0].status='failed'
        self.assertEqual(b.step_history[0].status,'pending')

if __name__=='__main__':unittest.main()
