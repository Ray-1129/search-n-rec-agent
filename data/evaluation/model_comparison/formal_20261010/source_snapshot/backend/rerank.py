from fastapi import APIRouter, HTTPException
from pydantic import Field
from agent.query_enhancement import AnalyzeRequest
from ranking.service import compare_rerank
from ranking.reranker import RerankerUnavailable
from backend.query_enhancement import invoke
router=APIRouter(tags=['Week 2 重排对比'])
class RerankRequest(AnalyzeRequest):
    top_k:int=Field(default=10,ge=1,le=50,strict=True)
    filtered:bool=Field(default=False,strict=True)
@router.post('/search/rerank')
def rerank(request:RerankRequest):
    try:
        return invoke(compare_rerank,request.query,request.top_k,request.filtered,request.mode)
    except RerankerUnavailable:
        raise HTTPException(503,'重排模型不可用，请运行 python -m tools.prepare_reranker。') from None
