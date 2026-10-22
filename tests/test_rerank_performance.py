from contextlib import nullcontext
from copy import deepcopy
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ranking import reranker as rr
from retrieval.search_cache import SearchCache
from retrieval.performance import trace_request, span
from test_search_cache import FakeRedis


class RerankCacheTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.client = FakeRedis(lambda: self.now)
        self.cache = SearchCache(enabled=True, client=self.client, clock=lambda: self.now, ttl=3)
        self.calls = 0
        def score(query, products):
            self.calls += 1
            return [0.] * len(products)
        self.scorer = SimpleNamespace(score=score)
        self.products = [dict(product_id='A', title='奶锅', category='奶锅', brand='测试', price=99.,
                              attributes={'material':'玻璃'}, score=.1),
                         dict(product_id='B', title='奶锅', category='奶锅', brand='测试', price=99.,
                              attributes={'material':'304不锈钢'}, score=.2)]
        for name, value in [('get_rerank_cache', self.cache), ('get_reranker', self.scorer)]:
            p = patch.object(rr, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def rank(self, **kwargs):
        return rr.rerank_products(kwargs.get('query', '奶锅'), kwargs.get('products', self.products), kwargs.get('k', 2))

    def test_compact_payload_and_fresh_fields_and_topk(self):
        self.rank(k=1)
        self.products[0]['ctr'] = .8
        rows = self.rank()
        self.assertEqual(self.calls, 1)
        self.assertEqual(rows[0]['ctr'], .8)
        raw = json.loads(next(iter(self.client.values.values()))[0])
        self.assertEqual(set(raw[0]), {'product_id','score'})
        rows[0]['attributes']['material'] = 'polluted'
        self.assertEqual(self.rank()[0]['attributes']['material'], '玻璃')

    def test_query_conditions_order_content_and_revision_invalidate(self):
        self.rank()
        self.rank(query='100元以内奶锅')
        self.rank(products=list(reversed(self.products)))
        products = deepcopy(self.products)
        products[0]['price'] = 100.
        self.rank(products=products)
        with patch.object(rr, 'REVISION', 'new-revision'):
            self.rank()
        self.assertEqual(self.calls, 5)

    def test_profiles_always_recomputed_across_users_and_updates(self):
        from tools.agent_tools import rerank_products, RerankInput
        def call(user, material):
            return rerank_products(RerankInput(query='奶锅', products=self.products, top_k=1,
                user_profile=dict(user_id=user, preferred_material=[material])))['results'][0]['product_id']
        self.assertEqual(call('user_a', '玻璃'), 'A')
        self.assertEqual(call('user_b', '304不锈钢'), 'B')
        self.assertEqual(call('user_a', '304不锈钢'), 'B')
        self.assertEqual(self.calls, 1)

    def test_ttl_failure_and_corrupted_ids(self):
        self.rank()
        self.now = 4
        self.rank()
        self.assertEqual(self.calls, 2)
        key = next(iter(self.client.values))
        self.client.values[key] = (json.dumps([{'product_id':'UNKNOWN','score':1.}]), 100)
        self.assertEqual([p['product_id'] for p in self.rank()], ['A','B'])
        self.assertEqual(self.calls, 3)
        self.client.read_error = True
        self.rank()
        self.assertEqual(self.calls, 4)

    def test_injected_scorer_bypasses_cache(self):
        self.rank()
        rr.rerank_products('奶锅', self.products, 2, self.scorer)
        self.assertEqual(self.calls, 2)


class PerformanceTests(unittest.TestCase):
    def test_http_middleware_emits_safe_trace(self):
        import asyncio
        from backend.metrics import MetricsMiddleware
        async def app(scope, receive, send):
            scope['route'] = SimpleNamespace(path='/search')
            with span('unit.stage'):
                await send(dict(type='http.response.start', status=200, headers=[]))
            await send(dict(type='http.response.body', body=b'{}'))
        async def receive(): return dict(type='http.request', body=b'')
        async def send(message): pass
        with self.assertLogs('uvicorn.error.search_performance', level='INFO') as logs:
            asyncio.run(MetricsMiddleware(app)(dict(type='http', path='/search', method='POST'), receive, send))
        record = json.loads(logs.records[0].getMessage())
        self.assertEqual(record['route'], '/search')
        self.assertEqual(record['status'], 200)
        self.assertIn('unit.stage', record['stages'])

    def test_trace_no_text_or_user_and_failure_recorded(self):
        with trace_request('unit', emit=False) as trace:
            with span('parent'):
                with self.assertRaises(ValueError), span('failure'):
                    raise ValueError('secret query and identity')
        self.assertEqual(trace['stages']['failure']['errors'], 1)
        self.assertNotIn('secret', json.dumps(trace))
        self.assertGreaterEqual(trace['total_ms'], trace['stages']['parent']['ms'])

    def test_length_bucket_restores_original_order_and_batch_sizes(self):
        class Tokenizer:
            def __call__(self, pairs, **kwargs):
                return {'pairs': pairs}
        class Values:
            def __init__(self, pairs): self.pairs = pairs
            def reshape(self, *_): return self
            def float(self): return self
            def tolist(self): return [float(len(text)) for _,text in self.pairs]
        class Model:
            def __call__(self, pairs): return SimpleNamespace(logits=Values(pairs))
        scorer = rr.BGEReranker.__new__(rr.BGEReranker)
        scorer.torch = SimpleNamespace(inference_mode=nullcontext)
        scorer.tokenizer, scorer.model = Tokenizer(), Model()
        with patch.dict(os.environ, RERANK_BATCH_SIZE='2', RERANK_LENGTH_BUCKETS='true'):
            self.assertEqual(scorer.score_texts('query', ['longest text','a','abc']), [12.,1.,3.])
        with patch.dict(os.environ, RERANK_BATCH_SIZE='0'):
            with self.assertRaises(ValueError): scorer.score_texts('query', ['a'])


if __name__ == '__main__':
    unittest.main()
