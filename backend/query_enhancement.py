from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import Field
from agent.query_enhancement import AnalyzeRequest, Analysis, RewriteResult, analyze_query, rewrite_query
from retrieval.multi_query import multi_query_search, filtered_search
from retrieval.llm import LLMUnavailable, LLMResponseError
from retrieval.vector_search import VectorUnavailable

router = APIRouter(tags=['Week 2 需求理解与改写'])

class MultiQueryRequest(AnalyzeRequest):
    top_k: int = Field(default=10, ge=1, le=100, strict=True)
    method: Literal['hybrid', 'bm25', 'vector'] = 'hybrid'

def invoke(fn, *args):
    try:
        return fn(*args)
    except (LLMUnavailable, VectorUnavailable):
        raise HTTPException(503, '模型未就绪，请检查本地 LLM 配置或 BGE 索引。') from None
    except LLMResponseError:
        raise HTTPException(502, 'LLM 调用失败或结构化输出未通过校验。') from None
    except OSError:
        raise HTTPException(503, '本地商品或索引文件不可用。') from None

@router.post('/query/analyze', response_model=Analysis)
def analyze(request: AnalyzeRequest):
    return invoke(analyze_query, request.query, request.mode)

@router.post('/query/rewrite', response_model=RewriteResult)
def rewrite(request: AnalyzeRequest):
    return invoke(rewrite_query, request.query, request.mode)

@router.post('/search/multi')
def multi(request: MultiQueryRequest):
    return invoke(multi_query_search, request.query, request.top_k, request.mode, request.method)


@router.post('/search/filtered')
def filtered(request: MultiQueryRequest):
    return invoke(filtered_search, request.query, request.top_k, request.mode, request.method)
