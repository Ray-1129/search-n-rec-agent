"""Module 2 acceptance. Default is offline; --live explicitly calls the configured LLM."""
import argparse
import json
from pathlib import Path

from retrieval.llm import LLMResponseError, LLMUnavailable
from retrieval.service import RecallRequest, get_engine

def run_checks(engine, live=False):
    checks = []
    for method, payload in [
        ("two_tower_2000_top500", {"user_id": "U0001", "method": "two_tower", "product_limit": 2000}),
        ("strategy", {"query": "奶瓶", "method": "strategy"}),
        ("hybrid", {"query": "奶瓶", "method": "hybrid"}),
    ]:
        result = engine.recall(RecallRequest(**payload))
        passed = result["status"] == "ok" and result["returned_count"] == 500
        passed = passed and len({p["product_id"] for p in result["results"]}) == 500
        checks.append({"check": method, "passed": passed, "returned_count": result["returned_count"]})
    if live:
        for method, include in [("llm", False), ("hybrid", True)]:
            try:
                result = engine.recall(RecallRequest(query="奶瓶，不要玻璃", method=method,
                                                    include_llm=include, sample_size=10, top_k=5))
                passed = result.get("llm_status") == "ok" and result["route_counts"].get("llm", 0) > 0
                checks.append({"check": method + "_live", "passed": passed,
                               "llm_status": result.get("llm_status"), "returned_count": result["returned_count"],
                               "warnings": result["warnings"]})
            except (LLMUnavailable, LLMResponseError) as exc:
                checks.append({"check": method + "_live", "passed": False, "message": str(exc)})
    return {"passed": all(c["passed"] for c in checks),
            "live_llm": "attempted" if live else "not_run",
            "configuration": engine.llm.configuration_status(), "checks": checks}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Make two small real LLM requests; provider usage may be billed.")
    parser.add_argument("--output", type=Path, help="Optional sanitized JSON acceptance report.")
    args = parser.parse_args()
    try:
        report = run_checks(get_engine(), args.live)
    except (OSError, ValueError, LLMUnavailable):
        print("Local artifacts could not be loaded. Run python -m tools.prepare_retrieval and retry.")
        return 1
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
