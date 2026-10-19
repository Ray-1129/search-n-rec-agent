import unittest
from evaluation.agent_task3 import normalize_usage, aggregate, make_registry, score, timeout_result, validate_resume
from evaluation.agent_task3_data import build_cases
from tools.agent_tools import catalog
from agent.state import AgentState


class AgentEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products=catalog()
        cls.cases=build_cases(list(cls.products.values()))

    def test_fixed_dataset(self):
        self.assertEqual(len(self.cases),50)
        self.assertEqual(len({c['id'] for c in self.cases}),50)
        self.assertEqual(self.cases,build_cases(list(self.products.values())))
        self.assertTrue(all(c['matching_catalog_count']>=c['minimum_results'] for c in self.cases))

    def test_usage_missing_and_multiple_requests(self):
        events=[{'event':'request','response':{'usage':dict(prompt_tokens=10,completion_tokens=2,total_tokens=12)}},
                {'event':'validation'}, {'event':'request','attempt':2,'response':None},
                {'event':'request','response':{'usage':dict(prompt_tokens=3,completion_tokens=1,total_tokens=4)}}]
        u=normalize_usage(events)
        self.assertEqual(u['total_tokens'],16)
        self.assertEqual(u['coverage'],2/3)
        self.assertTrue(u['error_retry'])
        self.assertIsNone(normalize_usage([{'event':'request'}])['total_tokens'])
        self.assertIsNone(normalize_usage([])['coverage'])

    def test_fault_is_not_incorrect_call_and_state_isolated(self):
        case=next(c for c in self.cases if c['scene']=='timeout');events=[]
        registry=make_registry(case,self.products,events.append)
        state=AgentState(query='推荐奶瓶',status='running')
        from agent.query_enhancement import Intent
        state.intent=Intent(**case['expected_intent'])
        result=registry.invoke('search_products',dict(query='奶瓶',method='hybrid',top_k=150),state)
        self.assertEqual(result.status,'failed')
        marks=score(case,[state.model_dump()],events,self.products)['tool_marks']
        self.assertTrue(marks[0]['correct'])
        self.assertEqual(AgentState(query='新任务').tool_history,[])

    def test_normal_search_is_not_retry(self):
        u=normalize_usage([{'event':'request','attempt':1},{'event':'request','attempt':1}])
        row=dict(score=dict(passed=True,tool_marks=[dict(correct=True)],missing_tools=[]),
                 latency_ms=100,usage=u,recall_retry=False)
        self.assertEqual(aggregate([row])['retry_rate'],0)
        self.assertEqual(aggregate([row])['average_tool_calls'],1)

    def test_injected_invalid_output_and_empty_response(self):
        for scene,status in [('invalid_output','failed'),('empty_response','success')]:
            case=next(c for c in self.cases if c['scene']==scene)
            result=make_registry(case,self.products,lambda e:None).invoke('search_products',dict(query='奶瓶',method='hybrid',top_k=150))
            self.assertEqual(result.status,status)

    def test_timeout_preserves_partial_usage_and_calls(self):
        case=self.cases[0]
        events=[dict(event='request',response={'usage':dict(prompt_tokens=3,completion_tokens=2,total_tokens=5)}),
                dict(event='tool_start',tool='search_products',arguments=dict(query='奶粉',method='hybrid',top_k=150),
                     intent=case['expected_intent'],candidate_ids=[],filtered_ids=[])]
        row=timeout_result(case,events,self.products,.01)
        self.assertFalse(row['score']['passed'])
        self.assertIn('timeout',row['score']['failures'])
        self.assertEqual(row['usage']['total_tokens'],5)
        self.assertEqual(len(row['score']['tool_marks']),1)

    def test_resume_rejects_duplicates_and_changed_sources(self):
        self.assertEqual(validate_resume([{'id':'AE001'}],{'a':'x'},{'sources':{'a':'x'}}),{'AE001'})
        with self.assertRaises(ValueError):validate_resume([{'id':'AE001'}]*2,{},dict(sources={}))
        with self.assertRaises(ValueError):validate_resume([],{'a':'new'},dict(sources={'a':'old'}))

    def test_previous_turn_is_not_graded_against_future_material(self):
        case=self.cases[31]
        early=dict(case['expected_intent'],material='玻璃')
        latest=case['expected_intent']
        def event(intent):
            return dict(event='tool_start',tool='filter_products',arguments=dict(products=[],intent=intent),
                        intent=intent,candidate_ids=[],filtered_ids=[])
        events=[event(early),dict(event='state'),event(latest)]
        marks=score(case,[],events,self.products)['tool_marks']
        self.assertTrue(all(m['correct'] for m in marks))
        events[-1]=event(dict(latest,excluded_materials=['玻璃']))
        self.assertFalse(score(case,[],events,self.products)['tool_marks'][-1]['correct'])


if __name__=='__main__':unittest.main()
