"""Release-integrity tests use synthetic human approvals ONLY in temporary fixtures."""
import copy
import csv
import json
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from evaluation import search_dataset as ds
from evaluation.search_dataset_seed import CATEGORY_QUOTAS, TYPE_QUOTAS, calibration_queries


def review():
    return {"status": "approved", "reviewer": "UNIT TEST FIXTURE ONLY", "reviewed_at": "2000-01-01", "notes": "test"}


class SearchDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.TemporaryDirectory()
        root = Path(cls.root.name)
        products = ds.load_products()
        chosen = {}
        for q in calibration_queries():
            p = next(p for p in products if not any(ds.constraint_issues(p, q["hard_constraints"])))
            chosen[p["product_id"]] = p
        cls.catalog = root / "catalog.csv"
        with cls.catalog.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(products[0]))
            writer.writeheader()
            for p in chosen.values():
                writer.writerow({**p, "attributes": json.dumps(p["attributes"], ensure_ascii=False)})
        cls.seed = root / "seed"
        ds.prepare(cls.seed, cls.catalog)

    @classmethod
    def tearDownClass(cls):
        cls.root.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name) / "dataset"
        shutil.copytree(self.seed, self.base)

    def tearDown(self):
        self.temp.cleanup()

    def fixture_pool(self, approve=False):
        m, products, queries = ds.load(self.base)
        (self.base / "pools").mkdir(exist_ok=True)
        for q in queries:
            p = next(p for p in products if not any(ds.constraint_issues(p, q["hard_constraints"])))
            path = self.base / "pools" / (q["query_id"] + ".json")
            ds.write_json(path, {"query_id": q["query_id"], "query_sha256": ds.semantic_hash([q]),
                                 "candidates": [{"product_id": p["product_id"], "sources": [{"route": "test_fixture"}]}]})
            m["pool_files"][q["query_id"]] = ds.digest(path.read_bytes())
        ds.write_json(self.base / "manifest.json", m)
        ds.sync_labels(self.base, m)
        if approve:
            rows = ds.read_rows(self.base / "qrels.jsonl")
            for row in rows:
                q = next(q for q in queries if q["query_id"] == row["query_id"])
                row.update(grade=3, reason="UNIT TEST ONLY", evidence=[{"field": "category", "value": q["category"]}],
                           review=review(), spot_check=review())
            for q in queries:
                q["review"] = review()
            ds.write_rows(self.base / "queries.jsonl", queries)
            ds.write_rows(self.base / "qrels.jsonl", rows)

    def expanded_queries(self):
        old = ds.read_rows(self.base / "queries.jsonl")
        types = Counter(q["primary_type"] for q in old)
        categories = Counter(q["category"] for q in old)
        remaining_types = [k for k, n in TYPE_QUOTAS.items() for _ in range(n - types[k])]
        remaining_categories = [k for k, n in CATEGORY_QUOTAS.items() for _ in range(n - categories[k])]
        rows = copy.deepcopy(old)
        for i, (kind, category) in enumerate(zip(remaining_types, remaining_categories), 15):
            rows.append({**copy.deepcopy(old[0]), "query_id": f"SQ{i:03}", "query": f"TEST FIXTURE ONLY {i}",
                         "primary_type": kind, "category": category, "hard_constraints": {"category": category},
                         "intent_group_id": f"TEST{i}", "review": ds.pending()})
        path = Path(self.temp.name) / "queries.full.jsonl"
        ds.write_rows(path, rows)
        return path

    def test_calibration_all_types_categories_pending(self):
        self.assertEqual(sum(TYPE_QUOTAS.values()), 100)
        self.assertEqual(sum(CATEGORY_QUOTAS.values()), 100)
        result = ds.validate(self.base)
        self.assertEqual(result["query_count"], 14)
        self.assertEqual(set(result["category_counts"]), set(CATEGORY_QUOTAS))
        self.assertEqual(result["human_reviewed_judgments"], 0)
        self.assertFalse(result["publish_ready"])
        with self.assertRaises(ValueError):
            ds.prepare(self.base, self.catalog)
        with self.assertRaisesRegex(ValueError, "Publication blocked"):
            ds.publish(self.base)
        self.assertFalse((self.base / "release.json").exists())

    def test_no_expansion_without_calibration(self):
        with self.assertRaisesRegex(ValueError, "calibration"):
            ds.prepare(self.base, queries_path=self.expanded_queries())

    def test_pending_is_not_zero_and_review_export_blind_deterministic(self):
        self.fixture_pool()
        rows = ds.read_rows(self.base / "qrels.jsonl")
        self.assertTrue(all(r["grade"] is None for r in rows))
        ds.export_review(self.base)
        path = self.base / "review_batch_1.md"
        first = path.read_bytes()
        ds.export_review(self.base)
        self.assertEqual(first, path.read_bytes())
        self.assertNotIn(b"test_fixture", first)
        self.assertNotIn(b"score", first)

    def test_price_bounds_negative_and_missing_fields(self):
        product = {"price": 100, "attributes": {"coating": False, "material": "304不锈钢"}}
        self.assertEqual(ds.constraint_issues(product, {"price_min": 100, "price_max": 100}), ([], []))
        self.assertTrue(ds.constraint_issues(product, {"price_max": 99.99})[0])
        self.assertTrue(ds.constraint_issues(product, {"not.attributes.material": "304不锈钢"})[0])
        self.assertTrue(ds.constraint_issues(product, {"not.attributes.unknown": "玻璃"})[1])
        for wrong in ("false", 0, None):
            self.assertTrue(any(ds.constraint_issues({"attributes": {"coating": wrong}}, {"attributes.coating": False})))
        self.assertFalse(ds.same(True, 1))

    def test_evidence_and_illegal_grade_rejected(self):
        self.fixture_pool(True)
        path = self.base / "qrels.jsonl"
        original = ds.read_rows(path)
        for grade in (True, 4, -1, "3"):
            rows = copy.deepcopy(original)
            rows[0]["grade"] = grade
            ds.write_rows(path, rows)
            with self.assertRaisesRegex(ValueError, "grade"):
                ds.validate(self.base)
        rows = copy.deepcopy(original)
        rows[0]["evidence"][0]["value"] = "wrong"
        ds.write_rows(path, rows)
        with self.assertRaisesRegex(ValueError, "evidence"):
            ds.validate(self.base)

    def test_duplicate_missing_and_unknown_product_labels(self):
        self.fixture_pool()
        path = self.base / "qrels.jsonl"
        original = ds.read_rows(path)
        for rows in (original + [original[0]], original[1:], [{**original[0], "product_id": "missing"}] + original[1:]):
            ds.write_rows(path, rows)
            with self.assertRaisesRegex(ValueError, "Labels"):
                ds.validate(self.base)

    def test_tamper_query_snapshot_pool(self):
        self.fixture_pool()
        for name in ("queries.jsonl", "catalog.csv.gz", "pools/SQ001.json"):
            path = self.base / name
            before = path.read_bytes()
            if name == "queries.jsonl":
                rows = ds.read_rows(path)
                rows[0]["query"] += " modified"
                ds.write_rows(path, rows)
            elif name.endswith(".gz"):
                path.write_bytes(ds.gzip.compress(ds.gzip.decompress(before) + b"\n"))
            else:
                path.write_bytes(before + b"\n")
            with self.assertRaises(ValueError):
                ds.validate(self.base)
            path.write_bytes(before)

    def test_audits_and_no_positive_block_calibration(self):
        self.fixture_pool(True)
        self.assertTrue(ds.validate(self.base)["calibration_ready"])
        path = self.base / "qrels.jsonl"
        rows = ds.read_rows(path)
        rows[0]["disputed"] = True
        ds.write_rows(path, rows)
        self.assertFalse(ds.validate(self.base)["calibration_ready"])
        rows[0]["adjudication"] = review()
        self.assertTrue(ds.validate(self.base)["audit_pending"] > 0)
        rows[0]["grade"] = 1
        ds.write_rows(path, rows)
        report = ds.validate(self.base)
        self.assertEqual(report["audit_pending"], 0)
        self.assertFalse(report["calibration_ready"])

    def test_approved_hard_conflict_rejected(self):
        self.fixture_pool(True)
        m, products, queries = ds.load(self.base)
        q = queries[0]
        p = next(p for p in products if p["category"] != q["category"])
        pool_path = self.base / "pools/SQ001.json"
        record = ds.read_json(pool_path)
        old_pid = record["candidates"][0]["product_id"]
        record["candidates"][0]["product_id"] = p["product_id"]
        ds.write_json(pool_path, record)
        m["pool_files"]["SQ001"] = ds.digest(pool_path.read_bytes())
        ds.write_json(self.base / "manifest.json", m)
        rows = ds.read_rows(self.base / "qrels.jsonl")
        target = next(r for r in rows if r["query_id"] == "SQ001" and r["product_id"] == old_pid)
        target.update(product_id=p["product_id"], grade=2, evidence=[{"field": "category", "value": p["category"]}])
        ds.write_rows(self.base / "qrels.jsonl", rows)
        with self.assertRaisesRegex(ValueError, "hard constraints"):
            ds.validate(self.base)

    def test_missing_spot_check_blocks_calibration(self):
        self.fixture_pool(True)
        path = self.base / "qrels.jsonl"
        rows = ds.read_rows(path)
        chosen = ds.audit_keys(rows)
        for r in rows:
            if (r["query_id"], r["product_id"]) in chosen:
                r["spot_check"] = ds.pending()
        ds.write_rows(path, rows)
        report = ds.validate(self.base)
        self.assertFalse(report["calibration_ready"])
        # Confirmed calibration enables authoring more queries; publication still needs audits.
        self.assertTrue(report["expansion_ready"])
        ds.prepare(self.base, queries_path=self.expanded_queries())
        self.assertFalse(ds.validate(self.base)["publish_ready"])

    def test_full_expansion_release_and_immutability(self):
        self.fixture_pool(True)
        ds.prepare(self.base, queries_path=self.expanded_queries())
        self.assertEqual(ds.validate(self.base)["query_count"], 100)
        self.fixture_pool(True)
        self.assertTrue(ds.validate(self.base)["publish_ready"])
        self.assertEqual(ds.publish(self.base)["status"], "PUBLISHED")
        for action in (ds.publish, ds.pool, ds.export_review):
            with self.assertRaisesRegex(ValueError, "immutable"):
                action(self.base)
        with (self.base / "qrels.jsonl").open("a", encoding="utf-8") as stream:
            stream.write("\n")
        with self.assertRaisesRegex(ValueError, "Published artifact changed"):
            ds.validate(self.base)

    def test_real_pool_orchestration_with_test_doubles_and_resume(self):
        products = ds.load(self.base)[1]

        class Engine:
            def __init__(self, *args):
                pass

            def search(self, query, top_k):
                return [dict(p, score=float(len(products) - i)) for i, p in enumerate(products[:top_k])]

        with patch("retrieval.keyword_search.KeywordSearch", Engine), patch("retrieval.vector_search.VectorSearch", Engine), \
                patch("retrieval.hybrid_search.HybridSearch", Engine), patch("ranking.reranker.get_reranker", return_value=object()), \
                patch("ranking.reranker.rerank_products", side_effect=lambda q, p, k, s: p[::-1][:k]):
            ds.pool(self.base)
            before = (self.base / "qrels.jsonl").read_bytes()
            self.assertEqual(ds.pool(self.base)["status"], "already_complete")
            self.assertEqual(before, (self.base / "qrels.jsonl").read_bytes())
            # Simulate interruption after committing a pool but before appending blank labels.
            rows = ds.read_rows(self.base / "qrels.jsonl")
            ds.write_rows(self.base / "qrels.jsonl", rows[:-1])
            self.assertEqual(ds.pool(self.base)["status"], "already_complete")
            self.assertEqual(before, (self.base / "qrels.jsonl").read_bytes())
        record = ds.read_json(self.base / "pools/SQ001.json")
        self.assertLessEqual(len(record["candidates"]), 45)
        self.assertEqual(len({c["product_id"] for c in record["candidates"]}), len(record["candidates"]))

    def test_model_failure_recorded_without_fake_results(self):
        with patch("retrieval.vector_search.VectorSearch", side_effect=RuntimeError("model unavailable")):
            with self.assertRaisesRegex(RuntimeError, "model unavailable"):
                ds.pool(self.base)
        self.assertEqual(ds.read_rows(self.base / "qrels.jsonl"), [])
        self.assertEqual(ds.read_json(self.base / "pool_failure.json")["error"], "model unavailable")


if __name__ == "__main__":
    unittest.main()
