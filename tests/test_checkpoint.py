import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from agent.checkpoint import TaskStore, TaskConflict, dependencies, run_task, progress
from agent.planned_pipeline import run_planned_pipeline
from test_week3_tools import registry, rank, product, QUERY
from retrieval.vector_search import VectorUnavailable

class Interrupted(BaseException): pass

class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=TaskStore(Path(self.tmp.name)/'tasks.sqlite3')
        self.catalog={'P'+str(i):product('P'+str(i)) for i in range(12)}
    def create(self,query=QUERY):
        return self.store.create(dict(query=query,user_id=None,mode='rules',top_k=10,planner_mode='rules'),dependencies())[0]['task_id']
    def search(self,calls,counts=(2,2,2)):
        def handler(a):
            calls.append((a.query,a.top_k))
            phase=2 if a.top_k==300 else 0 if a.query==QUERY or '无涂层' in a.query else 1
            values=[product('P'+str(i)) for i in range(counts[phase])]
            return dict(results=values,returned_count=len(values))
        return handler
    def test_partial_supplemental_resume_preserves_rrf_and_budget(self):
        calls=[];reg=registry(search_products=self.search(calls),rerank_products=rank)
        def stop(kind,cursor):
            if kind=='search_products' and len(calls)==3:raise Interrupted()
        tid=self.create()
        with self.assertRaises(Interrupted):run_task(self.store,tid,registry=reg,current_catalog=self.catalog,after_commit=stop)
        self.assertEqual(progress(self.store.get(tid))['execution_status'],'interrupted')
        self.store=TaskStore(self.store.path) # new storage instance, simulates service reopen
        with patch('agent.planned_pipeline.generate_plan',side_effect=AssertionError('repeat planning')),patch('agent.planned_pipeline.analyze_query',side_effect=AssertionError('repeat intent')):
            resumed=run_task(self.store,tid,registry=reg,current_catalog=self.catalog)
        baseline=run_planned_pipeline(QUERY,registry=registry(search_products=self.search([]),rerank_products=rank),current_catalog=self.catalog)
        self.assertEqual(resumed.status,'completed')
        self.assertEqual(resumed.retry_count,2)
        self.assertEqual(len(calls),len(set(calls)))
        self.assertEqual(resumed.candidates,baseline.candidates)
        self.assertEqual(resumed.results,baseline.results)
        self.assertEqual(resumed.routing_history,baseline.routing_history)
    def test_failed_call_retried_only_and_failure_history_kept(self):
        calls=[];failed=[False]
        def search(a):
            if not failed[0]:failed[0]=True;raise VectorUnavailable('unavailable')
            return self.search(calls,(5,5,5))(a)
        tid=self.create();reg=registry(search_products=search,rerank_products=rank)
        first=run_task(self.store,tid,registry=reg,current_catalog=self.catalog)
        self.assertEqual(first.status,'failed')
        result=run_task(self.store,tid,registry=reg,current_catalog=self.catalog)
        self.assertEqual(result.status,'completed');self.assertEqual(len(calls),len(set(calls)))
        self.assertEqual(sum(h.status=='failed' for h in result.tool_history),1)
    def test_stage_three_interrupt_skips_profile_and_understanding(self):
        calls=[];profiles=[]
        reg=registry(search_products=self.search(calls,(5,5,5)),rerank_products=rank,
                     get_user_profile=lambda a:profiles.append(a.user_id) or {'user_profile':{'user_id':a.user_id}})
        item,_=self.store.create(dict(query=QUERY,user_id='U0001',mode='rules',top_k=10,planner_mode='rules'),dependencies())
        def stop(kind,cursor):
            if kind=='search_products':raise Interrupted()
        with self.assertRaises(Interrupted):run_task(self.store,item['task_id'],registry=reg,current_catalog=self.catalog,after_commit=stop)
        result=run_task(self.store,item['task_id'],registry=reg,current_catalog=self.catalog)
        self.assertEqual(result.status,'completed');self.assertEqual(profiles,['U0001'])
        self.assertEqual(len(calls),len(set(calls)))
    def test_claim_idempotence_and_invalid_dependencies(self):
        tid=self.create();item=self.store.get(tid)
        again,created=self.store.create(item['request'],dependencies(),tid)
        self.assertFalse(created)
        with self.assertRaises(TaskConflict):self.store.create({'query':'different'},dependencies(),tid)
        with self.assertRaises(TaskConflict):self.store.claim(tid,{'version':999})
        self.store.claim(tid,dependencies())
        with self.assertRaises(TaskConflict):self.store.claim(tid,dependencies())
    def test_terminal_business_states_not_resumable(self):
        for query,status in [('想买点东西','clarify'),('今天是什么日子','out_of_scope')]:
            tid=self.create(query);state=run_task(self.store,tid)
            self.assertEqual(state.status,status);self.assertFalse(progress(self.store.get(tid))['resumable'])
            with self.assertRaises(TaskConflict):run_task(self.store,tid)
    def test_invalid_final_results_block_resume(self):
        tid=self.create();state=run_task(self.store,tid,registry=registry(search_products=self.search([],(5,5,5)),rerank_products=rank),current_catalog={})
        self.assertEqual(state.status,'failed');self.assertEqual(state.results,[])
        self.assertEqual(self.store.get(tid)['execution_status'],'blocked')
    def test_quality_retry_resume(self):
        from test_week3_quality import cup
        calls=[]
        catalog={str(i):cup(str(i)) for i in range(5)}
        catalog.update({'new'+str(i):cup('new'+str(i),True) for i in range(5)})
        def search(a):
            calls.append((a.query,a.top_k))
            evidence=a.query.startswith('防漏 ')
            values=[cup(('new' if evidence else '')+str(i),evidence) for i in range(5)]
            return dict(results=values,returned_count=5)
        reg=registry(search_products=search,rerank_products=rank)
        tid=self.create('100元以内防漏的儿童水杯')
        def stop(kind,cursor):
            if kind=='search_products' and calls[-1][0].startswith('防漏 '):raise Interrupted()
        with self.assertRaises(Interrupted):run_task(self.store,tid,registry=reg,current_catalog=catalog,after_commit=stop)
        result=run_task(self.store,tid,registry=reg,current_catalog=catalog)
        self.assertEqual(result.status,'completed');self.assertEqual(result.retry_count,1)
        self.assertTrue(result.quality_history[-1]['passed'])
        self.assertEqual(len(calls),len(set(calls)))

    def test_no_secret_in_fingerprint(self):
        class Client:
            provider='p';model='m';endpoint='https://example.com';api_key='sk-secret';request_options={}
        text=str(dependencies(Client()))
        self.assertNotIn('sk-secret',text)

if __name__=='__main__':unittest.main()
