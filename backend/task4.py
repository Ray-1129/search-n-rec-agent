"""Task 4 adapters: shared Agent execution, durable dialogue, public catalog."""
import re
import sqlite3
from copy import deepcopy
from threading import Lock
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Path
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agent.accounts import get_store
from agent.access import project, require_input
from agent.chat_store import ChatStore
from agent.conversation import Conversation, merge_reply
from agent.query_understanding import understand_query
from backend import agent_search as search_service
from backend.auth import current_user
from backend.query_enhancement import invoke
from backend.safety import blocked_response, output_check
from backend.schemas import AgentResponse, ERROR_RESPONSES
from rag.service import ProductQuestion, answer_product_question, answer_from_sources
from ranking.reranker import RerankerUnavailable

router = APIRouter(tags=['Task 4 Backend'], responses=ERROR_RESPONSES)
# Bounded lock allocation. SQLite persists state; one process is the supported runtime.
_chat_locks = [Lock() for _ in range(64)]


class RecommendRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    query: str = Field(min_length=1, max_length=2000, examples=['预算200元以内的不锈钢奶锅'])
    top_k: int = Field(default=10, ge=1, le=50)
    mode: Literal['rules', 'llm'] = 'llm'
    llm_model: Literal['default', 'qwen_plus'] = 'default'
    planner_mode: Literal['rules', 'llm'] | None = None
    request_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')
    conversation_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')
    session_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')

    @field_validator('query')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('请输入有效文本')
        return value.strip()


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    message: str = Field(min_length=1, max_length=2000, examples=['预算改成200元'])
    chat_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')
    product_id: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_-]{1,80}$')
    mode: Literal['rules', 'llm'] | None = None
    llm_model: Literal['default', 'qwen_plus'] | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)

    @field_validator('message')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('请输入有效文本')
        return value.strip()


class ChatResponse(AgentResponse):
    chat_id: str
    turn: int
    action: Literal['search', 'product_qa', 'clarify', 'respond']
    task_id: str | None = None
    product_id: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)


class ProductResponse(BaseModel):
    product_id: str
    title: str | None = None
    category: str | None = None
    brand: str | None = None
    price: float | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    synthetic: bool
    source_url: str | None = None
    source_name: str | None = None


@router.post('/agent/recommend', response_model=AgentResponse,
             summary='根据明确需求及当前用户偏好推荐商品')
def recommend(body: RecommendRequest, http: Request):
    result = search_service.execute_search(search_service.AgentSearchRequest(**body.model_dump()), http)
    # Existing preference_reasons and grounded answer explain actual ranking matches.
    return result


def public_detail(product_id):
    if product_id.startswith('REAL_'):
        from agent.image_catalog import load_real_products
        product = next((p for p in load_real_products() if p['product_id'] == product_id), None)
        synthetic = False
    else:
        from tools.agent_tools import catalog
        product = catalog().get(product_id)
        synthetic = True
    if product is None:
        raise HTTPException(404, '商品不存在。')
    value = {key: product.get(key) for key in ('product_id', 'title', 'category', 'brand', 'price', 'source_url', 'source_name')}
    value.update(attributes=product.get('attributes') or product.get('specs') or {}, synthetic=synthetic)
    return project(value)


@router.get('/product/{product_id}', response_model=ProductResponse, summary='读取商品公开详情')
def product_detail(http: Request, product_id: str = Path(pattern=r'^[A-Za-z0-9_-]{1,80}$')):
    current_user(http)
    try:
        return invoke(public_detail, product_id)
    except ValueError:
        raise HTTPException(503, '商品目录格式无效。') from None


def product_answer(product_id, message, config):
    try:
        public_detail(product_id)  # Resolve unknown IDs before model/index initialization.
    except ValueError:
        raise HTTPException(503, '商品目录格式无效。') from None
    client = None
    if config['mode'] == 'llm':
        client = search_service.model_client(config['llm_model'])
        search_service.require_model(config['llm_model'], client)
    question = ProductQuestion(product_id=product_id, question=message,
                               mode='llm' if client else 'extractive')
    if product_id.startswith('REAL_'):
        from tools.agent_tools import REGISTRY
        result = REGISTRY.invoke('search_product_knowledge', {'product_id': product_id, 'question': message})
        if result.status != 'success':
            if result.error.code == 'access_denied':
                raise HTTPException(403, '商品资料未通过安全检查。')
            raise HTTPException(503, '商品知识库暂不可用。')
        return answer_from_sources(question, result.data['sources'], client, synthetic=False)
    return answer_product_question(question, client)


def resolve_product(message, state):
    ids = re.findall(r'(?<![A-Za-z0-9_])(?:REAL_[A-Za-z0-9_-]+|SIM\d+|P\d+)(?![A-Za-z0-9_])', message)
    if ids:
        return ids[0] if len(set(ids)) == 1 else None
    ordinal = re.search(r'第([一二三四五六七八九十]|\d+)(?:个|款|件)', message)
    if ordinal:
        n = int(ordinal[1]) if ordinal[1].isdigit() else '一二三四五六七八九十'.index(ordinal[1]) + 1
        return state['results'][n-1]['product_id'] if 0 < n <= len(state['results']) else None
    if state.get('selected_product'):
        return state['selected_product']
    return state['results'][0]['product_id'] if len(state['results']) == 1 else None


