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
from agent.image_flow import FlowStore, initialize, public_state, select_target, compare_intent
from backend.auth import current_user, COOKIE
from agent.accounts import token_hash

def flow_identity(request):
    return current_user(request)['id'], token_hash(request.cookies.get(COOKIE, ''))

router = APIRouter(tags=['图片商品识别'])
_vision_lock = Lock()

class ImageMatchRequest(ConfirmedProduct):
    analysis_id: str | None = Field(default=None, max_length=64)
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
        'properties': {'file': {'type': 'string', 'format': 'binary'},
                       'text': {'type': 'string', 'maxLength': 1500}}}}}}})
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
        async with request.form(max_files=1, max_fields=1, max_part_size=MAX_BYTES) as form:
            items = list(form.multi_items())
            if len(items) not in (1,2) or len({k for k,v in items}) != len(items) or set(form) - {'file','text'} or not isinstance(form.get('file'), UploadFile):
                raise HTTPException(422, '请通过file字段上传单张图片。')
            text = form.get('text','')
            if not isinstance(text,str) or len(text)>1500: raise HTTPException(422,'需求文字最多1500字。')
            raw = await form['file'].read(MAX_BYTES + 1)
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
            owner,browser = flow_identity(request)
            store = FlowStore(); pending = store.begin(owner,browser)
            safety = require_input(text, stage='input') if text.strip() else None
            if safety and safety.decision != 'allow': raise HTTPException(403,message(safety))
            result = recognize(raw)
            safety = require_input(json.dumps(result, ensure_ascii=False), stage='evidence')
            if safety.decision != 'allow':
                raise HTTPException(403, message(safety))
            state = initialize(result,text)
            state.update(analysis_id=pending['analysis_id'], revision=pending['revision'])
            return public_state(store.save(owner,browser,state))
    try:
        return await run_in_threadpool(execute)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except (LLMUnavailable, ConfigError):
        raise HTTPException(503, '视觉API未配置或配置无效，请检查VISION配置及密钥。不会自动切换模型。') from None
    except LLMResponseError as exc:
        raise HTTPException(502, str(exc)) from None

@router.post('/agent/image/match')
def image_match(request: ImageMatchRequest, http: Request):
    state = FlowStore().gate(*flow_identity(http),request.analysis_id)
    if state:
        if state['mode'] == 'text': raise HTTPException(409,'文字需求仅用于候选检索，不能证明图片同款。')
        request = ImageMatchRequest(**{k:v for k,v in state['confirmed'].items() if k in {'brand','model','barcode','specs'}}, question=request.question)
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
    analysis_id: str | None = Field(default=None, max_length=64)
    product_id: str = Field(pattern=r'^REAL_[A-Za-z0-9_-]{1,70}$')
    question: str = Field(default='商品的型号、规格和资料来源是什么？', min_length=1,max_length=1000)

@router.post('/agent/image/candidates')
def image_candidates(request: CandidateRequest, http: Request):
    store=FlowStore(); identity=flow_identity(http)
    state=store.gate(*identity,request.analysis_id)
    if state: request=CandidateRequest(**state['confirmed'])
    try:
        result=search_candidates(request)
        if state:
            state['candidate_ids']=[c['product']['product_id'] for c in result.get('candidates',[])]
            store.save(*identity,state)
        return result
    except (VectorUnavailable,RerankerUnavailable,ValueError,OSError,sqlite3.Error,KeyError) as exc:
        raise HTTPException(503,'真实资料检索不可用，请检查目录和索引。'+str(exc)) from None

@router.post('/agent/image/select')
def image_select(request: ImageSelectionRequest, http: Request):
    state=FlowStore().gate(*flow_identity(http),request.analysis_id)
    if state and request.product_id not in state['candidate_ids']: raise HTTPException(409,'请先检索并选择当前分析返回的商品。')
    try:
        product=next((p for p in load_real_products() if p['product_id']==request.product_id),None)
    except (ValueError,OSError):
        raise HTTPException(503,'真实目录不可用。') from None
    if product is None:raise HTTPException(404,'真实商品ID不存在。')
    knowledge=REGISTRY.invoke('search_product_knowledge',{'product_id':request.product_id,
        'question':request.question,'candidate_k':20,'top_k':4,'rerank':True})
    return dict(status='user_selected',message='用户选定商品；尚未验证图片与此商品为同款。',
        product=public_product(product),knowledge=knowledge.model_dump())

