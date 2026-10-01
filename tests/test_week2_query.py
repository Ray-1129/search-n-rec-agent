import asyncio
import json
import unittest
from unittest.mock import patch
from agent.query_enhancement import Intent, analyze_query, rewrite_query
from retrieval.llm import LLMRecall, LLMResponseError, LLMUnavailable
from retrieval.multi_query import multi_query_search
from test_query_understanding import request


def intent(**changes):
    value = dict(status='ready', category='辅食奶锅', price_min=None, price_max=100.0,
                 material=None, coating=False, scenario='宝宝辅食', brands=[],
                 excluded_brands=[], excluded_materials=[], keywords=['宝宝', '辅食', '奶锅'], message='已理解需求')
    value.update(changes)
    return value


def client(value=None, finish='stop'):
    def transport(payload):
        assert payload['response_format'] == {'type': 'json_object'}
        assert 'JSON Schema' in payload['messages'][0]['content']
        return {'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(value if value is not None else intent())}}]}
    return LLMRecall(model='test', provider='compatible', transport=transport)


class Week2Tests(unittest.TestCase):
    def test_structured_teacher_example(self):
        r = analyze_query('100元以内给宝宝做辅食的锅，不要涂层', client=client())
        self.assertEqual(r.parser, 'llm-json-validated')
        self.assertEqual(r.intent.price_max, 100)
        self.assertIs(r.intent.coating, False)
        self.assertEqual(r.intent.scenario, '宝宝辅食')

    def test_reject_invalid_schema(self):
        invalid = [intent(price_max='100'), intent(price_max=-1), intent(price_max=float('nan')),
                   intent(coating='false'), intent(category='电脑'), intent(extra='unknown'),
                   intent(price_min=200), intent(brands=['贝亲'], excluded_brands=['贝亲']),
                   intent(material='玻璃', excluded_materials=['玻璃']), intent(category=None),
                   intent(keywords=['x'*81]), {}]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(LLMResponseError):
                analyze_query('奶锅', client=client(value))

    def test_truncation_rejected(self):
        with self.assertRaises(LLMResponseError):
            analyze_query('奶锅', client=client(finish='length'))

    def test_invalid_json_not_regex_recovered(self):
        c = client()
        c.transport = lambda _: {'choices': [{'finish_reason': 'stop', 'message': {'content': '```json\n{}\n```'}}]}
        with self.assertRaises(LLMResponseError):
            analyze_query('奶锅', client=c)

    def test_strict_failure_and_explicit_fallback(self):
        c = client()
        def fail(_):
            raise LLMUnavailable('not configured')
        c.transport = fail
        with self.assertRaises(LLMUnavailable):
            analyze_query('奶锅', client=c)
        r = analyze_query('奶锅', mode='auto', client=c)
        self.assertEqual(r.parser, 'rules-v1')
        self.assertTrue(r.warnings)

    def test_rules_mode_never_calls_llm(self):
        c = client()
        c.transport = lambda _: self.fail('unexpected LLM call')
        r = analyze_query('贝亲奶瓶', mode='rules', client=c)
        self.assertEqual(r.intent.brands, ['贝亲'])

    def test_no_invented_coating(self):
        r = rewrite_query('宝宝辅食锅', client=client(intent(coating=None, price_max=None)))
        self.assertGreaterEqual(len(r.queries), 3)
        self.assertEqual(r.queries[0], '宝宝辅食锅')
        self.assertFalse(any('涂层' in q for q in r.queries))

    def test_constraints_and_exclusions_preserved(self):
        r = rewrite_query('100元以内的奶锅，不要玻璃，不要贝亲', client=client(intent(excluded_brands=['贝亲'], excluded_materials=['玻璃'])))
        self.assertEqual(r.analysis.intent.price_max, 100)
        self.assertEqual(r.analysis.intent.excluded_materials, ['玻璃'])
        self.assertTrue(all('玻璃' not in q and '贝亲' not in q for q in r.queries[1:]))
        self.assertEqual(len(r.queries), len(set(r.queries)))
        self.assertLessEqual(len(r.queries), 5)

    def test_clarify_and_offtopic_skip_recall(self):
        for status in ['clarify', 'out_of_scope']:
            r = multi_query_search('query', client=client(intent(status=status, category=None)),
                                   search_fn=lambda *_: self.fail('must not search'))
            self.assertEqual(r['results'], [])
            self.assertEqual(r['queries'], [])

    def test_multi_recall_union_dedup_provenance(self):
        calls = []
        def search(q, k):
            calls.append((q, k))
            return [{'product_id':'shared', 'score':1}, {'product_id':str(len(calls)), 'score':.5}]
        result = multi_query_search('宝宝辅食锅', top_k=3, client=client(), search_fn=search)
        self.assertEqual(len(calls), len(result['queries']))
        self.assertEqual(result['returned_count'], 3)
        self.assertEqual(result['results'][0]['product_id'], 'shared')
        self.assertEqual(len(result['results'][0]['sources']), len(calls))
        self.assertFalse(result['hard_filters_applied'])
        self.assertEqual(len({p['product_id'] for p in result['results']}), 3)

    def test_api_rules_and_schema(self):
        for path in ['/query/analyze', '/query/rewrite']:
            status, body = asyncio.run(request(path, {'query':'宝宝辅食锅', 'mode':'rules'}))
            self.assertEqual(status, 200)
        for payload in [{'query':''}, {'query':'奶锅', 'mode':'wrong'}]:
            self.assertEqual(asyncio.run(request('/query/analyze', payload))[0], 422)
        self.assertEqual(asyncio.run(request('/search/multi', {'query':'奶锅', 'top_k':101}))[0], 422)

    def test_api_unavailable_and_invalid_output(self):
        for exc, status in [(LLMUnavailable('secret'),503), (LLMResponseError('secret'),502)]:
            with patch('backend.query_enhancement.analyze_query', side_effect=exc):
                code, body = asyncio.run(request('/query/analyze', {'query':'奶锅'}))
            self.assertEqual(code, status)
            self.assertNotIn('secret', str(body))

    def test_rules_unsupported_attributes_need_clarification(self):
        r = rewrite_query('240ml奶瓶', mode='rules')
        self.assertEqual(r.analysis.intent.status, 'clarify')
        self.assertEqual(r.queries, [])

if __name__ == '__main__':
    unittest.main()
