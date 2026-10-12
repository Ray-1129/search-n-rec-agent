"""Image recognition and confirmed exact matching; independent of text sessions."""
import sqlite3
from threading import Lock
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import Field
from starlette.datastructures import UploadFile
from agent.image_recognition import recognize, MAX_BYTES, vision_client
from agent.image_catalog import ConfirmedProduct, match_product, load_real_products
from retrieval.config import ConfigError
from retrieval.llm import LLMUnavailable, LLMResponseError
from tools.agent_tools import REGISTRY

router = APIRouter(tags=['图片商品识别'])
_vision_lock = Lock()

class ImageMatchRequest(ConfirmedProduct):
    question: str = Field(default='这个商品的型号、规格和资料是什么？', min_length=1, max_length=1000)

@router.get('/agent/image.js', include_in_schema=False)
def image_script():
    return FileResponse(Path(__file__).parent/'static/image.js', media_type='text/javascript')

@router.get('/agent/image/status')
def image_status():
    try:
        client = vision_client()
        client.check_configuration()
        configured = bool(client.api_key)
        count = len(load_real_products())
        return dict(configured=configured, model_id=client.model, real_products=count,
                    message='配置状态不代表已通过真实API验收。')
    except (ConfigError, LLMUnavailable, ValueError, OSError):
        raise HTTPException(503, '视觉配置或真实商品目录无效，请检查本地配置。') from None

@router.post('/agent/image/recognize', openapi_extra={'requestBody': {'required': True, 'content': {
    'multipart/form-data': {'schema': {'type': 'object', 'required': ['file'],
        'properties': {'file': {'type': 'string', 'format': 'binary'}}}}}}})
async def image_recognize(request: Request):
    # Bound the entire multipart body BEFORE parsing, including chunked requests.
    content_length = request.headers.get('content-length')
    if content_length and (not content_length.isdigit() or int(content_length) > MAX_BYTES + 65536):
        raise HTTPException(413, '上传请求过大，请选择不超过5MB的图片。')
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES + 65536:
            raise HTTPException(413, '上传请求过大，请选择不超过5MB的图片。')
        chunks.append(chunk)
    request._body = b''.join(chunks)
    try:
        async with request.form(max_files=1, max_fields=0, max_part_size=MAX_BYTES) as form:
            items = list(form.multi_items())
            if len(items) != 1 or items[0][0] != 'file' or not isinstance(items[0][1], UploadFile):
                raise HTTPException(422, '请通过file字段上传单张图片。')
            raw = await items[0][1].read(MAX_BYTES + 1)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, '图片上传格式无效。') from None
    # Blocking cloud I/O in worker threads, not the ASGI event loop.
    from starlette.concurrency import run_in_threadpool
    def execute():
        with _vision_lock:
            import json
            from agent.access import require_input
            from agent.safety import message
            result = recognize(raw)
            safety = require_input(json.dumps(result['extraction'], ensure_ascii=False), stage='evidence')
            if safety.decision != 'allow':
                raise HTTPException(403, message(safety))
            return result
    try:
        return await run_in_threadpool(execute)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except (LLMUnavailable, ConfigError):
        raise HTTPException(503, '视觉API未配置或配置无效，请检查VISION配置及密钥。不会自动切换模型。') from None
    except LLMResponseError as exc:
        raise HTTPException(502, str(exc)) from None

@router.post('/agent/image/match')
def image_match(request: ImageMatchRequest):
    try:
        result = match_product(request)
    except (ValueError, OSError):
        raise HTTPException(503, '真实商品目录无法读取或校验失败。') from None
    if result['status'] == 'exact':
        knowledge = REGISTRY.invoke('search_product_knowledge',
            {'product_id': result['product']['product_id'], 'question': request.question.strip() or '商品规格',
             'candidate_k':20, 'top_k':4, 'rerank':True})
        result['knowledge'] = knowledge.model_dump()
        if knowledge.status == 'failed':
            result['message'] += ' 商品身份已匹配，但知识索引未就绪或检索失败；请查看错误并准备真实商品索引。'
    return result

from agent.image_retrieval import CandidateRequest, search_candidates
from agent.image_recognition import StrictModel
from agent.image_catalog import public_product
from retrieval.vector_search import VectorUnavailable
from ranking.reranker import RerankerUnavailable

class ImageSelectionRequest(StrictModel):
    product_id: str = Field(pattern=r'^REAL_[A-Za-z0-9_-]{1,70}$')
    question: str = Field(default='商品的型号、规格和资料来源是什么？', min_length=1,max_length=1000)

@router.post('/agent/image/candidates')
def image_candidates(request: CandidateRequest):
    try:
        return search_candidates(request)
    except (VectorUnavailable,RerankerUnavailable,ValueError,OSError,sqlite3.Error,KeyError) as exc:
        raise HTTPException(503,'真实资料检索不可用，请检查目录和索引。'+str(exc)) from None

@router.post('/agent/image/select')
def image_select(request: ImageSelectionRequest):
    try:
        product=next((p for p in load_real_products() if p['product_id']==request.product_id),None)
    except (ValueError,OSError):
        raise HTTPException(503,'真实目录不可用。') from None
    if product is None:raise HTTPException(404,'真实商品ID不存在。')
    knowledge=REGISTRY.invoke('search_product_knowledge',{'product_id':request.product_id,
        'question':request.question,'candidate_k':20,'top_k':4,'rerank':True})
    return dict(status='user_selected',message='用户选定商品；尚未验证图片与此商品为同款。',
        product=public_product(product),knowledge=knowledge.model_dump())