from typing import Literal

class ResolveRequest(StrictModel):
    analysis_id: str = Field(min_length=1,max_length=64)
    action: Literal['select_target','use_image','use_text','confirm','invalidate']
    target_id: str = Field(default='',max_length=30)
    correction: CandidateRequest | None = None

@router.post('/agent/image/resolve')
def image_resolve(request: ResolveRequest, http: Request):
    try:
        return resolve_image_state(request,http)
    except (LLMUnavailable,ConfigError):
        raise HTTPException(503,'图文判断服务暂不可用，请重试。') from None
    except LLMResponseError as exc:
        raise HTTPException(502,str(exc)) from None

def resolve_image_state(request: ResolveRequest, http: Request):
    with _vision_lock:
        store=FlowStore(); identity=flow_identity(http)
        state=store.read(*identity,request.analysis_id)
        action=request.action
        if action == 'invalidate':
            state.update(next_action='invalid',candidate_ids=[],confirmed=None,message='图片或需求已更改，请重新识别。')
        elif state['next_action'] in {'retake','invalid','analyzing'}:
            raise HTTPException(409,'请重新上传清晰图片，或退出当前图片流程。')
        elif action == 'select_target':
            if state['next_action'] not in {'select_target','confirm'}: raise HTTPException(409,'请先处理图文冲突。')
            select_target(state,request.target_id)
            if state.get('user_text'):
                target=next(t for t in state['targets'] if t['target_id']==request.target_id)
                intent=compare_intent(state['user_text'],[target]); state['intent']=intent
                if intent['relation'] != 'consistent' or intent['needs_clarification']:
                    state.update(next_action='resolve_conflict',message=intent['reason'])
        elif action == 'use_image':
            if state['next_action'] != 'resolve_conflict': raise HTTPException(409,'当前没有待处理的图文冲突。')
            state.update(mode='image',user_text='',intent=dict(relation='consistent',requirements={},excluded_materials=[]))
            if len(state['targets'])==1: select_target(state,state['targets'][0]['target_id'])
            else: state.update(next_action='select_target',message='请从图片中选择一个商品目标。')
        elif action == 'use_text':
            if state['next_action'] != 'resolve_conflict' or not state.get('user_text'): raise HTTPException(409,'当前没有可确认的文字需求。')
            if state['intent']['needs_clarification']: raise HTTPException(409,'当前目录无法验证部分要求，请修改需求后重新识别。')
            intent=state['intent']; requirements=intent['requirements']
            state.update(mode='text',selected_target='',next_action='confirm',message='将按文字需求检索真实商品；请确认。',
                extraction=dict(status='describable',visible_text='',appearance_description=intent['description'],
                    suggested_category=intent['category'],specs={k:dict(value=v,evidence='用户文字需求') for k,v in requirements['specs'].items()},
                    **{k:dict(value=requirements[k],evidence='用户文字需求') if requirements[k] else None for k in ['brand','model','barcode']}))
        elif action == 'confirm':
            if state['next_action'] not in {'confirm','ready'}: raise HTTPException(409,'请先选择目标并处理图文冲突。')
            if request.correction is None: raise HTTPException(422,'请提交已核对的商品信息。')
            info=request.correction.model_dump(exclude={'analysis_id'})
            intent=state.get('intent',{})
            if state['mode']=='text':
                info.update(intent['requirements'],description=intent['description'],category=intent['category'])
            else:
                requirements=intent.get('requirements',{})
                # Explicit text constraints survive field confirmation, never silently disappear.
                for key in ['brand','model','barcode']:
                    if requirements.get(key): info[key]=requirements[key]
                info['specs'].update(requirements.get('specs',{}))
                from agent.image_categories import category
                if category(intent.get('category','')): info['category']=category(intent['category'])
            info.update(image_status='manual',excluded_materials=intent.get('excluded_materials',[]))
            state.update(confirmed=CandidateRequest(**info).model_dump(exclude={'analysis_id'}),next_action='ready',candidate_ids=[],message='信息已确认，可以检索真实商品。')
        return public_state(store.save(*identity,state))

class ExitRequest(StrictModel):
    action: Literal['exit_to_manual']

@router.post('/agent/image/exit')
def image_exit(request: ExitRequest, http: Request):
    with _vision_lock: FlowStore().exit(*flow_identity(http))
    return dict(status='manual',message='已退出图片流程，可开始独立手动查询。')
