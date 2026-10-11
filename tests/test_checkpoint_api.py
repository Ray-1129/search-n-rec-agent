import asyncio
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from agent.checkpoint import TaskStore
from test_query_understanding import request
from test_week3_tools import registry,rank,product,QUERY
from retrieval.vector_search import VectorUnavailable

class CheckpointApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=TaskStore(Path(self.tmp.name)/'tasks.sqlite3')
        self.addCleanup(patch.stopall)
        patch('backend.agent_search._tasks',self.store).start()
        patch('agent.planned_pipeline.catalog',return_value={'P'+str(i):product('P'+str(i)) for i in range(5)}).start()
    def call(self,path,body=None,method='POST'):
        return asyncio.run(request(path,body,method))
    def test_same_request_replay_and_conflict(self):
        data={'query':'想买点东西','mode':'rules','request_id':uuid.uuid4().hex}
        status,first=self.call('/agent/search',data)
        self.assertEqual(status,200)
        with patch('backend.agent_search.execute_persisted',side_effect=AssertionError('duplicate')):
            _,second=self.call('/agent/search',data)
        self.assertEqual(first,second)
        data['query']='今天是什么日子'
        self.assertEqual(self.call('/agent/search',data)[0],409)
        self.assertEqual(self.call('/agent/tasks/'+first['task_id'],method='GET')[0],200)
        self.assertEqual(self.call('/agent/tasks/'+first['task_id']+'/resume')[0],409)
    def test_failure_reopen_resume_and_completed_replay(self):
        fail=[True];calls=[]
        def search(a):
            calls.append((a.query,a.top_k))
            if fail[0]:fail[0]=False;raise VectorUnavailable('unavailable')
            return {'results':[product('P'+str(i)) for i in range(5)],'returned_count':5}
        patch('agent.planned_pipeline.REGISTRY',registry(search_products=search,rerank_products=rank)).start()
        _,first=self.call('/agent/search',{'query':QUERY,'mode':'rules','request_id':uuid.uuid4().hex})
        self.assertTrue(first['resumable']);self.assertEqual(first['status'],'failed')
        patch('backend.agent_search._tasks',TaskStore(self.store.path)).start()
        status,second=self.call('/agent/tasks/'+first['task_id']+'/resume')
        self.assertEqual(status,200);self.assertEqual(second['status'],'completed')
        self.assertEqual(len(second['results']),5)
        total=len(calls)
        self.assertEqual(self.call('/agent/tasks/'+first['task_id']+'/resume')[1],second)
        self.assertEqual(len(calls),total)
    def test_invalidated_checkpoint_explains_restart(self):
        def failed(a):raise VectorUnavailable('unavailable')
        patch('agent.planned_pipeline.REGISTRY',registry(search_products=failed)).start()
        _,first=self.call('/agent/search',{'query':QUERY,'mode':'rules'})
        with patch('agent.checkpoint.dependencies',return_value={'version':999}):
            status,body=self.call('/agent/tasks/'+first['task_id']+'/resume')
        self.assertEqual(status,409);self.assertIn('重新开始',body['detail'])
    def test_unknown_task(self):
        self.assertEqual(self.call('/agent/tasks/'+uuid.uuid4().hex,method='GET')[0],404)

if __name__=='__main__':unittest.main()
