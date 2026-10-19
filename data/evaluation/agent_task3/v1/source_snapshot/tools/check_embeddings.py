"""Run real-model smoke checks; all model files must already be local."""
import argparse
import json
import math
import time
from pathlib import Path

from retrieval.vector_search import get_vector_engine

QUERIES = [
    ("宝宝喝奶用的瓶子", "奶瓶"),
    ("清洗奶瓶用的清洁液", "奶瓶清洗剂"),
    ("给宝宝煮辅食的小锅", "辅食奶锅"),
    ("婴儿用的纸尿裤", "纸尿裤"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    engine = get_vector_engine()
    load_seconds = time.perf_counter() - start
    categories = {p["category"] for p in engine.products}
    if any(expected not in categories for _, expected in QUERIES):
        raise ValueError("Smoke-case category is not present in the catalog")
    cases = []
    for query, expected in QUERIES:
        start = time.perf_counter()
        results = engine.search(query, 10)
        passed = (
            len(results) == min(10, len(engine.products))
            and len({p["product_id"] for p in results}) == len(results)
            and all(math.isfinite(p["score"]) and -1.000001 <= p["score"] <= 1.000001 for p in results)
            and [p["score"] for p in results] == sorted((p["score"] for p in results), reverse=True)
            and bool(results) and results[0]["category"] == expected
        )
        cases.append({"query": query, "expected_top_category": expected, "passed": passed,
                      "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                      "results": [{k: p[k] for k in ["product_id", "title", "category", "score"]}
                                  for p in results]})
    report = {"passed": all(case["passed"] for case in cases),
              "scope": "Four real-model smoke cases, not a relevance benchmark.",
              "model": engine.metadata["model_id"],
              "model_revision": engine.metadata["model_revision"],
              "catalog_sha256": engine.metadata["catalog_sha256"],
              "product_count": len(engine.products), "dimension": engine.index.d,
              "model_load_seconds": round(load_seconds, 2), "cases": cases}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
