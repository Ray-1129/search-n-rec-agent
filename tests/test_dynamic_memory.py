import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from agent.accounts import AccountStore, CURRENT_USER, get_store
from agent.dynamic_memory import MemoryStore, Candidate, Extraction, DAY, weight, snapshot, extract
from ranking.personalization import preference_features, personalize
from retrieval.vector_search import MODEL_ID, MODEL_REVISION


class DynamicMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.store = AccountStore(Path(self.tmp.name)/'accounts.sqlite3')
        self.a = self.store.register('Alice','password-a')['id']
        self.b = self.store.register('Bob','password-b')['id']
        self.mem = MemoryStore(self.store)
        p = patch('agent.accounts.get_store',return_value=self.store);p.start();self.addCleanup(p.stop)
        self.now = 20000 * DAY

    def candidate(self, scope='recent', value='PPSU', polarity=1, dimension='material', category='奶瓶', quote='喜欢PPSU奶瓶'):
        return Candidate(category=category,dimension=dimension,value=value,polarity=polarity,scope=scope,quote=quote)

    def record(self, candidate=None, user=None, now=None, session=None, content=None):
        candidate = candidate or self.candidate()
        now = self.now if now is None else now
        message = self.mem.record_message(user or self.a,uuid4().hex,content or candidate.quote,session,now=now)
        job = self.mem.claim('worker',now=now,kind='extract')
        self.assertEqual(job['entity_id'],message['id'])
        self.assertTrue(self.mem.apply(job,Extraction(candidates=[candidate]),now=now))
        return message

    def test_session_duplicates_and_promotion_require_independent_dates(self):
        first = self.record()
        self.record(session=first['session_id'],now=self.now+1)
        item = self.mem.preferences(self.a,self.now+1)[0]
        self.assertEqual(len(item['evidence']),1);self.assertEqual(item['last_seen'],self.now)
        self.record(now=self.now+100)
        self.assertEqual(self.mem.preferences(self.a,self.now+100)[0]['kind'],'recent')
        self.record(now=self.now+DAY)
        item = self.mem.preferences(self.a,self.now+DAY)[0]
        self.assertEqual(item['kind'],'stable');self.assertEqual(len(item['evidence']),3)
        self.assertEqual(self.mem.preferences(self.b,self.now+DAY),[])

    def test_same_date_three_sessions_not_stable(self):
        for n in range(3):self.record(now=self.now+n)
        self.assertEqual(self.mem.preferences(self.a,self.now+3)[0]['kind'],'recent')

    def test_task_gift_irrelevant_and_budget_are_not_long_term(self):
        self.record(self.candidate(scope='task',dimension='price',value=[0,100],quote='这次预算100元以内'))
        self.record(self.candidate(scope='gift',quote='给朋友买PPSU奶瓶'))
        self.record(self.candidate(scope='recent',quote='给朋友买PPSU奶瓶'))
        self.record(self.candidate(scope='recent',dimension='price',value=[0,100],quote='100元以内的奶瓶'))
        self.assertEqual(self.mem.preferences(self.a,self.now),[])

    def test_original_quote_validation(self):
        message = self.mem.record_message(self.a,uuid4().hex,'今天星期几',context=[{'role':'assistant','content':'喜欢PPSU奶瓶'}],now=self.now)
        job = self.mem.claim('worker',now=self.now,kind='extract')
        with self.assertRaises(ValueError):self.mem.apply(job,Extraction(candidates=[self.candidate()]),now=self.now)
        self.assertEqual(self.mem.preferences(self.a,self.now),[])

    def test_explicit_correction_and_weak_event_cannot_refresh_it(self):
        self.record(self.candidate(scope='explicit'))
        self.record(now=self.now+DAY)
        self.assertEqual(self.mem.preferences(self.a,self.now+DAY)[0]['last_seen'],self.now)
        self.record(self.candidate(scope='correction',polarity=-1,quote='以后不买PPSU奶瓶'),now=self.now+2*DAY)
        item=self.mem.preferences(self.a,self.now+2*DAY)[0]
        self.assertEqual(item['polarity'],-1);self.assertEqual(item['kind'],'explicit')
        self.record(now=self.now+3*DAY)
        self.assertEqual(self.mem.preferences(self.a,self.now+3*DAY)[0]['last_seen'],self.now+2*DAY)

    def test_price_scopes_remain_separate(self):
        self.record(self.candidate(scope='explicit',dimension='price',value=[0,100],quote='平时奶瓶预算100元以内'))
        self.record(self.candidate(scope='explicit',dimension='price',value=[200,500],category='辅食奶锅',quote='平时奶锅预算200到500元'))
        values={p['category']:p['value'] for p in self.mem.preferences(self.a,self.now)}
        self.assertEqual(values,{'奶瓶':[0,100],'辅食奶锅':[200,500]})

    def test_decay_expiry_and_cleanup(self):
        self.record()
        item=self.mem.preferences(self.a,self.now)[0]
        self.assertEqual(weight(item,self.now+14*DAY),.5)
        self.assertEqual(weight(item,self.now+28*DAY),.25)
        self.assertEqual(self.mem.preferences(self.a,self.now+30*DAY),[])
        self.assertEqual(self.mem.expire(self.now+30*DAY),1)
        self.assertEqual(self.mem.preferences(self.a,self.now+30*DAY,True)[0]['status'],'expired')

    def test_deleted_evidence_and_pending_jobs_cannot_recreate_memory(self):
        self.record()
        item=self.mem.preferences(self.a,self.now)[0]
        self.mem.record_message(self.a,uuid4().hex,'喜欢PPSU奶瓶',now=self.now+1)
        job=self.mem.claim('worker',now=self.now+1,kind='extract')
        self.mem.delete(self.a,item['id'],now=self.now+2)
        self.mem.apply(job,Extraction(candidates=[self.candidate()]),now=self.now+3)
        self.assertEqual(self.mem.preferences(self.a,self.now+3),[])
        self.record(now=self.now+4)
        self.assertEqual(len(self.mem.preferences(self.a,self.now+4)),1)
        self.assertEqual(len(self.mem.preferences(self.a,self.now+4)[0]['evidence']),1)

    def test_pause_cancels_running_jobs_and_does_not_backfill(self):
        self.mem.record_message(self.a,uuid4().hex,'喜欢PPSU奶瓶',now=self.now)
        job=self.mem.claim('worker',now=self.now,kind='extract')
        self.mem.set_enabled(self.a,False)
        self.assertFalse(self.mem.apply(job,Extraction(candidates=[self.candidate()]),now=self.now+1))
        self.mem.record_message(self.a,uuid4().hex,'喜欢PPSU奶瓶',now=self.now+2)
        self.mem.set_enabled(self.a,True)
        self.assertIsNone(self.mem.claim('worker',now=self.now+3,kind='extract'))
        self.record(now=self.now+4)
        self.assertEqual(len(self.mem.preferences(self.a,self.now+4)),1)

    def test_lease_recovery_stale_worker_and_bounded_retries(self):
        self.mem.record_message(self.a,uuid4().hex,'喜欢PPSU奶瓶',now=self.now)
        old=self.mem.claim('old',now=self.now,kind='extract',lease=1)
        new=self.mem.claim('new',now=self.now+2,kind='extract')
        self.assertFalse(self.mem.apply(old,Extraction(candidates=[self.candidate()]),now=self.now+2))
        self.mem.fail(new,RuntimeError('secret transcript'),now=self.now+2)
        with self.store.connect() as db:
            r=db.execute('SELECT * FROM memory_jobs WHERE id=?',(new['id'],)).fetchone()
            self.assertEqual(r['error'],'RuntimeError');self.assertEqual(r['available'],self.now+122)
        job=self.mem.claim('new',now=self.now+122,kind='extract')
        self.mem.fail(job,RuntimeError(),now=self.now+122)
        job=self.mem.claim('new',now=self.now+722,kind='extract')
        self.mem.fail(job,RuntimeError(),now=self.now+722)
        self.assertIsNone(self.mem.claim('new',now=self.now+5000,kind='extract'))

    def test_vector_scope_version_semantic_rerank_and_fallback(self):
        self.record()
        item=self.mem.preferences(self.a,self.now)[0]
        job=self.mem.claim('worker',now=self.now,kind='vector')
        self.assertTrue(self.mem.save_vector(job,[1,0],MODEL_ID,MODEL_REVISION,'奶瓶PPSU',now=self.now))
        encoder=SimpleNamespace(encode_query=lambda q:np.array([[1,0]],dtype=np.float32))
        items, retrieved=self.mem.retrieve(self.a,'奶瓶',self.now,encoder)
        self.assertEqual(retrieved[0]['id'],item['id'])
        self.assertEqual(self.mem.retrieve(self.b,'奶瓶',self.now,encoder),([],[]))
        self.assertEqual(self.mem.retrieve(self.a,'奶锅',self.now,encoder),([],[]))
        broken=SimpleNamespace(encode_query=lambda q:(_ for _ in ()).throw(RuntimeError()))
        self.assertEqual(len(self.mem.retrieve(self.a,'奶瓶',self.now,broken)[0]),1)
        self.mem.delete(self.a,item['id'],self.now+1)
        self.assertEqual(self.mem.retrieve(self.a,'奶瓶',self.now+2,encoder),([],[]))

    def test_snapshot_ignores_new_evidence_but_rejects_delete_expire_and_manual_change(self):
        self.record()
        profile=snapshot(self.store,self.a,'奶瓶',self.now)
        self.record(now=self.now+DAY)
        self.mem.validate_snapshot(self.a,profile,self.now+DAY)
        item=self.mem.preferences(self.a,self.now+DAY)[0]
        self.mem.delete(self.a,item['id'],self.now+DAY+1)
        with self.assertRaises(ValueError):self.mem.validate_snapshot(self.a,profile,self.now+DAY+2)

    def test_decay_changes_single_memory_score_negative_and_manual_override(self):
        self.record()
        product=dict(product_id='P',category='奶瓶',brand='贝亲',price=80,attributes={'material':'PPSU'},rerank_score=0,rerank_rank=1)
        early=snapshot(self.store,self.a,'奶瓶',self.now)
        late=snapshot(self.store,self.a,'奶瓶',self.now+14*DAY)
        score1=preference_features(product,early)[0];score2=preference_features(product,late)[0]
        self.assertGreater(score1,score2);self.assertGreater(score2,.5)
        self.record(self.candidate(scope='correction',polarity=-1,quote='以后不买PPSU奶瓶'),now=self.now+DAY)
        negative=snapshot(self.store,self.a,'奶瓶',self.now+DAY)
        self.assertLess(preference_features(product,negative)[0],.5)
        self.store.save_profile(self.a,dict(preferred_price=None,preferred_material=['PPSU'],recent_categories=[]))
        manual=snapshot(self.store,self.a,'奶瓶',self.now+DAY)
        self.assertGreater(preference_features(product,manual)[0],.5)

    def test_confirmation_is_category_specific_and_does_not_expire(self):
        self.record()
        item=self.mem.preferences(self.a,self.now)[0]
        self.mem.confirm(self.a,item['id'],self.now)
        confirmed=self.mem.preferences(self.a,self.now+1000*DAY)[0]
        self.assertEqual(confirmed['kind'],'manual');self.assertEqual(confirmed['time_weight'],1)
        with self.assertRaises(KeyError):self.mem.confirm(self.b,item['id'],self.now)
        with self.assertRaises(KeyError):self.mem.delete(self.b,item['id'],self.now)

    def test_message_replay_and_session_ownership(self):
        msg=self.record()
        self.mem.record_message(self.a,msg['id'],msg['content'],now=self.now)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM memory_jobs WHERE kind='extract'").fetchone()[0],1)
        with self.assertRaises(KeyError):self.mem.record_message(self.b,uuid4().hex,'奶瓶',msg['session_id'],now=self.now)
        with self.assertRaises(ValueError):self.mem.record_message(self.a,uuid4().hex,'奶瓶',msg['session_id'],now=self.now+1800)

    def test_llm_schema_evidence_and_no_assistant_evidence(self):
        message=dict(content='喜欢PPSU奶瓶',context='[]')
        captured=[]
        def transport(payload):
            captured.append(payload)
            return {'choices':[{'finish_reason':'stop','message':{'content':Extraction(candidates=[self.candidate()]).model_dump_json()}}]}
        client=SimpleNamespace(model='test',is_deepseek=False,check_configuration=lambda:None,transport=transport)
        self.assertEqual(len(extract(message,client).candidates),1)
        self.assertIn('NEW_USER_MESSAGE',captured[0]['messages'][1]['content'])
        with self.assertRaises(Exception):extract(dict(content='今天星期几',context='[]'),client)

    def test_migration_backup_and_restart_persistence(self):
        self.record()
        with self.store.connect() as db:db.execute('PRAGMA user_version=0')
        reopened=AccountStore(self.store.path)
        self.assertTrue(list(self.store.path.parent.glob('*.bak')))
        self.assertEqual(len(MemoryStore(reopened).preferences(self.a,self.now)),1)

    def test_explicit_upgrade_and_correction_in_one_session(self):
        message=self.record()
        self.record(self.candidate(scope='explicit',quote='我一直喜欢PPSU奶瓶'),session=message['session_id'],now=self.now+1)
        self.assertEqual(self.mem.preferences(self.a,self.now+1)[0]['kind'],'explicit')
        self.record(self.candidate(scope='correction',polarity=-1,quote='以后不买PPSU奶瓶'),session=message['session_id'],now=self.now+2)
        item=self.mem.preferences(self.a,self.now+2)[0]
        self.assertEqual(item['polarity'],-1)
        self.assertEqual(item['evidence'][0]['quote'],'以后不买PPSU奶瓶')

    def test_worker_binds_owner_and_vector_failure_retains_structured_memory(self):
        from tools.memory_worker import Worker
        self.mem.record_message(self.a,uuid4().hex,'喜欢PPSU奶瓶')
        observed=[]
        def extractor(message):
            observed.append(CURRENT_USER.get())
            return Extraction(candidates=[self.candidate()])
        worker=Worker(self.store,extractor,lambda:(_ for _ in ()).throw(RuntimeError('private-message')))
        self.assertTrue(worker.once());self.assertEqual(observed,[self.a]);self.assertIsNone(CURRENT_USER.get())
        self.assertTrue(worker.once());self.assertEqual(len(self.mem.preferences(self.a)),1)
        with self.store.connect() as db:
            job=db.execute("SELECT * FROM memory_jobs WHERE kind='vector'").fetchone()
            self.assertEqual(job['error'],'RuntimeError');self.assertEqual(job['status'],'pending')

    def test_stale_vector_and_expired_snapshot_are_rejected(self):
        self.record()
        profile=snapshot(self.store,self.a,'奶瓶',self.now)
        job=self.mem.claim('worker',now=self.now,kind='vector')
        self.record(now=self.now+1)
        self.assertFalse(self.mem.save_vector(job,[1,0],MODEL_ID,MODEL_REVISION,'test',self.now+1))
        with self.assertRaises(ValueError):self.mem.validate_snapshot(self.a,profile,self.now+30*DAY)


