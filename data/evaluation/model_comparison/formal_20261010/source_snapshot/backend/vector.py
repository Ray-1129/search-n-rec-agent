"""Standalone semantic retrieval API for Week 1 Task 4."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from retrieval.vector_search import MODEL_ID, VectorUnavailable, vector_search

router = APIRouter(tags=["文本向量检索"])


class VectorSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000, strict=True)
    top_k: int = Field(default=10, ge=1, le=1000, strict=True)

    @field_validator("query")
    @classmethod
    def nonblank_query(cls, value):
        if not value.strip():
            raise ValueError("query cannot be blank")
        return value.strip()


@router.post("/search/vector")
def search_vector(request: VectorSearchRequest):
    try:
        results = vector_search(request.query, request.top_k)
    except VectorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"query": request.query, "requested_k": request.top_k,
            "returned_count": len(results), "score_type": "cosine",
            "model": MODEL_ID, "results": results,
            "warnings": ["纯语义检索，不执行预算、否定属性等硬过滤；相似度不代表满足全部约束。"]}
