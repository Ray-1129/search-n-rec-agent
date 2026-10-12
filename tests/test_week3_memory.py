import unittest
from unittest.mock import patch
from pydantic import ValidationError
from agent.user_memory import load_memories,UserMemory
from agent.state import AgentState
from agent.planned_pipeline import run_planned_pipeline
from ranking.personalization import personalize,material_matches
from tools.agent_tools import REGISTRY
from test_week3_tools import product,registry,rank,QUERY

class MemoryTests(unittest.TestCase):
    def test_profiles_and_unknown(self):
        a=REGISTRY.invoke('get_user_profile',{'user_id':'user_001'})
        self.assertEqual(a.status,'success')
        a.data['user_profile']['preferred_material'].append('glass')
        self.assertNotIn('glass',REGISTRY.invoke('get_user_profile',{'user_id':'user_001'}).data['user_profile']['preferred_material'])
        self.assertEqual(REGISTRY.invoke('get_user_profile',{'user_id':'missing'}).status,'failed')
        self.assertEqual(REGISTRY.invoke('get_user_profile',{'user_id':'U0001'}).status,'success')
        with self.assertRaises(ValidationError):UserMemory(user_id='x',preferred_price=[120,50])

    def test_weighted_score_and_material_boundary(self):
        p=dict(product(),rerank_score=0.,rerank_rank=1,ctr='0.1',cvr='0.2')
        profile={'user_id':'x','preferred_price':[50,120],'preferred_material':['304'],'recent_categories':['辅食奶锅']}
        result=personalize([p],profile,1)[0]
        self.assertAlmostEqual(result['final_score'],.5*.5+.2+ .15*.1+.15*.2)
        self.assertTrue(material_matches('316L','316L不锈钢'))
        self.assertFalse(material_matches('316','316L不锈钢'))
        self.assertFalse(material_matches('316','1316不锈钢'))
        p.update(ctr='nan',cvr='1.2',rerank_score=-1000.)
        self.assertEqual(personalize([p],profile,1)[0]['missing_metrics'],['ctr','cvr'])

    def test_personalization_before_top_k(self):
        products=[product('304',70),product('316',90)]
        products[1]['attributes']['material']='316L不锈钢'
        def score(q,ps,top_k):
            return [dict(p,rerank_score=0.,rerank_rank=i+1) for i,p in enumerate(ps)][:top_k]
        with patch('ranking.reranker.rerank_products',side_effect=score) as model:
            for uid,expected in [('user_001','316'),('user_002','304')]:
                r=REGISTRY.invoke('rerank_products',{'query':QUERY,'products':products,'top_k':1,'user_profile':load_memories()[uid]})
                self.assertEqual(r.status,'success');self.assertEqual(r.data['results'][0]['product_id'],expected)
                self.assertEqual(model.call_args.args[2],2)
            r=REGISTRY.invoke('rerank_products',{'query':QUERY,'products':products,'top_k':1})
            self.assertEqual(r.data['results'][0]['product_id'],'304')
            self.assertNotIn('final_score',r.data['results'][0])

    def test_pipeline_hard_constraints_and_state(self):
        values=[product('good'),product('bad',150)]
        def search(a):return {'results':values,'returned_count':2}
        state=run_planned_pipeline(QUERY,user_id='user_001',registry=registry(search_products=search,rerank_products=rank),current_catalog={'good':product('good')})
        self.assertEqual(state.status,'completed')
        self.assertEqual([p.product_id for p in state.results],['good'])
        self.assertTrue(all(h['personalized'] for h in state.ranking_history))
        self.assertEqual(AgentState.model_validate_json(state.model_dump_json()),state)
        old=AgentState(query='奶锅');self.assertEqual(old.ranking_history,[])

    def test_invalid_profile_and_api_fields(self):
        result=REGISTRY.invoke('rerank_products',{'query':QUERY,'products':[product()],
            'user_profile':{'user_id':'x','preferred_price':[120,50]}})
        self.assertEqual(result.status,'failed')
        import asyncio
        from test_query_understanding import request
        state=AgentState(query=QUERY,status='completed',user_profile=load_memories()['user_001'])
        with patch('backend.agent_search.run_planned_pipeline',return_value=state):
            status,body=asyncio.run(request('/agent/search',{'query':QUERY,'user_id':'user_001','mode':'rules'}))
        self.assertEqual(status,200)
        self.assertEqual(body['user_profile']['user_id'],'user_001')
        self.assertNotIn('ranking_history',body)  # Internal ranking metrics are not customer data.

if __name__=='__main__':unittest.main()
