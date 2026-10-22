"""Exercise extension against the released fixture without changing that release."""
import copy
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from evaluation import search_dataset as ds
from evaluation.search_dataset_bilingual import bilingual_queries, ADDED_CATEGORIES, V2_TYPES
from tools.annotate_search_calibration import annotate


class SearchDatasetExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.TemporaryDirectory()
        cls.seed = Path(cls.root.name) / "seed"
        ds.extend(cls.seed)

    @classmethod
    def tearDownClass(cls):
        cls.root.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name) / "search_v2"
        shutil.copytree(self.seed, self.base)

    def tearDown(self):
        self.temp.cleanup()

    def add_pool(self):
        manifest, products, queries = ds.load(self.base)
        query = queries[100]
        p = next(p for p in products if not any(ds.constraint_issues(p, query["hard_constraints"])))
        path = self.base / "pools" / (query["query_id"] + ".json")
        ds.write_json(path, {"query_id": query["query_id"], "query_sha256": ds.semantic_hash([query]),
                             "candidates": [{"product_id": p["product_id"], "sources": [{"route": "test_fixture"}]}]})
        manifest["pool_files"][query["query_id"]] = ds.digest(path.read_bytes())
        ds.write_json(self.base / "manifest.json", manifest)
        ds.sync_labels(self.base, manifest)
        return query, p

    def test_bilingual_quota_and_semantic_groups(self):
        rows = bilingual_queries()
        self.assertEqual(len(rows), 20)
        self.assertEqual(Counter(q["category"] for q in rows), ADDED_CATEGORIES)
        self.assertEqual(sum(ADDED_CATEGORIES.values()), 20)
        self.assertEqual(sum(V2_TYPES.values()), 120)
        self.assertEqual([q["query_id"] for q in rows], [f"SQ{i}" for i in range(101, 121)])
        for q in rows:
            self.assertRegex(q["query"], r"[\u4e00-\u9fff]")
            self.assertRegex(q["query"], r"[a-z]{3,}")
        self.assertEqual(rows[3]["intent_group_id"], "SI003")
        self.assertEqual(rows[10]["intent_group_id"], "SI067")
        self.assertEqual(rows[16]["intent_group_id"], "SI008")

    def test_inheritance_exact_and_no_approval_for_additions(self):
        manifest, products, queries = ds.load(self.base)
        self.assertEqual(queries[:100], ds.read_rows(ds.DEFAULT_BASE / "queries.jsonl"))
        self.assertEqual(ds.read_rows(self.base / "qrels.jsonl"), ds.read_rows(ds.DEFAULT_BASE / "qrels.jsonl"))
        self.assertEqual((self.base / "catalog.csv.gz").read_bytes(), (ds.DEFAULT_BASE / "catalog.csv.gz").read_bytes())
        report = ds.validate(self.base)
        self.assertEqual(report["human_reviewed_queries"], 100)
        self.assertEqual(report["audit_pending"], 0)
        self.assertEqual(report["query_count"], 120)
        self.assertTrue(all(q["review"]["status"] == "pending" for q in queries[100:]))
        with self.assertRaisesRegex(ValueError, "Publication blocked: 120"):
            ds.publish(self.base)
        self.assertFalse((self.base / "release.json").exists())
        with self.assertRaisesRegex(ValueError, "empty"):
            ds.extend(self.base)

    def test_inherited_review_and_provenance_tampering_rejected(self):
        path = self.base / "queries.jsonl"
        old = ds.read_rows(path)
        queries = copy.deepcopy(old)
        queries[0]["review"]["notes"] = "changed"
        ds.write_rows(path, queries)
        with self.assertRaisesRegex(ValueError, "Inherited V1"):
            ds.validate(self.base)
        ds.write_rows(path, old)
        rows = ds.read_rows(self.base / "qrels.jsonl")
        rows[0]["reason"] += " changed"
        ds.write_rows(self.base / "qrels.jsonl", rows)
        with self.assertRaisesRegex(ValueError, "Inherited V1"):
            ds.validate(self.base)
        shutil.copyfile(self.seed / "qrels.jsonl", self.base / "qrels.jsonl")
        with (self.base / "provenance/release.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "provenance"):
            ds.validate(self.base)

    def test_suggestions_do_not_enter_gold_and_audits_do_not_reselect_old(self):
        original_rows = ds.read_rows(self.base / "qrels.jsonl")
        query, product = self.add_pool()
        report = annotate(self.base)
        rows = ds.read_rows(self.base / "qrels.jsonl")
        self.assertEqual(rows[:-1], original_rows)
        self.assertEqual(rows[-1]["grade"], 3)
        self.assertEqual(rows[-1]["review"]["status"], "pending")
        self.assertFalse(rows[-1]["ai_review"]["human_confirmed"])
        self.assertEqual(ds.validate(self.base)["audit_pending"], 1)
        manifest = ds.read_json(self.base / "manifest.json")
        self.assertEqual(ds.sampled_keys(rows, manifest) & {(r["query_id"], r["product_id"]) for r in original_rows},
                         ds.audit_keys(original_rows))
        exported = ds.read_rows(self.base / "records.jsonl")
        self.assertEqual(exported[100]["relevant_product_ids"], [])
        self.assertEqual(exported[100]["relevance_score"], {})
        self.assertEqual(exported[100]["suggested_relevant_product_ids"], [product["product_id"]])
        self.assertEqual(exported[100]["products"][0]["price"], product["price"])
        for record in exported[:100]:
            self.assertEqual(set(record["relevant_product_ids"]),
                             {pid for pid, grade in record["relevance_score"].items() if grade >= 2})
        review_path = self.base / "review_batch_6.md"
        before = review_path.read_bytes()
        ds.export_review(self.base)
        self.assertEqual(before, review_path.read_bytes())
        self.assertNotIn(b"test_fixture", before)
        self.assertIn(b"SQ101", before)
        self.assertIn(b"SQ120", before)
        self.assertNotIn(b"SQ100", before)
        self.assertEqual(ds.validate(self.base)["human_reviewed_judgments"], len(original_rows))

    def test_complete_v2_release_with_test_only_approvals(self):
        manifest, products, queries = ds.load(self.base)
        fixture_review = {"status": "approved", "reviewer": "UNIT TEST FIXTURE ONLY",
                          "reviewed_at": "2000-01-01", "notes": "not a real human approval"}
        rows = ds.read_rows(self.base / "qrels.jsonl")
        for query in queries[100:]:
            p = next(p for p in products if not any(ds.constraint_issues(p, query["hard_constraints"])))
            path = self.base / "pools" / (query["query_id"] + ".json")
            ds.write_json(path, {"query_id": query["query_id"], "query_sha256": ds.semantic_hash([query]),
                                 "candidates": [{"product_id": p["product_id"], "sources": [{"route": "test_fixture"}]}]})
            manifest["pool_files"][query["query_id"]] = ds.digest(path.read_bytes())
            query["review"] = copy.deepcopy(fixture_review)
            rows.append({"query_id": query["query_id"], "product_id": p["product_id"], "grade": 3,
                         "reason": "UNIT TEST FIXTURE ONLY", "evidence": [{"field": "category", "value": p["category"]}],
                         "review": copy.deepcopy(fixture_review), "spot_check": copy.deepcopy(fixture_review),
                         "disputed": False, "adjudication": ds.pending()})
        ds.write_json(self.base / "manifest.json", manifest)
        ds.write_rows(self.base / "queries.jsonl", queries)
        ds.write_rows(self.base / "qrels.jsonl", rows)
        self.assertTrue(ds.validate(self.base)["publish_ready"])
        self.assertEqual(ds.publish(self.base)["status"], "PUBLISHED")
        release = ds.read_json(self.base / "release.json")
        self.assertIn("records.jsonl", release["files"])
        self.assertIn("provenance/release.json", release["files"])
        self.assertEqual(len(ds.read_rows(self.base / "records.jsonl")), 120)
        with self.assertRaisesRegex(ValueError, "immutable"):
            ds.export_records(self.base)
        path = self.base / "records.jsonl"
        path.write_bytes(path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Published artifact changed"):
            ds.validate(self.base)


if __name__ == "__main__":
    unittest.main()
