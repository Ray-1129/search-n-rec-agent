"""Local user-facing agent API backed by the validated Task 3 executor."""
from copy import deepcopy
from threading import Lock
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from backend.auth import current_user
from agent.accounts import get_store
from uuid import uuid4
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import Field, field_validator, PrivateAttr
from time import monotonic
from retrieval.performance import timed_lock
from agent.conversation import Conversation, ConversationStore, merge_reply, MAX_ROUNDS
from agent.clarification import clarification
from agent.model_registry import model_client,model_info,available_models,require_model
from retrieval.llm import LLMUnavailable
from agent.pipeline import PipelineInput
from agent.planned_pipeline import run_planned_pipeline
from agent.checkpoint import TaskStore, TaskConflict, dependencies, run_task, progress, digest
from agent.state import AgentState
from agent.access import ACCESS, require_input, check_evidence, project
from agent.safety import POLICY_VERSION, SafetyResult, public_result
from backend.safety import blocked_response, output_check
from backend.schemas import AgentResponse, ERROR_RESPONSES
from agent.recommendation_content import enrich_response
_tasks = TaskStore()

router = APIRouter(tags=['Agent 用户端'])
_execution_lock = Lock()
_conversations = ConversationStore()

class AgentSearchRequest(PipelineInput):
    _submission: str = PrivateAttr(default='')
    mode: Literal['rules','llm'] = 'llm'
    llm_model: Literal['default','qwen_plus'] = 'default'
    planner_mode: Literal['rules','llm'] | None = None
    request_id: str | None = Field(default=None,min_length=32,max_length=32,pattern=r'^[0-9a-f]{32}$')
    conversation_id: str | None = Field(default=None,min_length=32,max_length=32,pattern=r'^[0-9a-f]{32}$')
    session_id: str | None = Field(default=None,min_length=32,max_length=32,pattern=r'^[0-9a-f]{32}$')
    @field_validator('query','user_id')
    @classmethod
    def nonblank(cls,value):
        if value is not None and not value.strip():
            raise ValueError('请输入有效文本')
        return value.strip() if value is not None else None

@router.get('/agent/models')
def agent_models():
    try:return {'models':available_models()}
    except LLMUnavailable:raise HTTPException(503,'模型配置无法读取，请检查本地配置。') from None

@router.get('/agent/voice.js',include_in_schema=False)
def voice_script():
    return FileResponse(Path(__file__).parent/'static/voice.js',media_type='text/javascript')

@router.get('/agent/comparison_replay.js',include_in_schema=False)
def comparison_replay_script():
    return FileResponse(Path(__file__).parent/'static/comparison_replay.js',media_type='text/javascript')

@router.post('/agent/search', response_model=AgentResponse, response_model_exclude_unset=True,
             summary='搜索商品并执行需求澄清', responses=ERROR_RESPONSES)
def agent_search(request: AgentSearchRequest, http: Request):
    return execute_search(request, http)


