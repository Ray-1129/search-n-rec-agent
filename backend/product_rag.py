from fastapi import APIRouter,HTTPException
from rag.service import ProductQuestion,answer_product_question
from backend.query_enhancement import invoke
router=APIRouter(tags=['Week 2 Product RAG'])
@router.post('/product/ask')
def ask(request:ProductQuestion):
    try:return invoke(answer_product_question,request)
    except KeyError:raise HTTPException(404,'商品不存在，请使用检索结果中的 product_id。') from None
