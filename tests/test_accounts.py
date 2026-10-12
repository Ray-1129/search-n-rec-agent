import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import app
from agent.accounts import AccountStore, CURRENT_USER, get_store, token_hash
from agent.checkpoint import TaskStore
from agent.user_memory import account_memory
from tools.agent_tools import REGISTRY


class AccountTests(unittest.TestCase):
    def setUp(self):
        from safety_helpers import mock_safety
        self.enterContext(mock_safety())
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {'ACCOUNT_DB_PATH': str(Path(self.tmp.name) / 'accounts.sqlite3')})
        self.env.start(); self.addCleanup(self.env.stop)
        get_store.cache_clear(); self.addCleanup(get_store.cache_clear)
        self.store = get_store()
        self.tasks = TaskStore(Path(self.tmp.name) / 'tasks.sqlite3')
        p = patch('backend.agent_search._tasks', self.tasks); p.start(); self.addCleanup(p.stop)
        self.a = TestClient(app); self.b = TestClient(app)
        self.addCleanup(self.a.close); self.addCleanup(self.b.close)

    def csrf(self, client):
        token = client.get('/auth/csrf').json()['csrf_token']
        client.headers['X-CSRF-Token'] = token

    def register(self, client, name='Alice', password=' secret password '):
        self.csrf(client)
        r = client.post('/auth/register', json=dict(username=name, password=password, password_confirm=password))
        self.assertEqual(r.status_code, 201, r.text)
        client.headers['X-CSRF-Token'] = r.json()['csrf_token']
        return r.json()['user']

    def test_registration_login_hash_session_and_restart(self):
        a = self.register(self.a, ' Alice ')
        self.assertEqual(a['username'], 'Alice')
        self.assertEqual(self.a.get('/auth/me').json()['user'], a)
        self.assertEqual(self.a.get('/auth/me').headers['cache-control'], 'no-store')
        profile = self.a.get('/account/profile').json()
        self.assertFalse(profile['is_synthetic']); self.assertIsNone(profile['preferred_price'])
        cookie = self.a.cookies['agent_session']
        with self.store.connect() as db:
            row = db.execute('SELECT password_hash FROM accounts').fetchone()
            self.assertTrue(row[0].startswith('$argon2id$'))
            self.assertNotIn('secret password', row[0])
            self.assertNotEqual(db.execute('SELECT token_hash FROM sessions').fetchone()[0], cookie)
        self.assertEqual(AccountStore(self.store.path).session(cookie)['id'], a['id'])
        self.csrf(self.b)
        self.assertEqual(self.b.post('/auth/register', json=dict(username='alice', password='abcdefgh', password_confirm='abcdefgh')).status_code, 409)
        self.assertEqual(self.a.post('/auth/logout').status_code, 200)
        self.assertIsNone(self.store.session(cookie)); self.assertEqual(self.a.get('/account/profile').status_code, 401)
        self.csrf(self.a)
        self.assertEqual(self.a.post('/auth/login', json=dict(username='ALICE', password='secret password')).status_code, 401)
        r = self.a.post('/auth/login', json=dict(username='ALICE', password=' secret password '))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['user'], a)
        self.assertIn('HttpOnly', r.headers['set-cookie']); self.assertIn('SameSite=strict', r.headers['set-cookie'])

    def test_validation_never_echoes_password(self):
        self.csrf(self.a)
        for name, password, confirm in [('ab','abcdefgh','abcdefgh'), ('valid','zZ9!','zZ9!'), ('valid','abcdefgh','different'), ('valid','x'*129,'x'*129)]:
            r = self.a.post('/auth/register', json=dict(username=name, password=password, password_confirm=confirm))
            self.assertEqual(r.status_code, 422)
            self.assertNotIn('"input"', r.text)
            self.assertNotIn(password, r.text)

    def test_csrf_authentication_and_secure_cookie(self):
        self.assertEqual(self.a.get('/').status_code, 200)  # follows login redirect
        self.assertEqual(self.a.get('/', follow_redirects=False).status_code, 303)
        self.assertEqual(self.a.post('/agent/search', json={'query':'奶锅'}).status_code, 401)
        self.assertEqual(self.a.post('/auth/register', json={}).status_code, 403)
        self.register(self.a)
        self.assertEqual(self.a.put('/account/profile', json={}, headers={'X-CSRF-Token':'wrong'}).status_code, 403)
        self.assertEqual(self.a.put('/account/profile', json={}, headers={'Origin':'https://evil.example'}).status_code, 403)
        with patch.dict(os.environ, {'AUTH_COOKIE_SECURE':'true'}):
            r = self.a.get('/auth/csrf')
            # Login rotates and marks the session cookie secure.
            r = self.a.post('/auth/login', json=dict(username='Alice', password=' secret password '))
            self.assertIn('Secure', r.headers['set-cookie'])

    def test_expired_session_and_login_limit(self):
        self.register(self.a)
        with self.store.connect() as db:
            db.execute('UPDATE sessions SET expires=0')
        self.assertEqual(self.a.get('/auth/me').status_code, 401)
        self.csrf(self.b)
        for _ in range(10):
            self.assertEqual(self.b.post('/auth/login', json=dict(username='Alice', password='incorrect password')).status_code, 401)
        r = self.b.post('/auth/login', json=dict(username='Alice', password='incorrect password'))
        self.assertEqual(r.status_code, 429); self.assertEqual(r.headers['retry-after'], '900')

    def test_profile_memory_history_and_task_isolation(self):
        a, b = self.register(self.a), self.register(self.b, 'Bob')
        self.assertNotEqual(a['id'], b['id'])
        self.assertEqual(self.a.put('/account/profile', json=dict(preferred_price=[20,100],preferred_material=['PPSU'],recent_categories=['奶瓶'])).status_code, 200)
        self.assertIsNone(self.b.get('/account/profile').json()['preferred_price'])
        self.assertEqual(self.b.put('/account/profile', json={'user_id':a['id']}).status_code, 422)
        note = self.a.post('/account/memories', json={'content':'我喜欢100元以内的PPSU奶瓶'}).json()
        self.assertEqual(self.b.get('/account/memories').json()['items'], [])
        self.assertEqual(self.b.delete('/account/memories/'+note['id']).status_code, 404)
        # No models or API credentials needed: clarification is deterministic.
        r = self.a.post('/agent/search', json=dict(query='想买点东西',mode='rules',user_id=b['id']))
        self.assertEqual(r.status_code, 200, r.text)
        result = r.json(); task = self.tasks.get(result['task_id'])
        self.assertEqual(task['request']['user_id'], a['id'])
        self.assertEqual(self.b.get('/agent/tasks/'+result['task_id']).status_code, 404)
        self.assertEqual(self.b.post('/agent/tasks/'+result['task_id']+'/resume').status_code, 404)
        self.assertEqual(self.b.post('/agent/search', json=dict(query='想买点东西',mode='rules',request_id=result['task_id'])).status_code, 404)
        self.assertEqual(self.b.post('/agent/search', json=dict(query='奶瓶',mode='rules',conversation_id=result['conversation_id'])).status_code, 404)
        self.assertEqual(self.b.get('/account/chats').json()['items'], [])
        chats = self.a.get('/account/chats').json()['items']
        self.assertEqual(chats[0]['messages'][0]['content'], '想买点东西')
        self.assertEqual(chats[0]['messages'][1]['role'], 'assistant')
        reopened = AccountStore(self.store.path)
        self.assertEqual(reopened.chats(a['id']), chats)
        self.assertEqual(len(reopened.memories(a['id'])), 1)
        binding = CURRENT_USER.set(b['id'])
        try:
            self.assertEqual(REGISTRY.invoke('get_user_profile', {'user_id':a['id']}).status, 'failed')
            self.assertFalse(REGISTRY.invoke('get_user_profile', {'user_id':b['id']}).data['user_profile']['is_synthetic'])
        finally: CURRENT_USER.reset(binding)

    def test_memories_feed_only_the_owner_personalization(self):
        from ranking.personalization import personalize
        a, b = self.register(self.a), self.register(self.b, 'Bob')
        self.a.post('/account/memories', json={'content':'我喜欢100元以内的PPSU奶瓶'})
        self.b.put('/account/profile', json=dict(preferred_price=[200,400],preferred_material=['玻璃'],recent_categories=['奶瓶']))
        pa, pb = account_memory(a['id']), account_memory(b['id'])
        products = [dict(product_id='cheap', price=80, category='奶瓶', attributes={'material':'PPSU'},rerank_score=0,rerank_rank=1),
                    dict(product_id='premium',price=300,category='奶瓶',attributes={'material':'玻璃'},rerank_score=0,rerank_rank=2)]
        self.assertEqual(personalize(products, pa, 1)[0]['product_id'], 'cheap')
        self.assertEqual(personalize(products, pb, 1)[0]['product_id'], 'premium')
        self.assertEqual(pb['long_term_memory'], [])
        self.a.delete('/account/memories/' + pa['long_term_memory'][0]['id'])
        self.assertEqual(account_memory(a['id'])['long_term_memory'], [])

    def test_profile_validation_and_demo_task_inaccessible(self):
        self.register(self.a)
        for payload in [dict(preferred_price=[100,10]),dict(preferred_price=[-1,100]),dict(preferred_material=[' ']),dict(recent_categories=['x'*81])]:
            self.assertEqual(self.a.put('/account/profile',json=payload).status_code,422)
        self.assertEqual(self.a.post('/account/memories',json={'content':' '}).status_code,422)
        old, _ = self.tasks.create({'query':'demo','user_id':'user_001'}, {})
        self.assertEqual(self.a.get('/agent/tasks/'+old['task_id']).status_code,404)

    def test_complete_search_uses_each_account_profile(self):
        from test_week3_tools import product
        a, b = self.register(self.a), self.register(self.b, 'Bob')
        self.a.put('/account/profile',json=dict(preferred_price=[0,100],preferred_material=['304'],recent_categories=['辅食奶锅']))
        self.b.put('/account/profile',json=dict(preferred_price=[200,300],preferred_material=['316L'],recent_categories=['辅食奶锅']))
        products = [product('P'+str(i), 70 if i == 0 else 250) for i in range(5)]
        for p in products[1:]: p['attributes']['material'] = '316L不锈钢'
        def rank(query, items, top_k):
            return [dict(p,rerank_score=0.,rerank_rank=i+1) for i,p in enumerate(items)][:top_k]
        catalog = {p['product_id']:p for p in products}
        with patch('retrieval.hybrid_search.hybrid_search',return_value=products), patch('retrieval.keyword_search.search_by_keyword',return_value=products), patch('ranking.reranker.rerank_products',side_effect=rank), patch('agent.planned_pipeline.catalog',return_value=catalog):
            query = '300元以内的辅食奶锅，不要涂层'
            ra = self.a.post('/agent/search',json=dict(query=query,mode='rules',user_id=b['id'])).json()
            rb = self.b.post('/agent/search',json=dict(query=query,mode='rules',user_id=a['id'])).json()
        self.assertEqual(ra['status'],'completed',ra)
        self.assertEqual(rb['status'],'completed',rb)
        self.assertEqual(ra['user_profile']['user_id'],a['id'])
        self.assertEqual(rb['user_profile']['user_id'],b['id'])
        self.assertEqual(ra['results'][0]['product_id'],'P0')
        self.assertEqual(rb['results'][0]['product_id'],'P1')
        self.assertTrue(all(p['price']<=300 for p in rb['results']))

    def test_changed_profile_prevents_stale_task_resume(self):
        self.register(self.a)
        from agent.checkpoint import dependencies
        binding = CURRENT_USER.set(self.a.get('/auth/me').json()['user']['id'])
        try:
            item,_ = self.tasks.create(dict(query='奶瓶',mode='rules',user_id=CURRENT_USER.get(),top_k=10,planner_mode='rules'),dependencies())
        finally: CURRENT_USER.reset(binding)
        self.a.put('/account/profile',json=dict(preferred_price=[20,100]))
        r = self.a.post('/agent/tasks/'+item['task_id']+'/resume')
        self.assertEqual(r.status_code,409)

    def test_invalid_free_text_memory_does_not_break_profile(self):
        a = self.register(self.a)
        self.a.post('/account/memories',json={'content':'我喜欢100到50元的奶瓶'})
        profile = account_memory(a['id'])
        self.assertIsNone(profile['preferred_price'])


if __name__ == '__main__':
    unittest.main()