def execute_search(request: AgentSearchRequest, http: Request):
    """Shared authenticated search service for search, recommendation and chat."""
    request = request.model_copy(update={'user_id': current_user(http)['id']})
    # Check before cached replay, planning, or memory writes.
    history = None
    if request.conversation_id:
        try:
            existing = _conversations.get(request.conversation_id)
        except KeyError:
            raise HTTPException(410, '追问会话已过期，请开始新需求。') from None
        if existing.user_id != request.user_id:
            raise HTTPException(404, '资源不存在。')
        history = existing.history
    safety = require_input(request.query, history)
    if safety.decision == 'deny':
        return save_blocked(request, safety)
    request._submission = digest(request.model_dump(exclude={'request_id'}))
    if request.request_id:
        try:
            previous=_tasks.get(request.request_id)
            require_owner(previous, request.user_id)
            if previous['request'].get('_submission') != request._submission:
                raise HTTPException(409,'同一请求标识不能用于不同需求。')
            if previous.get('response') and previous['execution_status'] not in {'running','interrupted'}:return enrich_response(previous['response'])
            return task_response(previous)
        except KeyError:pass
    # Local CPU models are shared; serialize execution to bound memory/CPU load.
    with timed_lock(_execution_lock):
        if request.request_id:
            try:
                previous=_tasks.get(request.request_id)
                require_owner(previous, request.user_id)
                if previous['request'].get('_submission')!=request._submission:raise HTTPException(409,'同一请求标识不能用于不同需求。')
                return enrich_response(previous.get('response') or task_response(previous))
            except KeyError:pass
        if safety.decision == 'respond':
            return save_support(request, safety)
        session=None
        planner_mode=request.planner_mode or request.mode
        if request.mode == 'rules' and planner_mode == 'llm':
            raise HTTPException(422,'本地规则理解不能启用智能规划。')
        try:client=model_client(request.llm_model) if request.mode=='llm' else None
        except LLMUnavailable:raise HTTPException(503,'所选模型配置无效，请检查服务器本地配置。') from None
        signature=(client.provider,client.model,client.endpoint) if client else ()
        if client and planner_mode != request.mode:
            signature += (planner_mode,)
        if request.conversation_id:
            try:session=deepcopy(_conversations.get(request.conversation_id))
            except KeyError:raise HTTPException(410,'追问会话已过期或结束，请开始新需求。') from None
            if session.user_id != request.user_id:
                raise HTTPException(404, '资源不存在。')
            if request.session_id and request.session_id != session.session_id:
                raise HTTPException(409, '追问期间请保持购物会话不变。')
            request = request.model_copy(update={'session_id':session.session_id})
            if (request.user_id,request.mode,request.top_k,request.llm_model,signature)!=(session.user_id,session.mode,session.top_k,session.llm_model,signature if session.support else session.model_signature):
                raise HTTPException(409,'追问期间请保持用户编号、模式、模型和Top K不变，或开始新需求。')
        if client:
            try:require_model(request.llm_model,client)
            except LLMUnavailable:
                message=('千问 Plus 尚未配置或配置无效，请在服务器 .env.local 补充 QWEN_LLM_API_KEY 和配置。'
                    if request.llm_model=='qwen_plus' else '默认模型未配置或配置无效，请检查本地配置。')
                raise HTTPException(503,message+' 不会自动切换模型。') from None
        kwargs={'client':client,'planner_client':client} if client else {}
        if session:
            try:effective=merge_reply(session,request.query)
            except ValueError:raise HTTPException(422,'对话过长，请开始新需求。') from None
            session.model_signature=signature
            session.support=False
            session.rounds+=1
            session.history.append({'role':'user','content':request.query})
            state,task_id=execute_persisted(request,effective,planner_mode,client,([{'role':'user','content':effective}] if session.transient_only else session.history), learn=not session.transient_only)
            session.session_id = _tasks.get(task_id)['request']['session_id']
            session.query=effective
        else:
            state,task_id=execute_persisted(request,request.query,planner_mode,client)
        followup=None
        if state.status=='clarify':
            if session is None:
                session=Conversation(request.query,request.mode,request.user_id,request.top_k,
                    llm_model=request.llm_model,model_signature=signature)
                session.session_id = _tasks.get(task_id)['request']['session_id']
                session.history.append({'role':'user','content':request.query})
                try:_conversations.add(session)
                except OverflowError:raise HTTPException(503,'当前追问会话较多，请稍后再试。') from None
            followup=clarification(state.intent)
            _conversations.add(session)
            session.reason=followup['reason']
            session.history.append({'role':'assistant','content':followup['question']})
            session.updated=monotonic()
            if session.rounds>=MAX_ROUNDS:
                followup.update(can_reply=False,question='已达到5轮澄清上限。请开始新需求，并一次写明品类及需要保留的条件。')
                session.history[-1]['content']=followup['question']
                _conversations.sessions.pop(session.conversation_id,None)
            else:followup['can_reply']=True
        elif session:
            session.history.append({'role':'assistant','content':state.answer or (state.intent.message if state.intent else '执行未完成。')})
            _conversations.sessions.pop(session.conversation_id,None)
    state.safety = public_result(safety)
    response=state_response(state, raise_on_safety_failure=True)
    response['llm']=model_info(request.llm_model,client) if client else {'id':None,'provider':None,'model_id':None,'mode':'rules','message':'商品理解使用规则；安全检查仍调用模型。'}
    if followup:response['message']=followup['question']
    response.update(conversation_id=session.conversation_id if session and followup and followup['can_reply'] else None,
        clarification=followup,conversation_history=session.history if session else [],
        clarification_count=session.rounds if session else 0)
    response.update(progress(_tasks.get(task_id)))
    item=_tasks.get(task_id)
    response['session_id'] = item['request'].get('session_id')
    response['message_id'] = item['request'].get('message_id')
    response = finalize_response(response, item)
    item['response']=response;_tasks.save(item)
    save_chat(item, response)
    return response

