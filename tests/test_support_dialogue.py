import unittest
from unittest.mock import patch
import test_safety
from safety_helpers import allowed
from agent.safety import SafetyResult
from agent.conversation import ConversationStore

class SupportTests(unittest.TestCase):
    setUp = test_safety.SafetyApiTests.setUp

    def classify(self, text, *args, **kwargs):
        if kwargs.get('stage', 'input') != 'input': return allowed()
        kind = 'service_issue' if '按钮' in text else 'emotion'
        return SafetyResult(intent='complaint', emotion='negative', risk_flags=[], decision='respond',
                            reason_code='complaint', dialogue_type=kind,
                            response_topic='budget' if '太贵' in text else 'general')

    def test_support_replay_and_resume_never_search_or_learn(self):
        with patch('backend.agent_search._conversations', ConversationStore()), patch('agent.safety.classify', side_effect=self.classify), patch('backend.safety.classify', side_effect=self.classify), patch('backend.agent_search.execute_persisted') as execute, patch('agent.dynamic_memory.MemoryStore.record_message') as memory:
            body = dict(query='什么破系统！', mode='rules', request_id='a'*32)
            r = self.client.post('/agent/search', json=body)
            self.assertEqual(r.status_code, 200, r.text)
            value = r.json()
            self.assertEqual(value['status'], 'responded')
            self.assertIsNone(value['error'])
            self.assertFalse(value['resumable'])
            self.assertEqual(self.client.post('/agent/search', json=body).json(), value)
            self.assertEqual(self.client.post('/agent/tasks/'+value['task_id']+'/resume').json()['status'], 'responded')
            execute.assert_not_called(); memory.assert_not_called()

    def test_budget_context_and_technical_switch(self):
        sessions = ConversationStore()
        with patch('backend.agent_search._conversations', sessions), patch('agent.safety.classify', side_effect=self.classify), patch('backend.safety.classify', side_effect=self.classify):
            value = self.client.post('/agent/search', json=dict(query='刚才推荐的奶瓶都太贵', mode='rules')).json()
            session = sessions.get(value['conversation_id'])
            self.assertEqual(session.query, '奶瓶')
            self.assertTrue(session.transient_only)
            self.assertIn('预算', value['answer'])
            value = self.client.post('/agent/search', json=dict(query='不是商品问题，是按钮没反应', mode='rules', conversation_id=session.conversation_id)).json()
            self.assertEqual(value['status'], 'responded')
            self.assertIn('刷新', value['answer'])
            self.assertNotIn('预算', value['answer'])

    def test_support_to_search_passes_clean_context_and_disables_learning(self):
        from agent.state import AgentState
        from backend.agent_search import execute_persisted as original
        sessions = ConversationStore()
        with patch('backend.agent_search._conversations', sessions), patch('agent.safety.classify', side_effect=self.classify), patch('backend.safety.classify', side_effect=self.classify):
            value = self.client.post('/agent/search', json=dict(query='奶瓶太贵', mode='rules')).json()
        with patch('backend.agent_search._conversations', sessions), patch('agent.safety.classify', side_effect=allowed), patch('backend.safety.classify', side_effect=allowed), patch('backend.agent_search.execute_persisted', wraps=original) as execute, patch('backend.agent_search.run_planned_pipeline', return_value=AgentState(query='奶瓶', user_id=self.user, status='completed')), patch('agent.dynamic_memory.MemoryStore.enqueue') as enqueue:
            r = self.client.post('/agent/search', json=dict(query='150元以内，要玻璃的', mode='rules', conversation_id=value['conversation_id']))
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn('奶瓶', execute.call_args.args[1])
            self.assertNotIn('太贵', str(execute.call_args))
            self.assertFalse(execute.call_args.kwargs['learn'])
            enqueue.assert_not_called()

if __name__ == '__main__': unittest.main()
