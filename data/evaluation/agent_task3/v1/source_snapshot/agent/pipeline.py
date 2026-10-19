"""Fixed Week 3 Task 1-2 integration, not an autonomous agent."""
from typing import Literal
from pydantic import Field, ValidationError
from agent.query_enhancement import analyze_query, rewrite_query
from agent.state import AgentState
from tools.agent_tools import REGISTRY, ToolInput, ToolError
from retrieval.hybrid_search import fuse_rankings, candidate_depth
from retrieval.llm import LLMUnavailable, LLMResponseError

class PipelineInput(ToolInput):
    query: str = Field(min_length=1, max_length=2000)
    user_id: str | None = Field(default=None, min_length=1, max_length=64)
    mode: Literal['rules', 'llm'] = 'rules'
    top_k: int = Field(default=10, ge=1, le=50)

def run_pipeline(query, user_id=None, mode='rules', top_k=10, registry=None, client=None):
    request = PipelineInput(query=query, user_id=user_id, mode=mode, top_k=top_k)
    state = AgentState(query=request.query, user_id=request.user_id, status='running')
    registry = registry or REGISTRY
    try:
        analysis = analyze_query(state.query, mode=mode, client=client)
        state.intent = analysis.intent
        state.warnings.extend(analysis.warnings)
        if state.intent.status != 'ready':
            state.status = state.intent.status
            return state
        if state.user_id:
            registry.invoke('get_user_profile', {'user_id': state.user_id}, state, 'user_profile')
            if state.status == 'failed':
                return state
        state.rewritten_queries = rewrite_query(state.query, analysis=analysis).queries
        rankings = {}
        for i, text in enumerate(state.rewritten_queries):
            result = registry.invoke('search_products', {'query': text, 'method': 'hybrid',
                'top_k': candidate_depth(50)}, state)
            if state.status == 'failed':
                return state
            rankings[f'q{i}'] = result.data['results']
            # Preserve partial recall evidence if a later route fails.
            state.candidates = fuse_rankings(rankings, sum(len(r) for r in rankings.values()))
        products = [p.model_dump() for p in state.candidates]
        result = registry.invoke('filter_products', {'products': products,
            'intent': state.intent.model_dump()}, state, 'filtered_candidates')
        if state.status == 'failed':
            return state
        if not state.filtered_candidates:
            state.warnings.append('召回候选中没有合格商品；未放宽条件，也不证明全库没有合格商品。')
            state.status = 'completed'
            return state
        registry.invoke('rerank_products', {'query': state.query,
            'products': [p.model_dump() for p in state.filtered_candidates[:50]],
            'top_k': top_k}, state, 'results')
        if state.status != 'failed':
            if len(state.results) < top_k:
                state.warnings.append('合格候选不足 Top K，未补入不合格商品。')
            state.status = 'completed'
    except LLMUnavailable:
        state.status, state.error = 'failed', ToolError(code='llm_unavailable', message='LLM服务未就绪。')
    except LLMResponseError:
        state.status, state.error = 'failed', ToolError(code='llm_invalid_response', message='LLM调用或意图校验失败。')
    except (ValueError, ValidationError):
        state.status, state.error = 'failed', ToolError(code='invalid_data', message='流程数据校验失败。')
    except Exception:
        state.status, state.error = 'failed', ToolError(code='execution_failed', message='流程执行失败，请检查本地数据与服务。')
    return state
