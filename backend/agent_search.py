"""Local user-facing agent API backed by the validated Task 3 executor."""
from threading import Lock
from typing import Literal
from fastapi import APIRouter
from pydantic import field_validator
from agent.pipeline import PipelineInput
from agent.planned_pipeline import run_planned_pipeline

router = APIRouter(tags=['Agent 用户端'])
_execution_lock = Lock()

class AgentSearchRequest(PipelineInput):
    mode: Literal['rules','llm'] = 'llm'
    @field_validator('query','user_id')
    @classmethod
    def nonblank(cls,value):
        if value is not None and not value.strip():
            raise ValueError('请输入有效文本')
        return value.strip() if value is not None else None

@router.post('/agent/search')
def agent_search(request: AgentSearchRequest):
    # Local CPU models are shared; serialize execution to bound memory/CPU load.
    with _execution_lock:
        state = run_planned_pipeline(request.query,request.user_id,request.mode,request.top_k,
                                     planner_mode=request.mode)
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