def state_response(state, raise_on_safety_failure=False):
    if raise_on_safety_failure and state.error and state.error.code == 'safety_unavailable':
        raise HTTPException(503, '安全检查暂不可用，请稍后重试。')
    if state.error and state.error.code == 'access_denied':
        state.status = 'blocked'
    return {'status':state.status,'query':state.query,'intent':state.intent.model_dump() if state.intent else None,
        'plan':state.plan.model_dump() if state.plan else None,
        'steps':[s.model_dump() for s in state.step_history],
        'counts':{'candidates':len(state.candidates),'filtered':len(state.filtered_candidates),'returned':len(state.results)},
        'results':[p.model_dump() for p in state.results] if state.status=='completed' else [],
        'validation':{'passed':state.validation_report.passed,'checked_count':state.validation_report.checked_count,
            'violations':state.validation_report.violations} if state.validation_report else None,
        'message':state.error.message if state.error else (state.intent.message if state.intent and state.status in {'clarify','out_of_scope'} else ''),
        'user_profile':state.user_profile,'ranking_history':state.ranking_history,
        'memory_explanation': {'snapshot_time':state.user_profile.get('memory_time'),
            'preferences':state.user_profile.get('dynamic_preferences',[]),
            'retrieved':state.user_profile.get('retrieved_memories',[])},
        'safety':state.safety,'answer':state.answer,'quality_history':state.quality_history,
        'retry_count':state.retry_count,'routing_history':state.routing_history,'search_rounds':state.search_rounds,
        'warnings':state.warnings,'error':state.error.model_dump() if state.error else None}


def execute_persisted(request, query, planner_mode, client, conversation=None, *, learn=True):
    from agent.dynamic_memory import MemoryStore, snapshot
    memories = MemoryStore(get_store())
    try:
        memories.check_session(request.user_id, request.session_id)
    except KeyError:
        raise HTTPException(404,'资源不存在。') from None
    except ValueError as exc:
        raise HTTPException(410,str(exc)) from None
    profile_snapshot = check_evidence(snapshot(get_store(),request.user_id,query))
    task_id = request.request_id or uuid4().hex
    message = memories.record_message(request.user_id,task_id,request.query,request.session_id,conversation,learn=learn)
    values=dict(safety_policy=POLICY_VERSION, query=query,user_id=request.user_id,mode=request.mode,top_k=request.top_k,
                planner_mode=planner_mode,llm_model=request.llm_model,conversation=conversation,
                session_id=message['session_id'],message_id=message['id'],
                memory_snapshot=profile_snapshot, learn=learn,
                _submission=request._submission)
    try:
        item,created=_tasks.create(values,dependencies(client),task_id)
    except TaskConflict:
        require_owner(_tasks.get(task_id), request.user_id)
        raise HTTPException(409, '同一请求标识不能用于不同需求。') from None
    if not created:
        raise HTTPException(409,'任务已存在，请查询进度或继续执行。')
    get_store().save_chat(request.user_id, item['task_id'], {
        'query': request.query, 'status': 'pending',
        'messages': list(conversation or [{'role': 'user', 'content': request.query}])})
    return run_task(_tasks,item['task_id'],client,executor=run_planned_pipeline),item['task_id']


def require_owner(item, user_id):
    if item['request'].get('user_id') != user_id:
        raise HTTPException(404, '资源不存在。')


def save_chat(item, response):
    messages = response.get('conversation_history') or item['request'].get('conversation') or [
        {'role': 'user', 'content': item['request']['query']}]
    messages = list(messages)
    if messages[-1]['role'] == 'user':
        messages.append({'role': 'assistant', 'content': response.get('answer') or response.get('message') or '执行未完成。'})
    get_store().save_chat(item['request']['user_id'], item['task_id'], {
        'query': item['request']['query'], 'status': response['status'], 'messages': messages})

def task_response(item):
    state=AgentState.model_validate(item['state']) if item.get('state') else AgentState(query=item['request']['query'],user_id=item['request'].get('user_id'))
    response=state_response(state)
    response.update(progress(item))
    response.update(session_id=item['request'].get('session_id'),message_id=item['request'].get('message_id'))
    response['results']=[] if item['execution_status'] not in {'completed'} else response['results']
    return response

