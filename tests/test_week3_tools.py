import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from pydantic import ValidationError
from agent.state import AgentState
from agent.pipeline import run_pipeline
from tools.agent_tools import REGISTRY, ToolRegistry, ProductRecord
from retrieval.vector_search import VectorUnavailable
from retrieval.attribute_filter import rejection_reasons

QUERY = '100元以内的无涂层不锈钢奶锅'

def product(pid='P1', price=80, coating=False):
    return dict(product_id=pid, title='不锈钢奶锅', category='辅食奶锅', brand='模拟',
        price=float(price), attributes={'material': '304不锈钢', 'coating': coating}, score=1.0)

def registry(**handlers):
    return ToolRegistry([replace(s, handler=handlers.get(s.name, s.handler)) for s in REGISTRY.specs.values()])

def recall(args):
    # 60 high ranking but invalid products; qualified products occur beyond them.
    values = [product(f'bad{i}', 150) for i in range(60)] + [product(f'good{i}') for i in range(12)]
    return {'results': values, 'returned_count': len(values)}

def rank(args):
    results = [dict(p.model_dump(), recall_rank=i+1, rerank_rank=i+1, rerank_score=1.0)
               for i,p in enumerate(reversed(args.products))][:args.top_k]
    return {'results': results, 'returned_count': len(results), 'input_count': len(args.products)}

class ToolTests(unittest.TestCase):
    def test_schemas_and_all_tools(self):
        specs = REGISTRY.describe()
        self.assertEqual(len(specs), 7)
        self.assertTrue(all(s['input_schema']['additionalProperties'] is False for s in specs))
        json.dumps(specs)
        from agent.query_enhancement import analyze_query
        intent = analyze_query(QUERY, mode='rules').intent.model_dump()
        cases = {
            'search_products': {'query': QUERY, 'method': 'bm25'},
            'vector_search': {'query': QUERY},
            'get_product_detail': {'product_id': 'SIM0017601'},
            'filter_products': {'products': [product()], 'intent': intent},
            'rerank_products': {'query': QUERY, 'products': [product()]},
            'get_user_profile': {'user_id': 'U0001'},
            'search_product_knowledge': {'product_id': 'SIM0017601', 'question': '材质是什么？'}
        }
        reg = registry(vector_search=lambda a: {'results':[product()], 'returned_count':1},
            rerank_products=rank, search_product_knowledge=lambda a: {'sources':[{'source_id':'s','text':'资料'}], 'candidates':[], 'pipeline':[], 'index':{}})
        for name,args in cases.items():
            with self.subTest(name=name):
                self.assertEqual(reg.invoke(name,args).status, 'success')

    def test_invalid_output_does_not_update_state(self):
        state = AgentState(query=QUERY, candidates=[ProductRecord(**product())])
        reg = registry(search_products=lambda a: {'results': [], 'returned_count': 5})
        result = reg.invoke('search_products', {'query': QUERY}, state, 'candidates')
        self.assertEqual(result.status, 'failed')
        self.assertEqual(state.status, 'failed')
        self.assertEqual(len(state.candidates), 1)
        self.assertEqual(state.tool_history[-1].status, 'failed')

    def test_input_errors(self):
        cases = [('search_products', {'query':' '}), ('search_products', {'query':'奶锅','top_k':True}),
            ('search_products', {'query':'奶锅','api_key':'secret'}),
            ('rerank_products', {'query':'奶锅','products':[product(),product()]}),
            ('search_product_knowledge', {'product_id':'x','question':'q','top_k':4,'candidate_k':2}),
            ('filter_products', {'products':[product(price=-1)],'intent':{}})]
        for name,args in cases:
            with self.subTest(name=name):
                self.assertEqual(REGISTRY.invoke(name,args).error.code, 'invalid_arguments')
        self.assertEqual(REGISTRY.invoke('__import__',{}).error.code,'unknown_tool')

    def test_unknown_ids_and_profile_isolation(self):
        for name,args in [('get_product_detail',{'product_id':'missing'}),
            ('get_user_profile',{'user_id':'missing'}),
            ('search_product_knowledge',{'product_id':'missing','question':'材质'})]:
            self.assertEqual(REGISTRY.invoke(name,args).error.code,'not_found')
        with patch('retrieval.service.get_engine', side_effect=AssertionError('Must not load two tower')):
            a = REGISTRY.invoke('get_user_profile',{'user_id':'U0001'})
            a.data['user_profile']['preferred_brands'].append('changed')
            b = REGISTRY.invoke('get_user_profile',{'user_id':'U0001'})
            self.assertNotIn('changed',b.data['user_profile']['preferred_brands'])
        a = REGISTRY.invoke('get_product_detail',{'product_id':'SIM0017601'})
        a.data['product']['attributes']['material'] = 'changed'
        self.assertNotEqual(REGISTRY.invoke('get_product_detail',{'product_id':'SIM0017601'}).data['product']['attributes']['material'],'changed')

    def test_empty_success_and_safe_errors(self):
        reg = registry(search_products=lambda a: {'results':[], 'returned_count':0})
        self.assertEqual(reg.invoke('search_products',{'query':'奶锅'}).status,'success')
        def unavailable(args):
            raise VectorUnavailable('secret-token')
        reg = registry(vector_search=unavailable)
        state = AgentState(query='奶锅')
        result = reg.invoke('vector_search', {'query':'奶锅'}, state)
        self.assertEqual(result.error.code,'model_unavailable')
        self.assertEqual(state.status,'failed')
        self.assertEqual(state.tool_history[0].error_code,'model_unavailable')
        self.assertNotIn('secret-token',state.model_dump_json())
        state = AgentState(query='奶锅')
        REGISTRY.invoke('search_products', {'query':'奶锅','api_key':'secret'},state)
        self.assertEqual(state.tool_history[0].arguments,{})
        self.assertNotIn('secret',state.model_dump_json())

    def test_no_mutation_and_history_summary(self):
        from agent.query_enhancement import analyze_query
        values = [product()]
        state = AgentState(query=QUERY)
        reg = registry(search_products=lambda a: {'results':values,'returned_count':1})
        reg.invoke('search_products',{'query':QUERY},state,'candidates')
        state.candidates[0].attributes['material'] = 'changed'
        self.assertEqual(values[0]['attributes']['material'],'304不锈钢')
        REGISTRY.invoke('filter_products',{'products':values,'intent':analyze_query(QUERY,mode='rules').intent.model_dump()},state,'filtered_candidates')
        summary = state.tool_history[-1].arguments
        self.assertEqual(summary['product_count'],1)
        self.assertNotIn('products',summary)
        self.assertEqual(values[0],product())

