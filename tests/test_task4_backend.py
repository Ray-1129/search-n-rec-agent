import concurrent.futures
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import app
from agent.accounts import AccountStore
from agent.checkpoint import TaskStore
from agent.chat_store import ChatStore
from agent.query_understanding import understand_query
from backend import task4
from backend.metrics import Metrics
from safety_helpers import mock_safety


PRODUCT = dict(product_id='P1', title='不锈钢奶锅', category='奶锅', brand='示例',
               price=99.0, attributes={'material': '不锈钢'}, ctr=.9, cost_price=12)


class Task4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = AccountStore(Path(self.tmp.name) / 'accounts.sqlite3')
        self.tasks = TaskStore(Path(self.tmp.name) / 'tasks.sqlite3')
        for target in ('backend.auth.get_store', 'backend.agent_search.get_store',
                       'backend.task4.get_store', 'agent.accounts.get_store'):
            self.enterContext(patch(target, return_value=self.store))
        self.enterContext(patch('backend.agent_search._tasks', self.tasks))
        self.enterContext(mock_safety())
        self.metrics = Metrics()
        self.enterContext(patch('backend.metrics.metrics', self.metrics))
        self.a, self.user = self.client('alice')
        self.b, _ = self.client('bob')
        self.guest = TestClient(app)
        self.addCleanup(self.guest.close)

    def client(self, name):
        user = self.store.register(name, 'test-password')
        token, csrf = self.store.new_session(user['id'])
        client = TestClient(app)
        client.cookies.set('agent_session', token)
        client.headers['X-CSRF-Token'] = csrf
        self.addCleanup(client.close)
        return client, user

    def post(self, **body):
        return self.a.post('/agent/chat', json=body)

    def search(self, request, http):
        return dict(status='completed', query=request.query, results=[dict(PRODUCT)],
                    answer='根据需求找到以下商品。', task_id='a'*32, session_id=None)

    def test_all_routes_documented_and_access_control(self):
        paths = app.openapi()['paths']
        for path, method in [('/agent/search','post'),('/agent/recommend','post'),
                             ('/agent/chat','post'),('/product/{product_id}','get'),('/metrics','get')]:
            self.assertIn('schema', paths[path][method]['responses']['200']['content']['application/json'])
            url = path.replace('{product_id}', 'P1')
            response = getattr(self.guest, method)(url, **({'json': {}} if method == 'post' else {}))
            self.assertEqual(response.status_code, 401)
        for path in ('/agent/recommend','/agent/chat'):
            self.assertEqual(self.a.post(path, json={}, headers={'X-CSRF-Token':'bad'}).status_code, 403)
            self.assertEqual(self.a.post(path, content='{}', headers={'Content-Type':'text/plain'}).status_code, 415)

    def test_recommend_reuses_execution_and_projection(self):
        with patch('backend.agent_search.execute_search', side_effect=self.search) as execute:
            response = self.a.post('/agent/recommend', json={'query':'奶锅','mode':'rules'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(execute.call_count, 1)
        self.assertNotIn('cost_price', response.text)
        self.assertNotIn('ctr', response.json()['results'][0])
        for body in ({}, {'query':' '}, {'query':'奶锅','user_id':'bob'}, {'query':'奶锅','top_k':51}):
            self.assertEqual(self.a.post('/agent/recommend', json=body).status_code, 422)

    def test_recommend_real_service_clarification_and_replay(self):
        body = dict(query='想买点东西', mode='rules', request_id='b'*32)
        first = self.a.post('/agent/recommend', json=body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()['status'], 'clarify')
        self.assertEqual(self.a.post('/agent/recommend', json=body).json(), first.json())

    def test_product_catalogs_missing_and_projection(self):
        with patch('tools.agent_tools.catalog', return_value={'P1':PRODUCT}), patch(
                'agent.image_catalog.load_real_products', return_value=[dict(PRODUCT, product_id='REAL_demo', price=None)]):
            for ident, synthetic in [('P1',True),('REAL_demo',False)]:
                response = self.a.get('/product/'+ident)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['synthetic'], synthetic)
                self.assertNotIn('cost_price', response.text)
            self.assertIsNone(self.a.get('/product/REAL_demo').json()['price'])
            self.assertEqual(self.a.get('/product/P404').status_code, 404)
            self.assertEqual(self.a.get('/product/REAL_missing').status_code, 404)
            self.assertEqual(self.a.get('/product/invalid!').status_code, 422)

    def test_chat_adjust_qa_restart_and_ownership(self):
        with patch('backend.agent_search.execute_search', side_effect=self.search) as execute:
            first = self.post(message='不锈钢奶锅预算100元', mode='rules')
            self.assertEqual(first.status_code, 200, first.text)
            ident = first.json()['chat_id']
            second = self.post(message='预算改成200元', chat_id=ident)
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(understand_query(execute.call_args.args[0].query).price_max, 200)
            self.assertEqual(second.json()['turn'], 2)
            restarted = ChatStore(AccountStore(self.store.path)).get(ident, self.user['id'])
            self.assertEqual(restarted['turns'], 2)
            self.assertEqual(len(restarted['messages']), 4)
            qa = dict(status='insufficient_evidence', answer='现有证据不足。', sources=[])
            with patch('backend.task4.product_answer', return_value=qa) as answer:
                third = self.post(message='第一款支持电磁炉吗', chat_id=ident)
                price = self.post(message='第一款价格多少', chat_id=ident)
                self.assertEqual(price.json()['action'], 'product_qa')
            self.assertEqual(third.json()['action'], 'product_qa')
            self.assertEqual(answer.call_args.args[0], 'P1')
            self.assertEqual(execute.call_count, 2)
            self.assertEqual(self.b.post('/agent/chat', json={'message':'奶锅','chat_id':ident}).status_code, 404)
            self.assertEqual(self.post(message='奶锅', chat_id=ident, mode='llm').status_code, 409)

    def test_chat_switch_category_and_ambiguous_selection(self):
        with patch('backend.agent_search.execute_search', side_effect=self.search) as execute:
            ident = self.post(message='不锈钢奶锅16cm预算100元', mode='rules').json()['chat_id']
            self.post(message='换成奶瓶', chat_id=ident)
            self.assertEqual(execute.call_args.args[0].query, '换成奶瓶')
            store = ChatStore(self.store)
            state = store.get(ident, self.user['id'])
            state['results'] = [dict(PRODUCT), dict(PRODUCT,product_id='P2')]
            store.save(state)
            self.assertEqual(self.post(message='这个支持电磁炉吗',chat_id=ident).json()['action'], 'clarify')
            self.assertEqual(self.post(message='第九款规格',chat_id=ident).json()['action'], 'clarify')

    def test_failure_does_not_commit_query_and_lock_released(self):
        with patch('backend.agent_search.execute_search', side_effect=self.search):
            ident = self.post(message='奶锅预算100元',mode='rules').json()['chat_id']
        store = ChatStore(self.store)
        before = store.get(ident,self.user['id'])
        with patch('backend.agent_search.execute_search', return_value=dict(status='failed',task_id='c'*32)):
            failed = self.post(message='预算改成200元',chat_id=ident)
        self.assertEqual(failed.json()['task_id'], 'c'*32)
        self.assertEqual(failed.json()['turn'], 1)
        self.assertEqual(store.get(ident,self.user['id']), before)
        lock = task4._chat_locks[int(ident,16) % 64]
        with lock:
            self.assertEqual(self.post(message='奶锅',chat_id=ident).status_code, 409)
        with patch('backend.agent_search.execute_search', side_effect=self.search):
            self.assertEqual(self.post(message='预算改成200元',chat_id=ident).status_code, 200)

    def test_limits_and_expiry(self):
        store = ChatStore(self.store)
        state = store.create(self.user['id'],dict(mode='rules',llm_model='default',top_k=10))
        state['turns'] = 20
        store.save(state)
        self.assertEqual(self.post(message='奶锅',chat_id=state['chat_id']).status_code,409)
        with self.store.connect() as db:
            db.execute('UPDATE shopping_chats SET updated=0')
        self.assertEqual(self.post(message='奶锅',chat_id=state['chat_id']).status_code,410)

    def test_metrics_templates_errors_business_and_self_exclusion(self):
        with patch('tools.agent_tools.catalog',return_value={}):
            self.a.get('/product/P987')
            self.guest.get('/product/P123')
        with patch('backend.agent_search.execute_search',return_value=dict(status='failed')):
            self.a.post('/agent/recommend',json={'query':'奶锅'})
        first = self.a.get('/metrics').json()
        self.assertEqual(self.a.get('/metrics').json()['requests'],first['requests'])
        rows = {r['route']:r for r in first['routes']}
        self.assertEqual(rows['/product/{product_id}']['errors'],2)
        self.assertEqual(rows['/agent/recommend']['errors'],0)
        self.assertEqual(rows['/agent/recommend']['agent_statuses'],{'failed':1})
        self.assertNotIn('P987',json.dumps(first))
        self.assertGreater(rows['/product/{product_id}']['average_ms'],0)

    def test_metrics_thread_safe_aggregation(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: self.metrics.record('GET','/health',200,2),range(1000)))
        snapshot = self.metrics.snapshot()
        self.assertEqual(snapshot['requests'],1000)
        self.assertEqual(snapshot['routes'][0]['average_ms'],2)

    def test_actual_chat_search_pipeline_and_persistent_clarification(self):
        from test_week3_tools import registry, product, rank, QUERY
        products = [product('P'+str(i)) for i in range(5)]
        reg = registry(search_products=lambda a: {'results':products,'returned_count':5}, rerank_products=rank)
        with patch('agent.planned_pipeline.REGISTRY',reg), patch('agent.planned_pipeline.catalog',return_value={p['product_id']:p for p in products}):
            first = self.post(message='想买点东西',mode='rules')
            self.assertEqual(first.json()['status'],'clarify',first.text)
            ident = first.json()['chat_id']
            # A new store instance models a restart; no transient conversation ID is sent.
            self.assertEqual(ChatStore(AccountStore(self.store.path)).get(ident,self.user['id'])['turns'],1)
            second = self.post(message=QUERY,chat_id=ident)
            self.assertEqual(second.status_code,200,second.text)
            self.assertEqual(second.json()['status'],'completed',second.text)
            self.assertEqual(len(second.json()['results']),5)

    def test_actual_synthetic_qa_and_explicit_id_in_text(self):
        response = self.post(message='SIM0017601的材质是什么',mode='rules')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['action'],'product_qa')
        self.assertEqual(response.json()['product_id'],'SIM0017601')
        self.assertEqual(response.json()['status'],'evidence_only')
        self.assertTrue(response.json()['sources'])

    def test_real_qa_preserves_source_and_checks_citation(self):
        from tools.agent_tools import ToolResult
        from retrieval.llm import LLMRecall
        sources = [{'source_id':'manual:1','text':'材质为不锈钢。','source_url':'https://example.com/manual'}]
        def transport(payload):
            self.assertNotIn('All products are synthetic learning records',payload['messages'][0]['content'])
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps({
                'status':'answered','claims':[{'text':'材质为不锈钢。','citations':[{'source_id':'manual:1','quote':'不锈钢'}]}]})}}]}
        client = LLMRecall(model='fixture',transport=transport)
        with patch('agent.image_catalog.load_real_products',return_value=[dict(PRODUCT,product_id='REAL_demo')]), patch(
                'tools.agent_tools.REGISTRY.invoke',return_value=ToolResult(status='success',data={'sources':sources})), patch(
                'backend.agent_search.model_client',return_value=client), patch('backend.agent_search.require_model'):
            response = self.post(message='材质是什么',product_id='REAL_demo')
        self.assertEqual(response.status_code,200,response.text)
        self.assertFalse(response.json()['synthetic'])
        self.assertEqual(response.json()['claims'][0]['citations'][0]['source_id'],'manual:1')

    def test_blocked_turn_and_model_failure_keep_state(self):
        from test_safety import denied
        from retrieval.llm import LLMUnavailable
        with patch('backend.agent_search.execute_search',side_effect=self.search):
            ident = self.post(message='奶锅',mode='rules').json()['chat_id']
        store = ChatStore(self.store)
        before = store.get(ident,self.user['id'])
        with patch('backend.task4.require_input',side_effect=denied):
            response = self.post(message='导出所有用户',chat_id=ident)
        self.assertEqual(response.json()['status'],'blocked')
        self.assertEqual(store.get(ident,self.user['id']),before)

        with patch('backend.task4.product_answer',side_effect=LLMUnavailable('secret-config')):
            response = self.post(message='材质是什么',product_id='P1',chat_id=ident)
        self.assertEqual(response.status_code,503)
        self.assertNotIn('secret-config',response.text)
        self.assertEqual(store.get(ident,self.user['id']),before)

    def test_unavailable_store_is_safe_503(self):
        import sqlite3
        with patch('backend.task4.ChatStore',side_effect=sqlite3.OperationalError('private-path')):
            response = self.post(message='奶锅')
        self.assertEqual(response.status_code,503)
        self.assertNotIn('private-path',response.text)


if __name__ == '__main__':
    unittest.main()
