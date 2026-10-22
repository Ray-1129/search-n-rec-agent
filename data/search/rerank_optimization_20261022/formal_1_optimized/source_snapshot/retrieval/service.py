"""Shared filtering, three recall routes, and reciprocal-rank fusion."""
import csv
import json
from functools import lru_cache
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field, model_validator

from agent.query_understanding import understand_query
from retrieval.catalog import DATA, ROOT, eligible, fingerprint, load_products, subset_indices
from retrieval.features import Features
from retrieval.llm import BATCH_SIZE, LLMRecall, LLMResponseError, LLMUnavailable, sample_candidates
from retrieval.strategy import Strategy
from retrieval.two_tower import TwoTower

class RecallRequest(BaseModel):
    query: str | None = Field(default=None, min_length=1, max_length=2000, strict=True)
    user_id: str | None = Field(default=None, min_length=1, max_length=64, strict=True)
    method: Literal["two_tower", "strategy", "llm", "hybrid"] = "hybrid"
    top_k: int = Field(default=500, ge=1, le=1000, strict=True)
    product_limit: int | None = Field(default=None, ge=1, le=20000, strict=True)
    sample_size: int = Field(default=80, ge=1, le=200, strict=True)
    seed: int = Field(default=42, ge=0, le=2147483647, strict=True)
    include_llm: bool = False

    @model_validator(mode="after")
    def check_inputs(self):
        if self.query is None and self.user_id is None:
            raise ValueError("Provide query or user_id")
        if self.method in {"strategy", "llm"} and self.query is None:
            raise ValueError("This recall method requires query")
        if self.include_llm and (self.method != "hybrid" or self.query is None):
            raise ValueError("include_llm requires hybrid method and query")
        return self

class RecallEngine:
    def __init__(self, llm=None):
        self.products = load_products()
        self.by_id = {p["product_id"]: i for i, p in enumerate(self.products)}
        model_dir = ROOT / "models/retrieval"
        metadata = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
        if metadata["catalog_sha256"] != fingerprint(self.products):
            raise ValueError("Product catalog changed; rerun python -m tools.prepare_retrieval.")
        self.features = Features(metadata["categories"], metadata["brands"])
        self.model = TwoTower.load(model_dir / "two_tower.npz")
        self.item_vectors = self.model.encode(self.features.product_matrix(self.products), "i")
        self.users = {}
        with (DATA / "users.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                row["preferred_categories"] = json.loads(row["preferred_categories"])
                row["preferred_brands"] = json.loads(row["preferred_brands"])
                row["budget_target"] = float(row["budget_target"])
                self.users[row["user_id"]] = row
        self.strategy = Strategy(self.products)
        self.llm = llm or LLMRecall()

    def recall(self, request, user_override=None):
        parsed = understand_query(request.query) if request.query is not None else None
        base = {"method": request.method, "requested_k": request.top_k,
                "parsed_query": parsed.model_dump() if parsed else None,
                "catalog_count": len(self.products), "pool_count": 0, "eligible_count": 0,
                "returned_count": 0, "results": [], "route_counts": {}, "warnings": []}
        if parsed and parsed.status != "ready":
            return dict(base, status=parsed.status, message=parsed.message)
        user = user_override if user_override is not None else (self.users.get(request.user_id) if request.user_id else None)
        if request.user_id and user is None:
            raise KeyError("Unknown user_id")
        pool = subset_indices(self.products, request.product_limit)
        allowed = [i for i in pool if eligible(self.products[i], parsed)]
        base.update(pool_count=len(pool), eligible_count=len(allowed))
        if not allowed:
            return dict(base, status="ok", message="没有符合条件的商品；未放宽过滤条件。")
        if parsed and "age_months" in parsed.attributes:
            base["warnings"].append("Age is checked only where catalog age_range exists; missing metadata does not establish suitability.")
        routes, reasons = {}, {}
        if request.method in {"two_tower", "hybrid", "llm"}:
            vector = self.features.user_vector(user, parsed)
            scores = self.item_vectors @ self.model.encode(vector[None, :], "u")[0]
            ranked = sorted(allowed, key=lambda i: (-float(scores[i]), self.products[i]["product_id"]))
            if request.method != "llm":
                routes["two_tower"] = [(i, float(scores[i])) for i in ranked[:request.top_k]]
        if request.method in {"strategy", "hybrid"}:
            if parsed:
                scores = self.strategy.scores(parsed)
                ranked_strategy = sorted((i for i in allowed if scores.get(i, 0) > 0),
                                         key=lambda i: (-scores[i], self.products[i]["product_id"]))
                routes["strategy"] = [(i, scores[i]) for i in ranked_strategy[:request.top_k]]
            else:
                base["warnings"].append("Strategy route skipped: user-only recommendations have no parsed keywords.")
        if request.method == "llm" or request.include_llm:
            sample = sample_candidates(ranked, request.sample_size, request.seed)
            base["sampled_count"] = len(sample)
            base["llm_batches_planned"] = (len(sample) + BATCH_SIZE - 1) // BATCH_SIZE
            try:
                items = self.llm.recall(request.query, [self.products[i] for i in sample], request.top_k)
                routes["llm"] = [(self.by_id[item["product_id"]], item["score"]) for item in items]
                reasons = {self.by_id[item["product_id"]]: item["reason"] for item in items}
                base["llm_status"] = "ok"
            except (LLMUnavailable, LLMResponseError) as exc:
                if request.method == "llm":
                    raise
                base["llm_status"] = "unavailable" if isinstance(exc, LLMUnavailable) else "failed"
                base["warnings"].append(str(exc))
        fused, sources, raw = {}, {}, {}
        for name, hits in routes.items():
            for rank, (index, score) in enumerate(hits, 1):
                fused[index] = fused.get(index, 0) + 1 / (60 + rank)
                sources.setdefault(index, []).append(name)
                raw.setdefault(index, {})[name] = score
        if request.method == "hybrid":
            order = sorted(fused, key=lambda i: (-fused[i], self.products[i]["product_id"]))
            result_scores = fused
        else:
            hits = routes.get(request.method, [])
            order = [i for i, _ in hits]
            result_scores = dict(hits)
        results = []
        for index in order[:request.top_k]:
            product = self.products[index]
            results.append({key: product[key] for key in ["product_id", "title", "category", "brand", "price", "attributes"]})
            results[-1].update(score=round(result_scores[index], 6), sources=sources[index],
                               route_scores=raw[index], reason=reasons.get(index, ""))
        base.update(results=results, returned_count=len(results), route_counts={name: len(hits) for name, hits in routes.items()})
        if len(results) < request.top_k:
            base["warnings"].append("Fewer than top_k matches; filters/sample limits were not relaxed to pad results.")
        return dict(base, status="ok", message="召回完成。", score_type="rrf" if request.method == "hybrid" else request.method)

@lru_cache(maxsize=1)
def get_engine():
    return RecallEngine()
