"""Local user-facing agent API backed by the validated Task 3 executor."""
from threading import Lock
from typing import Literal
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import Field, field_validator
from time import monotonic
from agent.conversation import Conversation, ConversationStore, merge_reply, MAX_ROUNDS
from agent.clarification import clarification
from agent.model_registry import model_client,model_info,available_models,require_model
from retrieval.llm import LLMUnavailable
from agent.pipeline import PipelineInput
from agent.planned_pipeline import run_planned_pipeline

router = APIRouter(tags=['Agent 用户端'])
_execution_lock = Lock()
_conversations = ConversationStore()

class AgentSearchRequest(PipelineInput):
    mode: Literal['rules','llm'] = 'llm'
    llm_model: Literal['default','qwen_plus'] = 'default'
    planner_mode: Literal['rules','llm'] | None = None
    conversation_id: str | None = Field(default=None,min_length=32,max_length=32,pattern=r'^[0-9a-f]{32}$')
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

@router.post('/agent/search')
def agent_search(request: AgentSearchRequest):
    # Local CPU models are shared; serialize execution to bound memory/CPU load.
    with _execution_lock:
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
            try:session=_conversations.get(request.conversation_id)
            except KeyError:raise HTTPException(410,'追问会话已过期或结束，请开始新需求。') from None
            if (request.user_id,request.mode,request.top_k,request.llm_model,signature)!=(session.user_id,session.mode,session.top_k,session.llm_model,session.model_signature):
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
            session.rounds+=1
            session.history.append({'role':'user','content':request.query})
            state=run_planned_pipeline(effective,session.user_id,session.mode,session.top_k,
                planner_mode=planner_mode,conversation=session.history,**kwargs)
            session.query=effective
        else:
            state = run_planned_pipeline(request.query,request.user_id,request.mode,request.top_k,
                                         planner_mode=planner_mode,**kwargs)
        followup=None
        if state.status=='clarify':
            if session is None:
                session=Conversation(request.query,request.mode,request.user_id,request.top_k,
                    llm_model=request.llm_model,model_signature=signature)
                session.history.append({'role':'user','content':request.query})
                try:_conversations.add(session)
                except OverflowError:raise HTTPException(503,'当前追问会话较多，请稍后再试。') from None
            followup=clarification(state.intent)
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
    response=state_response(state)
    response['llm']=model_info(request.llm_model,client) if client else {'id':None,'provider':None,'model_id':None,'mode':'rules','message':'规则模式未调用LLM。'}
    if followup:response['message']=followup['question']
    response.update(conversation_id=session.conversation_id if session and followup and followup['can_reply'] else None,
        clarification=followup,conversation_history=session.history if session else [],
        clarification_count=session.rounds if session else 0)
    return response

def state_response(state):
    return {'status':state.status,'query':state.query,'intent':state.intent.model_dump() if state.intent else None,
        'plan':state.plan.model_dump() if state.plan else None,
        'steps':[s.model_dump() for s in state.step_history],
        'counts':{'candidates':len(state.candidates),'filtered':len(state.filtered_candidates),'returned':len(state.results)},
        'results':[p.model_dump() for p in state.results] if state.status=='completed' else [],
        'validation':{'passed':state.validation_report.passed,'checked_count':state.validation_report.checked_count,
            'violations':state.validation_report.violations} if state.validation_report else None,
        'message':state.error.message if state.error else (state.intent.message if state.intent and state.status in {'clarify','out_of_scope'} else ''),
        'user_profile':state.user_profile,'ranking_history':state.ranking_history,
        'answer':state.answer,'quality_history':state.quality_history,
        'retry_count':state.retry_count,'routing_history':state.routing_history,'search_rounds':state.search_rounds,
        'warnings':state.warnings,'error':state.error.model_dump() if state.error else None}
