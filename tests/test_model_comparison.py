import asyncio
import io
import json
import math
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from agent.query_enhancement import Intent, analyze_query
from agent.planner import generate_plan
from agent.state import AgentState
from retrieval.llm import LLMRecall, LLMResponseError
from evaluation.model_comparison import (JournalObserver, append_jsonl, read_jsonl, write_json,
    read_json, write_jsonl, prepare, dataset_hashes, review_attestation, execute, run_trial,
    recover_interrupted, source_hashes, check_frozen, json_hash)
from evaluation.model_comparison_data import (CATEGORIES, make_questions, build_qrels, expected,
                                               validate_dataset, GROUP_COUNTS)
from evaluation.model_comparison_metrics import (retrieval_metrics, score_trial, normalize_usage,
    request_cost, aggregate_cost, paired_bootstrap)
from evaluation.model_comparison_report import report_run


def products():
    return [dict(product_id=f'P{i}', title=c, category=c, brand='贝亲', price=100.,
                 attributes={'material': 'PP', 'coating': False}, description='合成测试商品')
            for i, c in enumerate(CATEGORIES)]


def response(content='{}', usage=None, finish='stop'):
    return dict(model='actual-version', usage=usage or {},
                choices=[dict(finish_reason=finish, message=dict(content=content))])


def event(usage=None):
    return dict(event='request', attempt=1, requested_model='deepseek-flash',
                response=response(usage=usage), started_at=datetime(2026, 10, 10, 8, tzinfo=timezone.utc).timestamp(),
                http_status=200, error=None, retry_scheduled=False, latency_ms=10)


def card():
    return dict(verified=True, model_id='deepseek-flash', max_input_tokens=128000,
                rates=dict(input=1., cached_input=.02, output=4.),
                peak_rates=dict(input=2., cached_input=.04, output=8.))


class Response(io.BytesIO):
    status = 200
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.close()


class MetricTests(unittest.TestCase):
    def test_hand_calculated_ndcg_recall_and_short_list(self):
        qrels = {'p1': 2, 'p2': 1, 'p3': 2}
        score = retrieval_metrics(['p2', 'bad', 'p1'], qrels, 5)
        self.assertAlmostEqual(score['recall@5'], 2 / 3)
        self.assertAlmostEqual(score['ndcg@5'], (1 + 3 / 2) / (3 + 3 / math.log2(3) + 1 / 2))
        self.assertEqual(score['hit@5'], 1)
        self.assertEqual(retrieval_metrics([], qrels, 10)['ndcg@10'], 0)
        self.assertIsNone(retrieval_metrics(['bad'], {}, 10))

    def test_failed_and_wrong_clarify_remain_in_retrieval_denominator(self):
        q = dict(expected=expected('奶瓶'), check_fields=['status', 'category'], acceptable_values={})
        for status in ('failed', 'clarify', 'out_of_scope'):
            r = dict(status=status, intent=expected('奶瓶'), result_ids=['P3'])
            score = score_trial(q, r, {'P3': 2}, {p['product_id']: p for p in products()})
            self.assertEqual(score['ndcg@10'], 0)
            self.assertEqual(score['recall@10'], 0)
            if status == 'failed':
                self.assertEqual(score['intent_correct'], 0)

    def test_no_relevant_and_independent_gold_constraint_validation(self):
        q = dict(expected=expected('奶瓶', price_max=1.), check_fields=['status'], acceptable_values={})
        score = score_trial(q, dict(status='completed', intent=q['expected'], result_ids=['P3']), {},
                            {p['product_id']: p for p in products()})
        self.assertNotIn('ndcg@10', score)
        self.assertEqual(score['hard_violation'], 1)
        self.assertEqual(score['correct_empty'], 0)

    def test_accepted_variants_lists_and_no_bool_number_equivalence(self):
        q = dict(expected=expected('奶瓶', brands=['NUK', '贝亲'], coating=False),
                 check_fields=['status', 'category', 'brands', 'coating'], acceptable_values={'category': ['喂奶瓶']})
        actual = expected('喂奶瓶', brands=['贝亲', 'nuk'], coating=False)
        self.assertEqual(score_trial(q, dict(status='completed', intent=actual), {}, {})['intent_correct'], 1)
        actual['coating'] = 0
        self.assertEqual(score_trial(q, dict(status='completed', intent=actual), {}, {})['intent_correct'], 0)

    def test_bootstrap_paired_and_deterministic(self):
        a = paired_bootstrap([0, 1, 0], [1, 1, 1], repeats=100)
        self.assertEqual(a, paired_bootstrap([0, 1, 0], [1, 1, 1], repeats=100))
        self.assertAlmostEqual(a['delta'], 2/3)
        self.assertIsNone(paired_bootstrap([], []))