class MemoryApiTests(unittest.TestCase):
    from test_accounts import AccountTests
    setUp = AccountTests.setUp
    register = AccountTests.register
    csrf = AccountTests.csrf

    def test_message_identity_idempotent_followup_and_management(self):
        a=self.register(self.a);b=self.register(self.b,'Bob')
        body=dict(query='想买点东西',mode='rules',request_id=uuid4().hex)
        first=self.a.post('/agent/search',json=body).json()
        self.assertEqual(first,self.a.post('/agent/search',json=body).json())
        second=self.a.post('/agent/search',json=dict(query='100元以内',mode='rules',conversation_id=first['conversation_id'],session_id=first['session_id'])).json()
        self.assertEqual(first['session_id'],second['session_id']);self.assertNotEqual(first['message_id'],second['message_id'])
        with self.store.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM user_messages').fetchone()[0],2)
        mem=MemoryStore(self.store)
        message=mem.record_message(a['id'],uuid4().hex,'我一直喜欢PPSU奶瓶')
        # Process API-generated no-evidence messages, then the explicit preference.
        while True:
            job=mem.claim('test',kind='extract')
            if not job:break
            candidates=[Candidate(category='奶瓶',dimension='material',value='PPSU',scope='explicit',quote=message['content'])] if job['entity_id']==message['id'] else []
            mem.apply(job,Extraction(candidates=candidates))
        item=self.a.get('/account/inferred-memories').json()['items'][0]
        self.assertEqual(self.b.post('/account/inferred-memories/'+item['id']+'/confirm').status_code,404)
        self.assertEqual(self.b.delete('/account/inferred-memories/'+item['id']).status_code,404)
        self.assertEqual(self.a.post('/account/inferred-memories/'+item['id']+'/confirm').status_code,200)
        self.assertEqual(self.a.put('/account/memory-settings',json={'enabled':False}).status_code,200)
        self.assertFalse(self.a.get('/account/memory-settings').json()['enabled'])
        self.assertEqual(self.a.delete('/account/inferred-memories/'+item['id']).status_code,200)


if __name__=='__main__':unittest.main()