class StatePipelineTests(unittest.TestCase):
    def test_roundtrip_and_separate_defaults(self):
        a,b = AgentState(query='奶锅'),AgentState(query='奶瓶')
        a.warnings.append('a')
        a.candidates.append(ProductRecord(**product()))
        self.assertEqual(b.warnings,[])
        self.assertEqual(b.candidates,[])
        self.assertEqual(AgentState.model_validate_json(a.model_dump_json()),a)
        with self.assertRaises(ValidationError):
            AgentState(query=' ')
        with self.assertRaises(ValidationError):
            a.retry_count=-1

    def test_pipeline_filters_before_truncation(self):
        reg = registry(search_products=recall,rerank_products=rank)
        state=run_pipeline(QUERY,user_id='U0001',registry=reg)
        self.assertEqual(state.status,'completed')
        self.assertEqual(len(state.candidates),72)
        self.assertEqual(len(state.filtered_candidates),12)
        self.assertEqual(len(state.results),10)
        self.assertTrue(all(not rejection_reasons(p.model_dump(),state.intent) for p in state.results))
        self.assertTrue(state.user_profile)
        self.assertEqual(state.retry_count,0)
        self.assertEqual(state.tool_history[-1].arguments['product_count'],12)
        self.assertEqual(AgentState.model_validate_json(state.model_dump_json()),state)
        anonymous=run_pipeline(QUERY,registry=reg)
        self.assertEqual([p.product_id for p in anonymous.results],[p.product_id for p in state.results])
        state.results[0].attributes['material']='changed'
        self.assertNotEqual(anonymous.results[0].attributes['material'],'changed')

    def test_terminal_branches(self):
        def forbidden(args):
            raise AssertionError('Must not search')
        reg=registry(search_products=forbidden)
        for query,status in [('今天是什么日子','out_of_scope'),('想买点东西','clarify')]:
            state=run_pipeline(query,registry=reg)
            self.assertEqual(state.status,status)
            self.assertEqual(state.tool_history,[])
        state=run_pipeline(QUERY,registry=registry(search_products=lambda a:{'results':[], 'returned_count':0}))
        self.assertEqual(state.status,'completed')
        self.assertEqual(state.results,[])
        self.assertEqual(state.tool_history[-1].tool,'filter_products')

    def test_failure_preserves_partial_state(self):
        counter=[0]
        def fail_later(args):
            counter[0]+=1
            if counter[0]==2:
                raise VectorUnavailable('not ready')
            return recall(args)
        state=run_pipeline(QUERY,registry=registry(search_products=fail_later))
        self.assertEqual(state.status,'failed')
        self.assertEqual(len(state.candidates),72)
        self.assertIsNotNone(state.intent)
        self.assertEqual(len(state.tool_history),2)
        self.assertEqual(state.tool_history[-1].status,'failed')
        with self.assertRaises(ValueError):
            REGISTRY.invoke('get_user_profile',{'user_id':'U0001'},state)
        state=run_pipeline(QUERY,user_id='missing')
        self.assertEqual(state.status,'failed')
        self.assertEqual(state.tool_history[-1].tool,'get_user_profile')

    def test_rerank_receives_at_most_50_filtered_candidates(self):
        observed=[]
        def search(args):
            results=[product(f'good{i}') for i in range(70)]
            return {'results':results,'returned_count':70}
        def scorer(args):
            observed.append(len(args.products))
            return rank(args)
        state=run_pipeline(QUERY,registry=registry(search_products=search,rerank_products=scorer))
        self.assertEqual(state.status,'completed')
        self.assertEqual(len(state.filtered_candidates),70)
        self.assertEqual(observed,[50])

if __name__=='__main__':
    unittest.main()