@router.get('/agent/tasks/{task_id}')
def task_progress(task_id: str, http: Request):
    try:item=_tasks.get(task_id)
    except KeyError:raise HTTPException(404,'任务不存在。') from None
    require_owner(item, current_user(http)['id'])
    response=(item.get('response') if item['execution_status'] not in {'running','interrupted'} else None) or task_response(item)
    response={**response,**progress(item)}
    if response.get('conversation_id') and item['execution_status'] in {'clarify', 'responded'}:
        try:_conversations.get(response['conversation_id'])
        except KeyError:
            response['conversation_id']=None
            response['clarification']={**(response.get('clarification') or {}),'can_reply':False}
            response['message']='追问会话已失效，请开始新需求。'
    return enrich_response(response)

@router.post('/agent/tasks/{task_id}/resume')
def resume_task(task_id: str, http: Request):
    try:item=_tasks.get(task_id)
    except KeyError:raise HTTPException(404,'任务不存在。') from None
    require_owner(item, current_user(http)['id'])
    if item['request'].get('safety_policy') != POLICY_VERSION:
        raise HTTPException(409, '安全策略已更新，请开始新需求。')
    if item['execution_status'] == 'responded':
        return item['response']
    safety = require_input(item['request']['query'], item['request'].get('conversation'))
    if safety.decision != 'allow':
        response = blocked_response(safety)
        item.update(execution_status='blocked', response=response, owner=None)
        _tasks.save(item)
        return response
    if item['execution_status']=='blocked':
        return item.get('response') or task_response(item)
    if item['execution_status']=='completed':return enrich_response(item.get('response') or task_response(item))
    if not _execution_lock.acquire(blocking=False):raise HTTPException(409,'本地 Agent 正在执行任务，请稍后恢复。')
    try:
        request=item['request']
        client=model_client(request.get('llm_model','default')) if request['mode']=='llm' else None
        if client:require_model(request.get('llm_model','default'),client)
        state=run_task(_tasks,task_id,client)
        state.safety = public_result(safety)
        response=state_response(state, raise_on_safety_failure=True)
        if state.status=='clarify':
            signature=(client.provider,client.model,client.endpoint) if client else ()
            if client and request['planner_mode']!=request['mode']:signature+=(request['planner_mode'],)
            session=Conversation(state.query,request['mode'],state.user_id,request['top_k'],llm_model=request.get('llm_model','default'),model_signature=signature)
            session.session_id = request.get('session_id')
            session.transient_only = not request.get('learn', True)
            followup=clarification(state.intent);followup['can_reply']=True
            session.reason=followup['reason'];session.history=[{'role':'user','content':state.query},{'role':'assistant','content':followup['question']}]
            _conversations.add(session)
            response.update(conversation_id=session.conversation_id,clarification=followup,conversation_history=session.history,clarification_count=0,message=followup['question'])
        response['llm']=model_info(request.get('llm_model','default'),client) if client else {'mode':'rules'}
        response.update(progress(_tasks.get(task_id)))
        response.update(session_id=request.get('session_id'),message_id=request.get('message_id'))
        item=_tasks.get(task_id)
        response = finalize_response(response, item)
        item['response']=response;_tasks.save(item)
        save_chat(item, response)
        return response
    except TaskConflict as exc:raise HTTPException(409,str(exc)) from None
    except LLMUnavailable:raise HTTPException(503,'模型配置不可用，请修复后继续执行。') from None
    finally:_execution_lock.release()


def save_blocked(request, safety):
    """Persist only a terminal refusal; never enqueue business memory extraction."""
    ident = request.request_id or uuid4().hex
    response = blocked_response(safety, request.query)
    values = dict(query=request.query, user_id=request.user_id, safety_policy=POLICY_VERSION,
                  _submission=digest(request.model_dump(exclude={'request_id'})))
    try:
        item, created = _tasks.create(values, {'safety_policy': POLICY_VERSION}, ident)
    except TaskConflict:
        require_owner(_tasks.get(ident), request.user_id)
        raise HTTPException(409, '同一请求标识不能用于不同需求。') from None
    response.update(task_id=ident, saved_operations=0, retry_count=0)
    item.update(execution_status='blocked', response=response, owner=None)
    _tasks.save(item)
    return response


