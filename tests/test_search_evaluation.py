import math
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from evaluation.search_evaluation import metrics, score_records, run, report, summarize, ROUTES
from evaluation import search_dataset as ds


class SearchEvaluationTests(unittest.TestCase):
    def test_report_uses_dataset_count_and_path(self):
        records = [dict(query_id=f"SQ{i:03}", query="TEST FIXTURE", primary_type="中英文混合",
                        category="fixture", method=route, latency_ms=1,
                        metrics=dict(recall_at_10=1, mrr_at_10=1, ndcg_at_10=1),
                        results=[dict(product_id="fixture", grade=3)])
                   for i in range(1, 121) for route in ROUTES]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            dataset = output / "search_v2"
            report(output, records, summarize(records), {"fixture": {"title": "fixture"}}, dataset)
            text = (output / "report.md").read_text(encoding="utf-8")
            self.assertIn("120条查询", text)
            self.assertIn("持平120题", text)
            self.assertIn(dataset.as_posix(), text)
            self.assertNotIn("search_v1", text)

    def test_hand_calculated_and_grade_one(self):
        grades = {'a': 3, 'b': 2, 'c': 1, 'd': 0}
        self.assertEqual(metrics(['a', 'b', 'c', 'd'], grades)['ndcg_at_10'], 1)
        actual = metrics(['c', 'b', 'd'], grades)
        self.assertEqual(actual['recall_at_10'], .5)
        self.assertEqual(actual['mrr_at_10'], .5)
        self.assertAlmostEqual(actual['ndcg_at_10'],
                               (1 + 3/math.log2(3)) / (7 + 3/math.log2(3) + .5))
        self.assertLess(metrics(['d', 'c', 'b', 'a'], grades)['ndcg_at_10'], 1)

    def test_empty_and_no_relevant_hit(self):
        self.assertEqual(metrics([], {'a': 2}), dict(recall_at_10=0, mrr_at_10=0, ndcg_at_10=0))
        result = metrics(['b'], {'a': 2, 'b': 1})
        self.assertEqual(result['mrr_at_10'], 0)
        self.assertGreater(result['ndcg_at_10'], 0)

    def test_invalid_results(self):
        for ids, grades in [(['a', 'a'], {'a': 2}), (['b'], {'a': 2}),
                            ([], {'a': 1}), ([], {'a': True}),
                            (list(map(str, range(11))), {str(i): 2 for i in range(11)})]:
            with self.subTest(ids=ids, grades=grades), self.assertRaises(ValueError):
                metrics(ids, grades)

    def test_coverage_unknown_missing_and_duplicate_runs(self):
        queries = [{'query_id': 'q'}]
        rows = [dict(query_id='q', method=route, results=[{'product_id': 'a'}]) for route in ROUTES]
        self.assertEqual(score_records(rows, queries, {'q': {'a': 2}}, {'a'}), [])
        self.assertEqual(len(score_records(rows, queries, {'q': {'b': 2}}, {'a'})), 4)
        for records, products in [(rows, {'b'}), (rows[:-1], {'a'}), (rows + rows[:1], {'a'})]:
            with self.assertRaises(ValueError):
                score_records(records, queries, {'q': {'a': 2}}, products)

    def test_frozen_output_and_missing_release_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            with self.assertRaisesRegex(ValueError, 'outside frozen'):
                run(base, base / 'results')
            with self.assertRaisesRegex(ValueError, 'Published release'):
                run(base / 'missing', base / 'output')

    def test_integrity_failure_propagates_before_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'dataset'
            base.mkdir()
            (base / 'release.json').write_text('{}')
            output = Path(directory) / 'output'
            with patch('evaluation.search_evaluation.ds.validate', side_effect=ValueError('Published artifact changed')):
                with self.assertRaisesRegex(ValueError, 'Published artifact changed'):
                    run(base, output)
            self.assertFalse(output.exists())

    def test_model_unavailable_is_recorded_without_formal_summary(self):
        from retrieval.vector_search import MODEL_ID, MODEL_REVISION
        from ranking.reranker import MODEL_ID as RM, REVISION
        from retrieval.hybrid_search import RRF_CONSTANT, candidate_depth
        manifest = dict(catalog_sha256='fixture', config={}, models=dict(
            embedding_model=MODEL_ID, embedding_revision=MODEL_REVISION,
            reranker_model=RM, reranker_revision=REVISION, rrf_constant=RRF_CONSTANT,
            hybrid10_depth_per_route=candidate_depth(10), hybrid50_depth_per_route=candidate_depth(50)))
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'dataset'
            base.mkdir()
            (base / 'release.json').write_text('{}')
            output = Path(directory) / 'output'
            with patch('evaluation.search_evaluation.ds.validate'), \
                 patch('evaluation.search_evaluation.ds.load', return_value=(manifest, [], [])), \
                 patch('evaluation.search_evaluation.ds.read_rows', return_value=[]), \
                 patch('retrieval.keyword_search.KeywordSearch', side_effect=RuntimeError('model unavailable')):
                with self.assertRaisesRegex(RuntimeError, 'model unavailable'):
                    run(base, output)
            saved = ds.read_json(output / 'run.json')
            self.assertEqual(saved['status'], 'failed')
            self.assertEqual(saved['completed_records'], 0)
            self.assertFalse((output / 'summary.json').exists())


if __name__ == '__main__':
    unittest.main()
