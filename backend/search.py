"""Week 1 unified search API; no LLM, personalization, or hard constraints."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from retrieval.hybrid_search import RRF_CONSTANT, candidate_depth, hybrid_search
from retrieval.keyword_search import search_by_keyword
from retrieval.vector_search import MODEL_ID, VectorUnavailable, vector_search

router = APIRouter(tags=["基础商品搜索"])

class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000, strict=True)
    top_k: int = Field(default=10, ge=1, le=1000, strict=True)
    method: Literal["bm25", "vector", "hybrid"] = "hybrid"

    @field_validator("query")
    @classmethod
    def nonblank_query(cls, value):
        if not value.strip():
            raise ValueError("query cannot be blank")
        return value.strip()

@router.post("/search")
def search(request: SearchRequest):
    functions = {"bm25": search_by_keyword, "vector": vector_search, "hybrid": hybrid_search}
    try:
        results = functions[request.method](request.query, request.top_k)
    except VectorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Product catalog unavailable; check data/week1_task2/products.csv.") from exc
    if request.method != "hybrid":
        results = [dict(p, sources=[request.method], route_scores={request.method: p["score"]},
                        route_ranks={request.method: rank})
                   for rank, p in enumerate(results, 1)]
    response = {"query": request.query, "method": request.method,
                "requested_k": request.top_k, "returned_count": len(results),
                "score_type": {"bm25": "bm25", "vector": "cosine", "hybrid": "rrf"}[request.method],
                "results": results,
                "warnings": ["基础文本检索不执行预算、否定条件等硬过滤；相似度不代表满足全部约束。"]}
    if request.method in {"vector", "hybrid"}:
        response["model"] = MODEL_ID
    if request.method == "hybrid":
        response["fusion"] = {"method": "rrf", "constant": RRF_CONSTANT,
                              "candidate_k_per_route": candidate_depth(request.top_k)}
    return response
