import asyncio
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from retrieval.config import ConfigError, load_config, save_deepseek_key
from retrieval.llm import LLMRecall, LLMResponseError, LLMUnavailable
from retrieval.service import get_engine, RecallRequest
from tools.check_retrieval import run_checks
from test_query_understanding import request

def candidates(count):
    return [{"product_id": str(i), "title": "奶瓶", "category": "奶瓶", "brand": "贝亲",
             "price": 100, "attributes": {}} for i in range(count)]

def response_for(payload):
    task = json.loads(payload["messages"][1]["content"])
    items = [{"product_id": p["product_id"], "score": .8, "reason": "匹配"} for p in task["candidates"][:task["limit"]]]
    return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"items": items})}}]}

class DeepSeekTests(unittest.TestCase):
    def test_disabled_thinking_only_deepseek(self):
        for provider in ["deepseek", "compatible"]:
            seen = []
            def transport(payload):
                seen.append(payload)
                return response_for(payload)
            client = LLMRecall(provider=provider, endpoint="https://example.invalid/chat/completions", transport=transport)
            client.recall("奶瓶", candidates(1), 1)
            if provider == "deepseek":
                self.assertEqual(seen[0]["thinking"], {"type": "disabled"})
            else:
                self.assertNotIn("thinking", seen[0])

    def test_hostname_detects_deepseek(self):
        client = LLMRecall(provider="compatible", endpoint="https://api.deepseek.com/chat/completions")
        self.assertTrue(client.is_deepseek)

    def test_batching_covers_sample_and_caps_results(self):
        seen = []
        def transport(payload):
            task = json.loads(payload["messages"][1]["content"])
            seen.extend(p["product_id"] for p in task["candidates"])
            self.assertLessEqual(len(task["candidates"]), 40)
            return response_for(payload)
        output = LLMRecall(transport=transport).recall("奶瓶", candidates(95), 15)
        self.assertEqual(len(output), 15)
        self.assertEqual(set(seen), {str(i) for i in range(95)})
        self.assertEqual(len(seen), 95)

    def test_batch_failure_never_returns_partial_results(self):
        calls = []
        def transport(payload):
            calls.append(payload)
            return response_for(payload) if len(calls) == 1 else {"choices": []}
        with self.assertRaises(LLMResponseError):
            LLMRecall(transport=transport).recall("奶瓶", candidates(41), 50)
        self.assertEqual(len(calls), 2)

    def test_empty_or_truncated_output(self):
        for choice in [{"finish_reason": "length", "message": {"content": "{}"}},
                       {"finish_reason": "stop", "message": {"content": ""}},
                       {"finish_reason": "stop", "message": {"content": None}}]:
            with self.subTest(choice=choice), self.assertRaises(LLMResponseError):
                LLMRecall(transport=lambda _: {"choices": [choice]}).recall("奶瓶", candidates(1), 1)

    def test_empty_sample_never_calls_transport(self):
        transport = MagicMock()
        self.assertEqual(LLMRecall(transport=transport).recall("奶瓶", [], 1), [])
        transport.assert_not_called()

    def test_deepseek_requires_key_before_network(self):
        client = LLMRecall(provider="deepseek", api_key="")
        with self.assertRaises(LLMUnavailable):
            client.recall("奶瓶", candidates(1), 1)

    def test_http_401_message_and_no_retry_or_leak(self):
        client = LLMRecall(endpoint="https://example.invalid/chat/completions", model="test", provider="compatible")
        error = urllib.error.HTTPError(client.endpoint, 401, "secret-message", {}, io.BytesIO(b"secret-body"))
        with patch("urllib.request.OpenerDirector.open", side_effect=error) as opened:
            with self.assertRaises(LLMResponseError) as caught:
                client.recall("奶瓶", candidates(1), 1)
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))
        self.assertEqual(opened.call_count, 1)

    def test_transient_http_retry_bounded(self):
        client = LLMRecall(endpoint="https://example.invalid/chat/completions", model="test", provider="compatible")
        errors = [urllib.error.HTTPError(client.endpoint, 503, "", {}, io.BytesIO()) for _ in range(2)]
        with patch("urllib.request.OpenerDirector.open", side_effect=errors) as opened, patch("retrieval.llm.time.sleep"):
            with self.assertRaises(LLMResponseError):
                client.recall("奶瓶", candidates(1), 1)
        self.assertEqual(opened.call_count, 2)

    def test_invalid_url_and_status_redaction(self):
        client = LLMRecall(endpoint="https://example.invalid?key=secret", model="test", api_key="secret")
        status = client.configuration_status()
        self.assertFalse(status["configured"])
        self.assertTrue(status["key_present"])
        self.assertNotIn("secret", json.dumps(status))

class ConfigTests(unittest.TestCase):
    def test_round_trip_and_environment_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env.local"
            save_deepseek_key("sk-fixture", path)
            data = load_config(path, {"RECALL_LLM_MODEL": "override"})
            self.assertEqual(data["RECALL_LLM_MODEL"], "override")
            self.assertEqual(data["RECALL_LLM_API_KEY"], "sk-fixture")
            self.assertEqual(data["RECALL_LLM_PROVIDER"], "deepseek")

    def test_invalid_config_error_contains_no_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env.local"
            path.write_text('RECALL_LLM_API_KEY="secret', encoding="utf-8")
            with self.assertRaises(ConfigError) as caught:
                load_config(path, {})
            self.assertNotIn("secret", str(caught.exception))

    def test_reject_key_newline(self):
        with self.assertRaises(ConfigError):
            save_deepseek_key("sk-fixture\nother")

    def test_malformed_llm_config_does_not_break_local_recall(self):
        with patch("retrieval.llm.load_config", side_effect=ConfigError("Invalid local configuration.")):
            client = LLMRecall()
        engine = get_engine()
        with patch.object(engine, "llm", client):
            result = engine.recall(RecallRequest(query="奶瓶"))
            self.assertEqual(result["returned_count"], 500)
            result = engine.recall(RecallRequest(query="奶瓶", include_llm=True))
            self.assertEqual(result["llm_status"], "unavailable")
            self.assertEqual(result["returned_count"], 500)

    def test_status_api_is_local_and_redacted(self):
        engine = get_engine()
        client = LLMRecall(provider="deepseek", api_key="sk-fixture")
        with patch.object(engine, "llm", client), patch.object(client, "_post") as post:
            status, output = asyncio.run(request("/recall/status", method="GET"))
            self.assertEqual(status, 200)
            self.assertTrue(output["llm"]["configured"])
            self.assertNotIn("sk-fixture", json.dumps(output))
            post.assert_not_called()

    def test_acceptance_offline_never_calls_llm(self):
        engine = get_engine()
        with patch.object(engine.llm, "recall") as call:
            report = run_checks(engine)
            self.assertTrue(report["passed"])
            self.assertEqual(report["live_llm"], "not_run")
            call.assert_not_called()

if __name__ == "__main__":
    unittest.main()