def effective_query(state, message):
    old = state['query']
    if not old:
        return message
    previous, current = understand_query(old), understand_query(message)
    if current.categories and set(current.categories) != set(previous.categories):
        return message  # New category starts fresh; old size/material must not leak.
    session = Conversation(old, state['config']['mode'], state['user_id'], state['config']['top_k'])
    session.reason = state['reason']
    # The existing rules parser only extracts constraints once a category exists.
    # Supply that category for short follow-ups before using its replacement rules.
    message = re.sub(r'(预算|价格|价位)(?:改成|改为|改到|换成)', r'\1', message)
    if not current.categories and previous.categories:
        message = ' '.join(previous.categories) + ' ' + message
    if re.search(r'预算|价格|价位', message):
        session.reason = 'budget'
    try:
        return merge_reply(session, message)
    except ValueError:
        raise HTTPException(422, '累计需求过长，请开始新对话。') from None


@router.post('/agent/chat', response_model=ChatResponse, summary='持续购物对话与有证据的商品问答')
def chat(body: ChatRequest, http: Request):
    try:
        return execute_chat(body, http)
    except (sqlite3.DatabaseError, RerankerUnavailable):
        raise HTTPException(503, '对话存储或商品知识库暂不可用。') from None


def execute_chat(body: ChatRequest, http: Request):
    user_id = current_user(http)['id']
    store = ChatStore(get_store())
    state = store.get(body.chat_id, user_id) if body.chat_id else None
    config = state['config'] if state else dict(mode='llm', llm_model='default', top_k=10)
    for key in ('mode', 'llm_model', 'top_k'):
        value = getattr(body, key)
        if value is not None:
            if state and value != config[key]:
                raise HTTPException(409, '请在同一对话中保持模式、模型和Top K不变。')
            config[key] = value
    if state is None:
        state = store.create(user_id, config)
    lock = _chat_locks[int(state['chat_id'], 16) % len(_chat_locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, '对话正在处理，请稍后重试。')
    try:
        state = store.get(state['chat_id'], user_id)
        candidate = deepcopy(state)
        # Bounded relevant history; full transcript remains durable.
        safety = require_input(body.message, state['messages'][-6:])
        action, selected = 'search', None
        if safety.decision == 'deny':
            result, action = blocked_response(safety), 'respond'
        elif safety.decision == 'respond':
            result = search_service.execute_search(search_service.AgentSearchRequest(query=body.message, **config), http)
            action = 'respond'
        else:
            changing = bool(re.search(r'预算|改成|换成|改为|改到|推荐|找|搜索', body.message))
            qa = bool(body.product_id or (not changing and re.search(r'第(?:[一二三四五六七八九十]|\d+)(?:个|款|件)|这款|这个|它|能否|能不能|怎么用|规格|保修|支持|兼容|是什么|多少|适合|如何|\b(?:REAL_|SIM\d|P\d)', body.message)))
            if qa:
                selected = body.product_id or resolve_product(body.message, state)
                if selected is None:
                    result = dict(status='clarify', message='请指定商品ID，或说明最近结果中的第几款商品。')
                    action = 'clarify'
                else:
                    result = invoke(product_answer, selected, body.message, config)
                    action = 'product_qa'
                    candidate['selected_product'] = selected
            else:
                if state['clarifications'] >= 5:
                    raise HTTPException(409, '已达到5轮需求澄清上限，请开始新对话。')
                query = effective_query(state, body.message)
                request = search_service.AgentSearchRequest(query=query, session_id=state['session_id'], **config)
                result = search_service.execute_search(request, http)
                if result['status'] in {'completed', 'clarify'}:
                    candidate.update(query=query, session_id=result.get('session_id'),
                                     task_id=result.get('task_id'), selected_product=None)
                    candidate['reason'] = (result.get('clarification') or {}).get('reason', '')
                    candidate['clarifications'] = state['clarifications'] + 1 if result['status'] == 'clarify' else 0
                    candidate['results'] = result.get('results', [])
        # Never return a transient clarification ID as the persistent chat identity.
        result = {k: v for k, v in result.items() if k not in {'conversation_id', 'conversation_history'}}
        result.update(chat_id=state['chat_id'], turn=state['turns'] + 1, action=action, product_id=selected)
        result = output_check(result) if result['status'] != 'blocked' else project(result)
        if result['status'] not in {'failed', 'blocked', 'running', 'interrupted'}:
            candidate['turns'] += 1
            candidate['messages'].extend([{'role': 'user', 'content': body.message},
                {'role': 'assistant', 'content': result.get('answer') or result.get('message') or ''}])
            store.save(candidate)
        else:
            result['turn'] = state['turns']
        return result
    finally:
        lock.release()
