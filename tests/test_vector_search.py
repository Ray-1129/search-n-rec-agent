"""Offline FAISS behavior, index integrity, and ASGI boundary tests."""
import asyncio
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from retrieval.vector_search import (
    MODEL_ID, MODEL_REVISION, QUERY_INSTRUCTION, TextEncoder,
    VectorSearch, VectorUnavailable, build_index, normalized, product_document,
)
from test_query_understanding import request


def catalog():
    return [
        {"product_id": pid, "title": title, "category": "奶锅", "brand": "模拟",
         "description": "适合制作辅食", "attributes": {"coating": False}, "price": 89}
        for pid, title in [("C", "小奶锅"), ("A", "辅食锅"), ("B", "炖锅")]
    ]


class FixtureEncoder:
    def encode_documents(self, documents, batch_size=32):
        return np.array([[2, 0], [1, 0], [0, 4]], dtype=np.float32)

    def encode_query(self, query):
        return np.array([[3, 0]], dtype=np.float32)


class DocumentTests(unittest.TestCase):
    def test_document_contains_required_fields_and_stable_attributes(self):
        product = catalog()[0]
        product["attributes"] = {"z": 1, "a": False}
        document = product_document(product)
        for text in [product["title"], product["category"], product["description"], '"a": false']:
            self.assertIn(text, document)
        reversed_product = dict(product, attributes={"a": False, "z": 1})
        self.assertEqual(document, product_document(reversed_product))

    def test_invalid_vectors(self):
        for values in [[[0, 0]], [[float("nan"), 1]], [[float("inf"), 1]], [1, 2], [[]]]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                normalized(values, 1)

    @unittest.skipUnless(importlib.util.find_spec("sentence_transformers"), "optional model dependency")
    def test_pinned_offline_encoder_and_query_instruction(self):
        with patch("sentence_transformers.SentenceTransformer") as factory:
            encoder = TextEncoder()
            self.assertEqual(factory.call_args.args, (MODEL_ID,))
            self.assertEqual(factory.call_args.kwargs["revision"], MODEL_REVISION)
            self.assertTrue(factory.call_args.kwargs["local_files_only"])
            self.assertFalse(factory.call_args.kwargs["trust_remote_code"])
            encoder.encode_query("辅食小锅")
            self.assertEqual(factory.return_value.encode.call_args.args[0],
                             [QUERY_INSTRUCTION + "辅食小锅"])
            encoder.encode_documents(["document"])
            self.assertEqual(factory.return_value.encode.call_args.args[0], ["document"])


@unittest.skipUnless(importlib.util.find_spec("faiss"), "install requirements-embedding.txt")
class VectorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "products.npz"
        self.products = catalog()
        self.encoder = FixtureEncoder()
        build_index(self.products, self.encoder, self.path)

    def engine(self, **kwargs):
        return VectorSearch(self.products, self.encoder, self.path, **kwargs)

    def test_roundtrip_cosine_order_and_ties(self):
        engine = self.engine()
        results = engine.search("小奶锅", 100)
        self.assertEqual([p["product_id"] for p in results], ["A", "C", "B"])
        self.assertEqual([p["score"] for p in results], [1, 1, 0])
        self.assertEqual(engine.search("小奶锅", 1)[0]["product_id"], "A")
        self.assertEqual(engine.metadata["product_count"], 3)

    def test_stale_catalog_and_reordered_ids_rejected(self):
        changed = copy.deepcopy(self.products)
        changed[0]["description"] = "新的描述"
        for products in [changed, self.products[::-1]]:
            with self.subTest(products=products), self.assertRaises(VectorUnavailable):
                VectorSearch(products, self.encoder, self.path)

    def test_missing_and_corrupt_index(self):
        self.path.unlink()
        with self.assertRaises(VectorUnavailable):
            self.engine()
        self.path.write_bytes(b"not an index")
        with self.assertRaises(VectorUnavailable):
            self.engine()

    def test_wrong_model_version_rejected(self):
        with np.load(self.path, allow_pickle=False) as bundle:
            index = bundle["index"].copy()
            metadata = json.loads(str(bundle["metadata"].item()))
        metadata["model_revision"] = "another-model"
        np.savez(self.path, index=index, metadata=np.array(json.dumps(metadata)))
        with self.assertRaises(VectorUnavailable):
            self.engine()

    def test_non_object_metadata_rejected(self):
        with np.load(self.path, allow_pickle=False) as bundle:
            index = bundle["index"].copy()
        np.savez(self.path, index=index, metadata=np.array("[]"))
        with self.assertRaises(VectorUnavailable):
            self.engine()

    def test_wrong_dimension_rejected(self):
        engine = self.engine()
        with patch.object(self.encoder, "encode_query", return_value=[[1, 2, 3]]):
            with self.assertRaises(VectorUnavailable):
                engine.search("奶锅")

    def test_duplicate_and_empty_catalog_rejected(self):
        for products in [[], [self.products[0], self.products[0]]]:
            with self.assertRaises(ValueError):
                build_index(products, self.encoder, self.path)

    def test_failed_publish_preserves_old_index(self):
        original = self.path.read_bytes()
        with patch("retrieval.vector_search.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                build_index(self.products, self.encoder, self.path)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])
        self.assertEqual(len(self.engine().search("奶锅")), 3)

    def test_input_validation(self):
        engine = self.engine()
        for query in ["", "   ", "x" * 2001, None, 12]:
            with self.subTest(query=query), self.assertRaises(ValueError):
                engine.search(query)
        for top_k in [0, 1001, 2.5, True, "10"]:
            with self.subTest(top_k=top_k), self.assertRaises(ValueError):
                engine.search("奶锅", top_k)

    def test_real_faiss_asgi(self):
        engine = self.engine()
        with patch("backend.vector.vector_search", side_effect=engine.search):
            status, body = asyncio.run(request("/search/vector", {"query": " 奶锅 ", "top_k": 2}))
        self.assertEqual(status, 200)
        self.assertEqual(body["query"], "奶锅")
        self.assertEqual(body["returned_count"], 2)
        self.assertEqual(body["score_type"], "cosine")
        self.assertEqual(body["results"][0]["product_id"], "A")
        self.assertTrue(body["warnings"])


class VectorApiTests(unittest.TestCase):
    def test_validation_before_model_load(self):
        with patch("backend.vector.vector_search") as search:
            for payload in [{}, {"query": ""}, {"query": "  "}, {"query": 3},
                            {"query": "x" * 2001}, {"query": "奶锅", "top_k": 0},
                            {"query": "奶锅", "top_k": True}, {"query": "奶锅", "top_k": "10"}]:
                with self.subTest(payload=payload):
                    self.assertEqual(asyncio.run(request("/search/vector", payload))[0], 422)
            search.assert_not_called()

    def test_unavailable_returns_actionable_503(self):
        with patch("backend.vector.vector_search", side_effect=VectorUnavailable(
                "Run python -m tools.prepare_embeddings.")):
            status, body = asyncio.run(request("/search/vector", {"query": "奶锅"}))
        self.assertEqual(status, 503)
        self.assertIn("prepare_embeddings", body["detail"])


if __name__ == "__main__":
    unittest.main()
