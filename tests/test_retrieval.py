import asyncio
import csv
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from pydantic import ValidationError

from retrieval.catalog import DATA, ROOT, eligible, subset_indices
from retrieval.llm import LLMRecall, LLMResponseError, LLMUnavailable, sample_candidates
from retrieval.service import RecallEngine, RecallRequest, get_engine
from retrieval.two_tower import TwoTower
from agent.query_understanding import understand_query
from test_query_understanding import request

def fake_llm(payload):
    task = json.loads(payload["messages"][1]["content"])
    items = [{"product_id": p["product_id"], "score": .9, "reason": "test fixture"}
             for p in task["candidates"][:task["limit"]]]
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"items": items})}}]}

class RecallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = get_engine()

    def test_two_tower_full_catalog_500(self):
        output = self.engine.recall(RecallRequest(user_id="U0001", method="two_tower"))
        self.assertEqual(output["catalog_count"], 20000)
        self.assertEqual(output["returned_count"], 500)
        self.assertEqual(len({p["product_id"] for p in output["results"]}), 500)
        scores = [p["score"] for p in output["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_exact_2000_candidate_pool(self):
        output = self.engine.recall(RecallRequest(user_id="U0001", method="two_tower", product_limit=2000))
        self.assertEqual(output["pool_count"], 2000)
        self.assertEqual(output["returned_count"], 500)
        indices = subset_indices(self.engine.products, 2000)
        self.assertEqual(len({self.engine.products[i]["category"] for i in indices}), 10)
        self.assertTrue({p["product_id"] for p in output["results"]} <= {self.engine.products[i]["product_id"] for i in indices})

    def test_personalization(self):
        a = self.engine.recall(RecallRequest(user_id="U0001", method="two_tower", top_k=20))
        b = self.engine.recall(RecallRequest(user_id="U0002", method="two_tower", top_k=20))
        self.assertNotEqual([p["product_id"] for p in a["results"]], [p["product_id"] for p in b["results"]])

    def test_constraints_all_local_routes(self):
        query = "贝亲奶瓶，PPSU，预算100到200元"
        parsed = understand_query(query)
        for method in ["two_tower", "strategy", "hybrid"]:
            with self.subTest(method=method):
                output = self.engine.recall(RecallRequest(query=query, method=method))
                self.assertGreater(output["returned_count"], 0)
                self.assertTrue(all(eligible(p, parsed) for p in output["results"]))
                self.assertEqual(len({p["product_id"] for p in output["results"]}), output["returned_count"])
                self.assertLess(output["returned_count"], 500)

    def test_exclusions(self):
        output = self.engine.recall(RecallRequest(query="奶瓶，不要贝亲，不要玻璃", method="strategy"))
        self.assertGreater(output["returned_count"], 0)
        for item in output["results"]:
            self.assertNotEqual(item["brand"], "贝亲")
            self.assertNotEqual(item["attributes"]["material"], "玻璃")

    def test_age_and_coating_filters(self):
        output = self.engine.recall(RecallRequest(query="给6个月宝宝买奶粉"))
        self.assertEqual(output["returned_count"], 0)  # CSV only has stage 3/4 milk.
        output = self.engine.recall(RecallRequest(query="316L无涂层16cm奶锅"))
        self.assertGreater(output["returned_count"], 0)
        for item in output["results"]:
            self.assertIs(item["attributes"]["coating"], False)
            self.assertEqual(item["attributes"]["size"], "16cm")

    def test_off_topic_and_conflicting_query(self):
        for query, expected in [("今天是什么日子", "out_of_scope"), ("奶瓶和奶粉", "clarify")]:
            output = self.engine.recall(RecallRequest(query=query))
            self.assertEqual(output["status"], expected)
            self.assertEqual(output["results"], [])

    def test_empty_pool(self):
        output = self.engine.recall(RecallRequest(query="奶瓶预算0元"))
        self.assertEqual(output["returned_count"], 0)

    def test_strategy_keywords(self):
        output = self.engine.recall(RecallRequest(query="洗奶瓶的，400ml", method="strategy", top_k=50))
        self.assertEqual(output["returned_count"], 50)
        self.assertTrue(all(p["category"] == "奶瓶清洗剂" and p["attributes"]["volume_ml"] == 400 for p in output["results"]))

    def test_hybrid_fusion_and_scores(self):
        output = self.engine.recall(RecallRequest(query="贝亲奶瓶", top_k=1000))
        self.assertEqual(output["score_type"], "rrf")
        self.assertEqual(output["returned_count"], output["eligible_count"])
        self.assertEqual(set(output["route_counts"]), {"two_tower", "strategy"})
        self.assertTrue(any(len(p["sources"]) == 2 for p in output["results"]))

    def test_llm_mock_grounded_and_sampled(self):
        with patch.object(self.engine, "llm", LLMRecall(transport=fake_llm)):
            output = self.engine.recall(RecallRequest(query="奶瓶，不要玻璃", method="llm", sample_size=30))
        self.assertEqual(output["llm_status"], "ok")
        self.assertEqual(output["returned_count"], 30)
        self.assertEqual(output["sampled_count"], 30)
        self.assertTrue(all(p["attributes"]["material"] != "玻璃" for p in output["results"]))

    def test_llm_unconfigured_and_hybrid_degradation(self):
        with patch.object(self.engine, "llm", LLMRecall(endpoint="", model="")):
            with self.assertRaises(LLMUnavailable):
                self.engine.recall(RecallRequest(query="奶瓶", method="llm"))
            output = self.engine.recall(RecallRequest(query="奶瓶", include_llm=True))
            self.assertEqual(output["llm_status"], "unavailable")
            self.assertEqual(output["returned_count"], 500)
            self.assertNotIn("llm", output["route_counts"])

    def test_user_only_hybrid(self):
        output = self.engine.recall(RecallRequest(user_id="U0001"))
        self.assertEqual(output["returned_count"], 500)
        self.assertEqual(set(output["route_counts"]), {"two_tower"})

    def test_request_validation(self):
        for payload in [{}, {"query": "x", "top_k": 0}, {"query": "x", "top_k": 1001},
                        {"query": "x", "sample_size": 201}, {"query": "x", "method": "bad"},
                        {"user_id": "U0001", "method": "llm"}, {"query": "x", "top_k": "500"}]:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                RecallRequest(**payload)

    def test_stale_catalog_rejected(self):
        changed = [dict(p) for p in self.engine.products]
        changed[0]["price"] += 1
        with patch("retrieval.service.load_products", return_value=changed):
            with self.assertRaisesRegex(ValueError, "catalog changed"):
                RecallEngine()

    def test_saved_dataset_integrity(self):
        with (DATA / "users.csv").open(encoding="utf-8-sig", newline="") as stream:
            users = list(csv.DictReader(stream))
        with (DATA / "interactions.csv").open(encoding="utf-8-sig", newline="") as stream:
            events = list(csv.DictReader(stream))
        self.assertEqual(len(users), 1000)
        self.assertEqual(len(events), 24000)
        user_ids, product_ids = {u["user_id"] for u in users}, set(self.engine.by_id)
        pairs = set()
        counts = {}
        for event in events:
            self.assertIn(event["user_id"], user_ids)
            self.assertIn(event["product_id"], product_ids)
            pair = event["user_id"], event["product_id"]
            self.assertNotIn(pair, pairs)
            pairs.add(pair)
            counts[event["split"]] = counts.get(event["split"], 0) + 1
        self.assertEqual(counts, {"train": 16000, "validation": 4000, "test": 4000})

class ModelTests(unittest.TestCase):
    def test_analytic_gradient(self):
        model = TwoTower(5, 4, 3)
        model.params = {k: v.astype(np.float64) for k, v in model.params.items()}
        rng = np.random.default_rng(1)
        arrays = [rng.normal(size=(3, 5)) for _ in range(3)]
        _, grads = model.loss_and_gradients(*arrays)
        for name, weight in model.params.items():
            index, epsilon = (0, 0), 1e-6
            original = weight[index]
            weight[index] = original + epsilon
            above = model.loss_and_gradients(*arrays)[0]
            weight[index] = original - epsilon
            below = model.loss_and_gradients(*arrays)[0]
            weight[index] = original
            self.assertAlmostEqual(grads[name][index], (above - below) / (2 * epsilon), places=6)

    def test_save_load_exact(self):
        model = TwoTower(5, 4, 3)
        inputs = np.eye(5, dtype=np.float32)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.npz"
            model.save(path)
            restored = TwoTower.load(path)
        np.testing.assert_array_equal(model.encode(inputs, "u"), restored.encode(inputs, "u"))
        np.testing.assert_array_equal(model.encode(inputs, "i"), restored.encode(inputs, "i"))

    def test_training_improves_heldout_over_baseline(self):
        report = json.loads((DATA / "training_report.json").read_text(encoding="utf-8"))
        self.assertLess(report["loss_history"][-1], report["loss_history"][0])
        self.assertGreater(report["test_metrics"]["recall_at_500"], report["test_metrics"]["popularity_recall_at_500"])

class LLMTests(unittest.TestCase):
    def test_deterministic_unique_sample(self):
        first = sample_candidates(list(range(500)), 80, 42)
        self.assertEqual(first, sample_candidates(list(range(500)), 80, 42))
        self.assertEqual(len(set(first)), 80)

    def test_invalid_llm_outputs_rejected(self):
        candidate = {"product_id": "a", "title": "奶瓶", "category": "奶瓶", "brand": "贝亲", "price": 1, "attributes": {}}
        for content in [
            '{"items":[{"product_id":"foreign","score":0.9}]}',
            '{"items":[{"product_id":"a","score":2}]}',
            '{"items":[{"product_id":"a","score":NaN}]}',
            '{"items":[{"product_id":"a","score":true}]}',
            '{"items":[{"product_id":"a","score":0.9},{"product_id":"a","score":0.8}]}',
            'not json',
        ]:
            transport = lambda payload: {"choices": [{"message": {"content": content}}]}
            with self.subTest(content=content), self.assertRaises(LLMResponseError):
                LLMRecall(transport=transport).recall("奶瓶", [candidate], 1)

    def test_http_adapter_with_local_fixture(self):
        captured = {}
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                captured["payload"] = payload
                captured["authorization"] = self.headers.get("Authorization")
                response = json.dumps(fake_llm(payload)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        try:
            client = LLMRecall(endpoint=f"http://127.0.0.1:{server.server_port}/chat/completions",
                               model="fixture-model", api_key="fixture-key")
            candidate = {"product_id": "a", "title": "奶瓶", "category": "奶瓶", "brand": "贝亲", "price": 100, "attributes": {}}
            items = client.recall("奶瓶", [candidate], 1)
            self.assertEqual(items[0]["product_id"], "a")
            self.assertEqual(captured["payload"]["model"], "fixture-model")
            self.assertEqual(captured["authorization"], "Bearer fixture-key")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_network_failure_sanitized(self):
        client = LLMRecall(endpoint="https://example.invalid/chat/completions", model="test")
        with patch("urllib.request.OpenerDirector.open", side_effect=TimeoutError("secret")):
            with self.assertRaises(LLMResponseError) as caught:
                client._post({"model": "test"})
        self.assertNotIn("secret", str(caught.exception))

class RecallApiTests(unittest.TestCase):
    def test_real_asgi_endpoint(self):
        status, body = asyncio.run(request("/recall", {"user_id": "U0001", "method": "two_tower", "product_limit": 2000}))
        self.assertEqual(status, 200)
        self.assertEqual(body["returned_count"], 500)

    def test_llm_bad_response_status(self):
        engine = get_engine()
        client = LLMRecall(transport=lambda _: {"choices": []})
        with patch.object(engine, "llm", client):
            self.assertEqual(asyncio.run(request("/recall", {"query": "奶瓶", "method": "llm"}))[0], 502)

    def test_api_errors(self):
        self.assertEqual(asyncio.run(request("/recall", {}))[0], 422)
        # HTTP identity comes from the session; supplied demo IDs are ignored.
        self.assertEqual(asyncio.run(request("/recall", {"user_id": "missing"}))[0], 200)
        engine = get_engine()
        with patch.object(engine, "llm", LLMRecall(endpoint="", model="")):
            self.assertEqual(asyncio.run(request("/recall", {"query": "奶瓶", "method": "llm"}))[0], 503)

if __name__ == "__main__":
    unittest.main()