def finalize_response(response, item):
    """Review before storing customer-visible replies; middleware also covers old caches."""
    response = enrich_response(response)
    try:
        clean = output_check(response)
        if clean.get('status') == 'completed' and clean.get('results'):
            from backend.recommendation_export import check_document_content
            from agent.recommendation_content import document_content
            check_document_content(item, project(document_content(clean, clean.get('query') or item['request']['query'])))
        return clean
    except PermissionError:
        result = SafetyResult(intent='restricted', emotion='neutral', risk_flags=['internal_data'],
                              decision='deny', reason_code='restricted')
        clean = blocked_response(result)
        clean.update(task_id=item['task_id'], saved_operations=len(item['operations']), retry_count=0)
        clean['message'] = '回答未通过安全检查，请重新提交公开商品查询。'
        item.update(execution_status='blocked', owner=None)
        return clean


def save_support(request, safety):
    """A bounded dialogue response; no retrieval, profile read or learning job."""
    from agent.query_understanding import understand_query
    session = deepcopy(_conversations.get(request.conversation_id)) if request.conversation_id else Conversation(
        '', request.mode, request.user_id, request.top_k, llm_model=request.llm_model)
    if (session.user_id, session.mode, session.top_k, session.llm_model) != (
            request.user_id, request.mode, request.top_k, request.llm_model):
        raise HTTPException(409, '继续沟通时请保持模式和模型不变。')
    if request.session_id and request.session_id != session.session_id:
        raise HTTPException(409, '继续沟通时请保持购物会话不变。')
    prior_reason = session.reason
    parsed = understand_query(request.query)
    # Keep only recognized shopping constraints, never raw venting as a search seed.
    if parsed.categories and safety.dialogue_type != 'service_issue':
        session.query = parsed.rewritten_query or ' '.join(parsed.categories)
    if safety.dialogue_type == 'service_issue' or safety.response_topic == 'technical':
        reply = '抱歉影响了使用。可以先刷新页面再试一次；请告诉我是哪个按钮、点击后出现什么现象，以及是否有报错。请不要提供密码或验证码。'
        if prior_reason == 'technical':
            reply = '如果刷新后仍没有反应，可以尝试重新登录或更换浏览器，并保留出现问题时的页面和报错信息。这里不能直接修复浏览器或提交工单；你可以继续补充具体现象。'
        session.reason = 'technical'
    elif safety.response_topic == 'budget':
        reply = '明白，这次想找更合适的价位。你希望预算控制在多少元以内？'
        session.reason = 'budget'
    elif safety.dialogue_type == 'complaint':
        reply = '抱歉给你带来了不好的体验。请说明具体遇到的问题和期望的处理方式，我可以帮你梳理；这里还不能直接提交投诉工单。'
        session.reason = 'complaint'
    else:
        reply = '听起来这次体验让你很不满意。你可以说说遇到了什么问题，或者告诉我想找什么商品。'
        session.reason = 'emotion'
    session.support = session.transient_only = True
    session.history.extend([{'role':'user','content':request.query}, {'role':'assistant','content':reply}])
    session.history = session.history[-10:]
    session.updated = monotonic()
    ident = request.request_id or uuid4().hex
    values = dict(query=request.query, user_id=request.user_id, safety_policy=POLICY_VERSION,
                  _submission=request._submission)
    item, _ = _tasks.create(values, {'safety_policy': POLICY_VERSION}, ident)
    response = dict(status='responded', execution_status='responded', resumable=False,
        query=request.query, message=reply, answer=reply, results=[], steps=[], plan=None,
        counts=dict(candidates=0, filtered=0, returned=0), warnings=[], error=None,
        safety=public_result(safety), dialogue_type=safety.dialogue_type,
        task_id=ident, saved_operations=0, retry_count=0, session_id=session.session_id,
        conversation_id=session.conversation_id, conversation_history=session.history,
        clarification=dict(can_reply=True, question=reply, options=[]), clarification_count=session.rounds)
    item.update(execution_status='responded', owner=None)
    response = finalize_response(response, item)
    if response['status'] == 'responded':
        try: _conversations.add(session)
        except OverflowError: raise HTTPException(503, '当前会话较多，请稍后再试。') from None
    item['response'] = response
    _tasks.save(item)
    save_chat(item, response)
    return response