class CostTests(unittest.TestCase):
    def test_both_provider_usage_formats(self):
        a = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 80}})
        b = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_tokens_details': {'cached_tokens': 80}}})
        self.assertEqual(a, b)
        self.assertEqual(a['cache_miss_tokens'], 20)
        for value in ({}, {'usage': {'prompt_tokens': True}}, {'usage': {'prompt_tokens': -1}}):
            self.assertIsNone(normalize_usage(value)['input_tokens'])

    def test_cache_cost_and_missing_usage_never_zero(self):
        e = event()
        e['usage'] = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 80}})
        self.assertAlmostEqual(request_cost(e, card())['exact_cny'], (20 + 80*.02 + 20*4)/1_000_000)
        e['usage'] = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20}})
        cost = request_cost(e, card())
        self.assertIsNone(cost['exact_cny'])
        self.assertLess(cost['lower_cny'], cost['upper_cny'])
        e['usage'] = normalize_usage({})
        self.assertIsNone(request_cost(e, card())['lower_cny'])

    def test_invalid_cache_unknown_tier_and_model(self):
        tokens = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 200}})
        self.assertTrue(tokens['invalid_cache_usage'])
        self.assertIsNone(tokens['cache_hit_tokens'])
        e = event(); e['usage'] = normalize_usage({'usage': {'prompt_tokens': 200000, 'completion_tokens': 20}})
        self.assertEqual(request_cost(e, card())['reason'], 'unpriced_input_tier')
        e['usage']['input_tokens'] = 100
        e['requested_model'] = 'other-model'
        self.assertEqual(request_cost(e, card())['reason'], 'model_price_mismatch')

    def test_peak_without_holiday_calendar_returns_range(self):
        e = event(); e['started_at'] = datetime(2026, 10, 12, 2, tzinfo=timezone.utc).timestamp()
        e['usage'] = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 0}})
        c = request_cost(e, card())
        self.assertIsNone(c['exact_cny'])
        self.assertAlmostEqual(c['upper_cny'], c['lower_cny']*2)

    def test_failed_retry_makes_total_incomplete(self):
        failed = event(); failed['usage'] = normalize_usage({}); failed['error'] = 'http_429'
        successful = event(); successful['attempt'] = 2
        successful['usage'] = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 0}})
        cost = aggregate_cost([failed, successful], card())
        self.assertEqual(cost['retries'], 1)
        self.assertEqual(cost['unknown_requests'], 1)
        self.assertIsNone(cost['total_cny'])
        self.assertGreater(cost['known_cny'], 0)

    def test_crash_with_received_usage_still_has_unknown_billing(self):
        e = event(); e['usage'] = normalize_usage({'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'prompt_cache_hit_tokens': 0}})
        cost = aggregate_cost([e, {'event': 'interrupted'}], card())
        self.assertIsNone(cost['total_cny'])
        self.assertIsNone(cost['input_tokens']['total'])
        self.assertTrue(cost['interrupted'])


class ObservationTests(unittest.TestCase):
    def client(self, observer):
        return LLMRecall(endpoint='https://example.invalid/chat/completions', model='test',
                         api_key='private-secret-value', provider='compatible', observer=observer)

    def test_each_http_attempt_observed_and_secret_redacted(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'events.jsonl'
            observer = JournalObserver(path, dict(trial_id='t', question_id='q', model='default', phase='main'), ['private-secret-value'])
            client = self.client(observer)
            error = urllib.error.HTTPError(client.endpoint, 429, 'private-secret-value', {}, io.BytesIO(b'secret-body'))
            good = Response(json.dumps(response('private-secret-value Bearer abc sk-xyz', {'prompt_tokens': 100, 'completion_tokens': 20})).encode())
            with patch('urllib.request.OpenerDirector.open', side_effect=[error, good]) as post, patch('retrieval.llm.time.sleep'):
                client._post({'model': 'test'})
            events = read_jsonl(path)
            self.assertEqual(post.call_count, 2)
            self.assertEqual([e['attempt'] for e in events], [1, 2])
            self.assertTrue(events[0]['retry_scheduled'])
            serialized = path.read_text()
            for secret in ('private-secret-value', 'secret-body', 'Bearer abc', 'sk-xyz', 'Authorization', client.endpoint):
                self.assertNotIn(secret, serialized)

    def test_timeout_and_invalid_json_not_retried(self):
        for failure in (TimeoutError(), Response(b'not-json')):
            events = []
            client = self.client(events.append)
            with patch('urllib.request.OpenerDirector.open', side_effect=[failure]) as post:
                with self.assertRaises(LLMResponseError):
                    client._post({'model': 'test'})
            self.assertEqual(post.call_count, 1)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]['error'], 'network_or_invalid_json')

    def test_schema_and_truncation_validation_events(self):
        for finish, content in [('stop', '{}'), ('length', '{}')]:
            events = []
            client = self.client(events.append)
            client.transport = lambda _: response(content, finish=finish)
            with self.assertRaises(LLMResponseError):
                analyze_query('奶瓶', client=client)
            self.assertFalse(events[-1]['valid'])

    def test_planner_profile_mismatch_never_emits_valid(self):
        events = []
        body = generate_plan('奶瓶').model_dump()
        body.pop('source'); body['steps'][1]['skip'] = False
        client = self.client(events.append); client.transport = lambda _: response(json.dumps(body))
        with self.assertRaises(LLMResponseError):
            generate_plan('奶瓶', mode='llm', client=client)
        self.assertFalse(any(e.get('valid') for e in events))

    def test_malformed_response_fields_cannot_leak_nested_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'events.jsonl'
            observer = JournalObserver(path, dict(trial_id='t', question_id='q', model='default', phase='main'), ['private-secret-value'])
            e = event()
            e['response']['model'] = {'api_key': 'private-secret-value'}
            e['response']['choices'][0]['message']['content'] = [{'secret': 'private-secret-value'}]
            observer(e)
            self.assertNotIn('private-secret-value', path.read_text(encoding='utf-8'))


class DatasetAndRunnerTests(unittest.TestCase):
    def test_distribution_qrels_and_boundary(self):
        ps = products(); qs = make_questions(ps); rs = build_qrels(qs, ps)
        self.assertEqual(len(qs), 100)
        self.assertEqual(len(rs), 70)
        validate_dataset(qs, rs, ps)
        exact = next(q for q in qs if '最高也为' in q['query'])
        grades = next(r['grades'] for r in rs if r['id'] == exact['id'])
        self.assertTrue(grades)
        self.assertEqual(exact['expected']['price_min'], exact['expected']['price_max'])

    def test_pending_human_review_and_hash_bound_confirmation(self):
        with tempfile.TemporaryDirectory() as td, patch('evaluation.model_comparison.load_products', return_value=products()):
            base = Path(td)/'dataset'; prepare(base)
            with self.assertRaises(ValueError):
                review_attestation(base)
            with patch('agent.model_registry.model_client') as client, self.assertRaises(ValueError):
                execute(base, Path(td)/'run')
            client.assert_not_called()
            review = read_json(base/'review.json')
            review.update(confirmed=True, reviewer='Test reviewer', confirmed_at='2026-10-10T00:00:00Z',
                          reviewed_question_ids=[q['id'] for q in read_jsonl(base/'questions.jsonl')],
                          reviewed_qrels_ids=[r['id'] for r in read_jsonl(base/'qrels.jsonl')])
            write_json(base/'review.json', review)
            self.assertEqual(review_attestation(base)['reviewer'], 'Test reviewer')
            (base/'questions.jsonl').write_text((base/'questions.jsonl').read_text(encoding='utf-8')+'\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                review_attestation(base)

    def test_interrupted_requests_not_reissued(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            start = dict(event='start', trial_id='t', question_id='MC001', model='default', phase='main')
            append_jsonl(base/'events.jsonl', start)
            recover_interrupted(base); recover_interrupted(base)
            rows = read_jsonl(base/'results.jsonl')
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['error']['code'], 'interrupted_unknown_billing')

    def test_resume_skips_failures_and_rejects_changed_signature(self):
        with tempfile.TemporaryDirectory() as td, patch('evaluation.model_comparison.load_products', return_value=products()):
            base, out = Path(td)/'data', Path(td)/'out'; prepare(base)
            runtime = {'source_hashes': source_hashes(), 'catalog_file_sha256': 'catalog', 'asset_hashes': {}}
            client_a = LLMRecall(model='deepseek-flash', provider='deepseek', api_key='unit-key')
            from agent.qwen import QwenPlusClient
            client_b = QwenPlusClient('https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions', api_key='unit-key')
            def fail(q, model, phase, client, directory):
                row = dict(trial_id=q['id']+model, question_id=q['id'], phase=phase, model=model,
                           status='failed', result_ids=[], latency_ms=1)
                append_jsonl(directory/'results.jsonl', row)
                return row
            with patch('evaluation.model_comparison.runtime_snapshot', return_value=runtime), \
                 patch('evaluation.model_comparison.source_hashes', return_value=runtime['source_hashes']), \
                 patch('evaluation.model_comparison.digest', return_value='catalog'), \
                 patch('evaluation.model_comparison.asset_hashes', return_value={}), \
                 patch('evaluation.model_comparison.archive_sources'), \
                 patch('agent.model_registry.model_client', side_effect=lambda s: client_a if s=='default' else client_b), \
                 patch('evaluation.model_comparison.warmup'), \
                 patch('evaluation.model_comparison.run_trial', side_effect=fail) as run:
                execute(base, out, smoke=True, phases=('main',))
                self.assertEqual(run.call_count, 20)
                execute(base, out, smoke=True, phases=('main',))
                self.assertEqual(run.call_count, 20)
                with self.assertRaises(ValueError):
                    execute(base, out, smoke=True, phases=('plan',))

    def test_report_fixed_denominator_and_read_only_reproducibility(self):
        with tempfile.TemporaryDirectory() as td, patch('evaluation.model_comparison.load_products', return_value=products()):
            base, out = Path(td)/'data', Path(td)/'out'; prepare(base); out.mkdir()
            questions = read_jsonl(base/'questions.jsonl')
            prices = read_json(Path(__file__).parents[1]/'evaluation/model_comparison_prices.json')
            signature = dict(smoke=False, phases=['main'], prices=prices, dataset_hashes=dataset_hashes(base),
                             runtime={'source_hashes': source_hashes()}, freeze_sha256=None)
            write_json(out/'run.json', dict(signature=signature, dataset_directory=str(base), human_review=False))
            # One observed trial, remaining questions are still in the fixed denominator.
            r = dict(trial_id='t', question_id=questions[0]['id'], model='default', phase='main',
                     status='completed', intent=questions[0]['expected'], result_ids=['P0'], latency_ms=1)
            append_jsonl(out/'results.jsonl', r)
            payload = report_run(out)
            self.assertEqual(payload['summaries']['default']['main']['intent_correct'], .01)
            self.assertFalse(payload['complete'])
            self.assertIn('尚未完整', payload['recommendation'])
            self.assertTrue((out/'paired.csv').exists())
            self.assertEqual(report_run(out), payload)

    def test_freeze_code_and_review_mutations_rejected(self):
        with tempfile.TemporaryDirectory() as td, patch('evaluation.model_comparison.load_products', return_value=products()):
            base = Path(td); prepare(base)
            review = read_json(base/'review.json')
            review.update(confirmed=True, reviewer='Test reviewer', confirmed_at='2026-10-10T00:00:00Z',
                          reviewed_question_ids=[q['id'] for q in read_jsonl(base/'questions.jsonl')],
                          reviewed_qrels_ids=[r['id'] for r in read_jsonl(base/'qrels.jsonl')])
            write_json(base/'review.json', review)
            snapshot = {'version': 'fixed'}
            with patch('evaluation.model_comparison.runtime_snapshot', return_value=snapshot):
                prepare(base, freeze=True)
            self.assertEqual(check_frozen(base, snapshot)['runtime'], snapshot)
            with self.assertRaises(ValueError):
                check_frozen(base, {'version': 'changed'})
            review['reviewer'] = 'Changed reviewer'; write_json(base/'review.json', review)
            with self.assertRaises(ValueError):
                check_frozen(base, snapshot)

    def test_torn_journal_is_not_silently_discarded(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'events.jsonl'; path.write_text('{"event":', encoding='utf-8')
            with self.assertRaises(ValueError):
                read_jsonl(path)
            self.assertEqual(path.read_text(encoding='utf-8'), '{"event":')


class RecommendationPriorityTests(unittest.TestCase):
    def test_wrong_recommendation_checked_before_request_failure(self):
        from evaluation.model_comparison_report import recommendation
        summary = {'default': {'main': dict(hard_violation=0, failed=.01, wrong_recommendation=.01)},
                   'qwen_plus': {'main': dict(hard_violation=0, failed=0, wrong_recommendation=.03)}}
        self.assertIn('DeepSeek Flash', recommendation(summary, {}, True, False))


class ReplayAPITests(unittest.TestCase):
    def test_rule_planning_override_and_existing_default(self):
        from test_query_understanding import request
        state = AgentState(query='奶瓶', status='completed')
        for extra, planning in [({}, 'llm'), ({'planner_mode': 'rules'}, 'rules')]:
            with patch('backend.agent_search.run_planned_pipeline', return_value=state) as pipeline:
                status, _ = asyncio.run(request('/agent/search', dict(query='奶瓶', mode='llm', **extra)))
            self.assertEqual(status, 200)
            self.assertEqual(pipeline.call_args.kwargs['planner_mode'], planning)
        with patch('backend.agent_search.run_planned_pipeline') as pipeline:
            status, _ = asyncio.run(request('/agent/search', dict(query='奶瓶', mode='rules', planner_mode='llm')))
        self.assertEqual(status, 422)
        pipeline.assert_not_called()

    def test_replay_planner_mode_bound_to_clarification_session(self):
        from test_query_understanding import request
        from backend.agent_search import _conversations
        state = AgentState(query='想买点东西', status='clarify', intent=Intent.model_validate(expected(status='clarify')))
        with patch('backend.agent_search.run_planned_pipeline', return_value=state):
            status, body = asyncio.run(request('/agent/search', dict(query='想买点东西', planner_mode='rules')))
        self.assertEqual(status, 200)
        cid = body['conversation_id']
        status, _ = asyncio.run(request('/agent/search', dict(query='奶瓶', conversation_id=cid)))
        self.assertEqual(status, 409)
        _conversations.sessions.pop(cid, None)


if __name__ == '__main__':
    unittest.main()
