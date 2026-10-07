import sqlite3
from ranking.reranker import RerankerUnavailable
from typing import Literal
from fastapi import APIRouter,HTTPException
from rag.service import ProductQuestion,answer_product_question
from backend.query_enhancement import invoke
router=APIRouter(tags=['Week 2 Product RAG'])
@router.post('/product/ask')
def ask(request:ProductQuestion):
    try:return invoke(answer_product_question,request)
    except RerankerUnavailable:
        raise HTTPException(503,'证据重排模型未就绪或输入过长。') from None
    except sqlite3.DatabaseError:
        raise HTTPException(503,'知识库不可用，请重新构建。') from None
    except KeyError:raise HTTPException(404,'商品不存在，请使用检索结果中的 product_id。') from None


class EnhancedProductQuestion(ProductQuestion):
    retrieval:Literal['enhanced']='enhanced'

@router.post('/rag/ask')
def enhanced_ask(request:EnhancedProductQuestion):
    from ranking.reranker import RerankerUnavailable
    try:return ask(request)
    except RerankerUnavailable:raise HTTPException(503,'证据重排模型未就绪，请运行 tools.prepare_reranker。') from None
