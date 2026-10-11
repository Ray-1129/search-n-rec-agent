import asyncio
import unittest
from unittest.mock import patch
from agent.conversation import Conversation,ConversationStore,merge_reply,TTL_SECONDS
from agent.query_enhancement import analyze_query
from agent.state import AgentState
from agent.planned_pipeline import run_planned_pipeline
from tools.agent_tools import REGISTRY
from backend.agent_search import _conversations
from test_query_understanding import request

class ClarificationTests(unittest.TestCase):
    def setUp(self):_conversations.sessions.clear()
    def post(self,q,cid=None,**kw):
        return asyncio.run(request('/agent/search',dict(query=q,mode='rules',**({'conversation_id':cid} if cid else {}),**kw)))
    def test_prompt_no_search_and_partial_reply(self):
        with patch.object(REGISTRY,'invoke',side_effect=AssertionError('No tools while clarifying')):
            status,a=self.post('想买点东西')
            self.assertEqual(status,200);self.assertEqual(a['status'],'clarify')
            self.assertIn('奶瓶',a['clarification']['options'])
            status,b=self.post('100元以内',a['conversation_id'])
            self.assertEqual(b['status'],'clarify');self.assertEqual(b['retry_count'],0)
            self.assertEqual(b['intent']['price_max'],100)
    def test_ready_resume_and_budget_retained(self):
        _,a=self.post('100元以内想买点东西')
        with patch('backend.agent_search.run_planned_pipeline',return_value=AgentState(query='奶锅',status='completed')) as run:
            status,b=self.post('奶锅',a['conversation_id'])
        effective=run.call_args.args[0]
        intent=analyze_query(effective,mode='rules').intent
        self.assertEqual(intent.category,'辅食奶锅');self.assertEqual(intent.price_max,100)
        self.assertEqual(b['status'],'completed');self.assertIsNone(b['conversation_id'])
        self.assertEqual(len(b['conversation_history']),4)
        self.assertEqual(self.post('奶锅',a['conversation_id'])[0],410)
    def test_corrections_and_unsupported_consent(self):
        session=Conversation('想买点东西，100元以内','rules',None,10)
        merged=merge_reply(session,'奶锅，预算改为150元以内')
        self.assertEqual(analyze_query(merged,mode='rules').intent.price_max,150)
        session=Conversation('奶瓶或者奶锅，100元以内','rules',None,10,reason='category')
        self.assertEqual(analyze_query(merge_reply(session,'奶锅'),mode='rules').intent.status,'ready')
        session=Conversation('500毫升奶瓶','rules',None,10,reason='unsupported')
        self.assertEqual(analyze_query(merge_reply(session,'100元以内'),mode='rules').intent.status,'clarify')
        self.assertEqual(analyze_query(merge_reply(session,'本次不限制容量、尺寸和年龄'),mode='rules').intent.status,'ready')
    def test_out_of_scope_and_no_cross_session(self):
        _,a=self.post('想买点东西');_,b=self.post('50元以内想买点东西')
        self.assertNotEqual(a['conversation_id'],b['conversation_id'])
        _,ended=self.post('笔记本电脑',a['conversation_id'])
        self.assertEqual(ended['status'],'out_of_scope');self.assertEqual(ended['results'],[])
        self.assertEqual(_conversations.get(b['conversation_id']).query,'50元以内想买点东西')
        # Client-supplied user IDs cannot switch the authenticated owner.
        self.assertEqual(self.post('100元以内',b['conversation_id'],user_id='user_001')[0],200)
    def test_expiry_and_limit(self):
        _,a=self.post('想买点东西');cid=a['conversation_id']
        _conversations.get(cid).updated-=TTL_SECONDS+1
        self.assertEqual(self.post('奶锅',cid)[0],410)
        _,a=self.post('想买点东西');cid=a['conversation_id']
        for i in range(5):
            _,a=self.post('100元以内',cid)
        self.assertFalse(a['clarification']['can_reply']);self.assertIsNone(a['conversation_id'])
        self.assertEqual(a['clarification_count'],5)
    def test_llm_context_is_data(self):
        from types import SimpleNamespace
        intent=analyze_query('100元以内奶锅',mode='rules').intent
        captured=[]
        def transport(payload):
            captured.append(payload)
            return {'choices':[{'finish_reason':'stop','message':{'content':intent.model_dump_json()}}]}
        client=SimpleNamespace(model='test',is_deepseek=False,transport=transport)
        history=[{'role':'user','content':'100元以内想买点东西'},{'role':'assistant','content':'哪类商品？'},{'role':'user','content':'奶锅'}]
        result=analyze_query('100元以内想买点东西 奶锅',mode='llm',client=client,conversation=history)
        self.assertEqual(result.intent.price_max,100)
        self.assertIn('clarification_history',captured[0]['messages'][1]['content'])

if __name__=='__main__':unittest.main()
