import asyncio
import json
import unittest
from unittest.mock import patch
from agent.model_registry import model_client,model_info
from agent.qwen import QwenPlusClient
from agent.query_enhancement import analyze_query
from agent.planner import generate_plan
from agent.state import AgentState
from agent.conversation import Conversation
from backend.agent_search import _conversations
from retrieval.llm import LLMUnavailable
from test_query_understanding import request, test_account_fixture

class ModelTests(unittest.TestCase):
    def test_updating_deepseek_preserves_qwen(self):
        import tempfile
        from pathlib import Path
        from retrieval.config import save_deepseek_key,load_config
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env.local'
            path.write_text('QWEN_LLM_API_KEY=qwen-test-key\nQWEN_LLM_MODEL=qwen-plus\n',encoding='utf-8')
            save_deepseek_key('sk-deepseek-test',path)
            values=load_config(path,environ={})
            self.assertEqual(values['QWEN_LLM_API_KEY'],'qwen-test-key')
            self.assertEqual(values['RECALL_LLM_API_KEY'],'sk-deepseek-test')
    def test_qwen_has_independent_empty_key(self):
        with patch('agent.model_registry.load_config',return_value={'RECALL_LLM_API_KEY':'other-secret'}):
            client=model_client('qwen_plus')
        self.assertEqual(client.api_key,'')
        self.assertEqual(client.model,'qwen-plus')
        self.assertFalse(model_info('qwen_plus',client)['configured'])
        with patch('urllib.request.build_opener') as network:
            with self.assertRaises(LLMUnavailable):client._post({})
        network.assert_not_called()

    def test_qwen_payload_for_both_calls(self):
        captured=[]
        intent=analyze_query('100元以内奶锅',mode='rules').intent
        plan=generate_plan('奶锅').model_dump(exclude={'source'})
        def transport(payload):
            captured.append(payload)
            data=plan if len(captured)==1 else intent.model_dump()
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(data,ensure_ascii=False)}}]}
        client=QwenPlusClient('https://example.invalid/chat/completions',api_key='test-secret',transport=transport)
        generate_plan('奶锅',mode='llm',client=client)
        analyze_query('100元以内奶锅',mode='llm',client=client)
        self.assertEqual(len(captured),2)
        for p in captured:
            self.assertEqual(p['model'],'qwen-plus')
            self.assertFalse(p['enable_thinking'])
            self.assertNotIn('thinking',p)
            self.assertEqual(p['response_format'],{'type':'json_object'})

    def test_missing_key_api_no_pipeline_and_rules_work(self):
        with patch('agent.model_registry.load_config',return_value={}),patch('backend.agent_search.run_planned_pipeline') as run:
            status,body=asyncio.run(request('/agent/search',{'query':'奶锅','mode':'llm','llm_model':'qwen_plus'}))
            self.assertEqual(status,503);run.assert_not_called()
        status,body=asyncio.run(request('/agent/search',{'query':'想买点东西','mode':'rules','llm_model':'qwen_plus'}))
        self.assertEqual(status,200);self.assertEqual(body['status'],'clarify');self.assertIsNone(body['llm']['model_id'])

    def test_configured_binding_and_metadata(self):
        client=QwenPlusClient('https://example.invalid/chat/completions',api_key='private-test-key')
        with patch('backend.agent_search.model_client',return_value=client),patch('backend.agent_search.run_planned_pipeline',return_value=AgentState(query='奶锅',status='completed')) as run:
            status,body=asyncio.run(request('/agent/search',{'query':'奶锅','llm_model':'qwen_plus'}))
        self.assertEqual(status,200)
        self.assertIs(run.call_args.kwargs['client'],client)
        self.assertIs(run.call_args.kwargs['planner_client'],client)
        self.assertEqual(body['llm']['model_id'],'qwen-plus')
        self.assertNotIn('private-test-key',json.dumps(body))
        self.assertNotIn('endpoint',body['llm'])

    def test_session_model_change_rejected(self):
        session=Conversation('想买点东西','rules',test_account_fixture()[2]['id'],10,llm_model='default')
        _conversations.add(session)
        status,body=asyncio.run(request('/agent/search',{'query':'奶锅','mode':'rules','llm_model':'qwen_plus','conversation_id':session.conversation_id}))
        self.assertEqual(status,409)
        self.assertEqual(session.rounds,0)
        _conversations.sessions.pop(session.conversation_id,None)
        status,_=asyncio.run(request('/agent/search',{'query':'奶锅','llm_model':'invented'}))
        self.assertEqual(status,422)

if __name__=='__main__':unittest.main()
