import asyncio,json,unittest
from unittest.mock import patch
from test_query_understanding import request, test_account_fixture
from agent.state import AgentState
from tools.agent_tools import ToolError
class UserInterfaceTests(unittest.TestCase):
    def test_invalid_input(self):
        for data in ({'query':' '},{'query':'奶锅','mode':'bad'},{'query':'奶锅','top_k':True}):
            status,body=asyncio.run(request('/agent/search',data))
            self.assertEqual(status,422)
    def test_clarify_and_out_of_scope(self):
        for q,state in [('想买点东西','clarify'),('今天是什么日子','out_of_scope')]:
            status,body=asyncio.run(request('/agent/search',{'query':q,'mode':'rules'}))
            self.assertEqual(status,200);self.assertEqual(body['status'],state)
            self.assertEqual(body['results'],[]);self.assertTrue(body['message'])
    def test_failure_and_no_internal_candidates(self):
        s=AgentState(query='奶锅',status='failed',error=ToolError(code='x',message='暂时不可用'))
        with patch('backend.agent_search.run_planned_pipeline',return_value=s):
            status,body=asyncio.run(request('/agent/search',{'query':'奶锅'}))
        self.assertEqual(status,200);self.assertEqual(body['status'],'failed')
        self.assertNotIn('candidates',body);self.assertEqual(body['results'],[])
    def test_default_live_mode_and_consistent_binding(self):
        s=AgentState(query='奶锅',status='completed')
        with patch('backend.agent_search.run_planned_pipeline',return_value=s) as run:
            asyncio.run(request('/agent/search',{'query':' 奶锅 '}))
        self.assertEqual(run.call_args.args,('奶锅',test_account_fixture()[2]['id'],'llm',10))
        self.assertEqual(run.call_args.kwargs['planner_mode'],'llm')
        self.assertIs(run.call_args.kwargs['client'],run.call_args.kwargs['planner_client'])
