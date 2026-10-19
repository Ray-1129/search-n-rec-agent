"""Offline real-model smoke check for the unified search API (no provider calls)."""
import argparse
import asyncio
import json
import math
import time
from pathlib import Path

from main import app

async def call_search(payload):
    raw = json.dumps(payload).encode()
    messages = []
    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}
    async def send(message):
        messages.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "method": "POST", "scheme": "http", "path": "/search", "raw_path": b"/search",
             "query_string": b"", "headers": [(b"content-type", b"application/json")],
             "client": ("127.0.0.1", 1), "server": ("local-test", 80), "root_path": ""}
    await app(scope, receive, send)
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    body = json.loads(b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body"))
    return status, body

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    query = "宝宝辅食奶锅"
    cases = []
    for method in ["bm25", "vector", "hybrid"]:
        start = time.perf_counter()
        status, body = asyncio.run(call_search({"query": query, "top_k": 10, "method": method}))
        results = body.get("results", [])
        scores = [p["score"] for p in results]
        passed = (status == 200 and len(results) == 10
                  and len({p["product_id"] for p in results}) == 10
                  and all(math.isfinite(s) for s in scores)
                  and scores == sorted(scores, reverse=True)
                  and results[0]["category"] == "辅食奶锅")
        cases.append({"method": method, "http_status": status, "passed": passed,
                      "elapsed_ms_including_lazy_load": round((time.perf_counter() - start) * 1000, 2),
                      "response": body})
    report = {"passed": all(c["passed"] for c in cases),
              "scope": "One-query real-model API smoke test; not the full Week 1 demo or relevance evaluation.",
              "query": query, "cases": cases}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "scope": report["scope"],
                      "cases": [{k: c[k] for k in ["method", "http_status", "passed"]} for c in cases]}, indent=2))
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
