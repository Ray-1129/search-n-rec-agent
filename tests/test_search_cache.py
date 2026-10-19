import copy
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from retrieval.search_cache import SearchCache, cache_key
from retrieval.keyword_search import KeywordSearch, search_by_keyword
from retrieval.vector_search import VectorUnavailable, vector_search
from retrieval.hybrid_search import hybrid_search


PRODUCT = dict(product_id='A', title='奶锅', category='奶锅', brand='测试',
               price=99.0, attributes={'material': '玻璃'}, score=1.0)


class FakeRedis:
    def __init__(self, clock):
        self.clock, self.values = clock, {}
        self.read_error = self.write_error = False

    def get(self, key):
        if self.read_error:
            raise TimeoutError()
        raw, expiry = self.values.get(key, (None, 0))
        return raw if self.clock() < expiry else None

    def set(self, key, value, ex):
        if self.write_error:
            raise ConnectionError()
        self.values[key] = (value, self.clock() + ex)

    def close(self):
        pass


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.client = FakeRedis(lambda: self.now)
        self.cache = SearchCache(enabled=True, client=self.client, clock=lambda: self.now)
        self.compute = Mock(side_effect=lambda *args: [copy.deepcopy(PRODUCT)])

    def run_search(self, **kwargs):
        return self.cache.search('bm25', kwargs.get('query', '奶锅'), kwargs.get('k', 10),
                                 kwargs.get('version', {'catalog': 'a'}), self.compute)

    def test_hit_expiry_and_mutation_isolation(self):
        first = self.run_search()
        first[0]['attributes']['material'] = '污染'
        self.assertEqual(self.run_search()[0]['attributes']['material'], '玻璃')
        self.assertEqual(self.compute.call_count, 1)
        self.now = 301
        self.run_search()
        self.assertEqual(self.compute.call_count, 2)

    def test_key_dimensions_and_normalization(self):
        self.assertEqual(cache_key('bm25', ' x ', 10, {}), cache_key('bm25', 'x', 10, {}))
        base = cache_key('bm25', 'x', 10, {})
        for args in [('vector', 'x', 10, {}), ('bm25', 'X', 10, {}),
                     ('bm25', 'x', 11, {}), ('bm25', 'x', 10, {'model': 2}),
                     ('bm25', 'x x', 10, {})]:
            self.assertNotEqual(base, cache_key(*args))
        for change in ({}, {'k': 2}, {'version': {'catalog': 'b'}}, {'query': '奶瓶'}):
            self.run_search(**change)
        self.assertEqual(self.compute.call_count, 4)

    def test_empty_result_short_ttl(self):
        self.compute.side_effect = lambda: []
        self.assertEqual(self.run_search(), [])
        self.run_search()
        self.assertEqual(self.compute.call_count, 1)
        self.now = 31
        self.run_search()
        self.assertEqual(self.compute.call_count, 2)

    def test_read_failure_cooldown_and_recovery(self):
        self.client.read_error = True
        self.run_search()
        self.client.read_error = False
        self.run_search()
        self.assertEqual(self.cache.rows['bm25']['skipped'], 1)
        self.now = 6
        self.run_search()
        self.run_search()
        self.assertEqual(self.cache.rows['bm25']['hit'], 1)

    def test_write_failure_preserves_results(self):
        self.client.write_error = True
        self.assertEqual(self.run_search(), [PRODUCT])
        self.assertEqual(self.cache.rows['bm25']['errors'], 1)

    def test_corruption_and_wrong_shape(self):
        key = cache_key('bm25', '奶锅', 10, {'catalog': 'a'})
        for raw in ('bad json', '{}', '[{}]', '[NaN]'):
            self.client.values[key] = (raw, 1000)
            self.assertEqual(self.run_search(), [PRODUCT])
        self.assertEqual(self.compute.call_count, 4)

    def test_retrieval_error_not_cached(self):
        self.compute.side_effect = VectorUnavailable('missing')
        with self.assertRaises(VectorUnavailable):
            self.run_search()
        self.assertFalse(self.client.values)

    def test_disabled_never_connects(self):
        self.cache.enabled = False
        with patch.object(self.cache, 'connection') as connection:
            self.run_search()
            connection.assert_not_called()

    def test_shared_api_and_agent_tool_path(self):
        from backend.search import search, SearchRequest
        from tools.agent_tools import search_products, ProductSearchInput
        engine = KeywordSearch([PRODUCT])
        with patch('retrieval.search_cache.get_search_cache', return_value=self.cache), \
             patch('retrieval.keyword_search.get_keyword_engine', return_value=engine), \
             patch.object(engine, 'search', wraps=engine.search) as compute:
            api = search(SearchRequest(query='奶锅', method='bm25'))
            tool = search_products(ProductSearchInput(query='奶锅', method='bm25', top_k=10))
        self.assertEqual(api['results'][0]['product_id'], tool['results'][0]['product_id'])
        self.assertEqual(compute.call_count, 1)

    def test_invalid_inputs_before_engine_or_cache(self):
        for function in (search_by_keyword, vector_search, hybrid_search):
            with patch('retrieval.search_cache.get_search_cache') as cache:
                with self.assertRaises(ValueError):
                    function(' ', 10)
                cache.assert_not_called()

    def test_vector_unavailable_cannot_hit_cache(self):
        with patch('retrieval.vector_search.get_vector_engine', side_effect=VectorUnavailable('stale')), \
             patch('retrieval.search_cache.get_search_cache') as cache:
            with self.assertRaises(VectorUnavailable):
                vector_search('奶锅')
            cache.assert_not_called()

    def test_vector_model_version_changes_miss(self):
        engine = SimpleNamespace(metadata={'catalog_sha256': 'a', 'model_revision': 'v1'},
                                 search=self.compute)
        with patch('retrieval.vector_search.get_vector_engine', return_value=engine), \
             patch('retrieval.search_cache.get_search_cache', return_value=self.cache):
            vector_search('奶锅')
            vector_search('奶锅')
            self.assertEqual(self.compute.call_count, 1)
            engine.metadata = {**engine.metadata, 'model_revision': 'v2'}
            vector_search('奶锅')
            self.assertEqual(self.compute.call_count, 2)

    def test_hybrid_single_cache_and_version(self):
        from retrieval.hybrid_search import HybridSearch
        keyword = KeywordSearch([PRODUCT])
        vector = SimpleNamespace(products=[PRODUCT], metadata={'model_revision': 'v1'},
                                 search=self.compute)
        engine = HybridSearch(keyword, vector)
        with patch('retrieval.hybrid_search.get_hybrid_engine', return_value=engine), \
             patch('retrieval.search_cache.get_search_cache', return_value=self.cache):
            first = hybrid_search('奶锅')
            self.assertEqual(hybrid_search('奶锅'), first)
            self.assertEqual(self.compute.call_count, 1)
            self.assertEqual(self.cache.rows['bm25']['miss'], 0)
            self.assertEqual(self.cache.rows['vector']['miss'], 0)
            with patch('retrieval.hybrid_search.RRF_CONSTANT', 61):
                hybrid_search('奶锅')
            self.assertEqual(self.compute.call_count, 2)

    def test_hit_still_executes_tool_authorization_and_projection(self):
        from tools.agent_tools import REGISTRY
        from agent.access import ACCESS, AccessContext
        engine = KeywordSearch([PRODUCT])
        with patch('retrieval.search_cache.get_search_cache', return_value=self.cache), \
             patch('retrieval.keyword_search.get_keyword_engine', return_value=engine), \
             patch('agent.access.authorize_tool') as authorize, \
             patch('agent.access.project', side_effect=lambda x: x) as project:
            for user in ('alice', 'bob'):
                token = ACCESS.set(AccessContext(user_id=user, request_id=user, approved=True))
                try:
                    result = REGISTRY.invoke('search_products', {'query': '奶锅', 'method': 'bm25', 'top_k': 10})
                    self.assertEqual(result.status, 'success')
                finally:
                    ACCESS.reset(token)
            self.assertEqual(authorize.call_count, 2)
            self.assertEqual(project.call_count, 2)
            self.assertEqual(self.cache.rows['bm25']['hit'], 1)


if __name__ == '__main__':
    unittest.main()
