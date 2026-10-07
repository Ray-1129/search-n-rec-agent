"""Plan-driven execution with deterministic final validation; no re-search loop."""
from time import perf_counter
from agent.pipeline import PipelineInput
from agent.state import AgentState
from agent.planner import generate_plan, StepRecord, ValidationReport
from agent.query_enhancement import analyze_query, rewrite_query
from tools.agent_tools import REGISTRY, ToolError, catalog
from retrieval.hybrid_search import fuse_rankings
from retrieval.attribute_filter import rejection_reasons
from retrieval.llm import LLMUnavailable, LLMResponseError

def validate_results(state, top_k, current_catalog=None):
    products=current_catalog if current_catalog is not None else catalog()
    violations=[]
    if len(state.results)>top_k:
        violations.append({'reason':'too_many_results'})
    seen=set()
    allowed={p.product_id for p in state.filtered_candidates}
    rerank_input={p.product_id for p in state.filtered_candidates[:50]}
    for result in state.results:
        pid=result.product_id
        reasons=[]
        if pid in seen: reasons.append('duplicate_id')
        seen.add(pid)
        if pid not in allowed: reasons.append('outside_filtered_candidates')
        if pid not in rerank_input: reasons.append('outside_rerank_input')
        current=products.get(pid)
        if current is None:
            reasons.append('unknown_product')
        else:
            reasons.extend(rejection_reasons(current,state.intent))
            # Do not expose old factual values even when both versions meet the budget.
            for field in ('title','category','brand','price','attributes'):
                if getattr(result,field)!=current.get(field):
                    reasons.append('stale_'+field)
        if reasons:
            violations.append({'product_id':pid,'reasons':reasons})
    return ValidationReport(passed=not violations,checked_count=len(state.results),violations=violations,
        rejected_results=[p.model_dump() for p in state.results] if violations else [])

def run_planned_pipeline(query,user_id=None,mode='rules',top_k=10,planner_mode='rules',
                         registry=None,client=None,planner_client=None,plan_only=False,on_plan=None,current_catalog=None):
    request=PipelineInput(query=query,user_id=user_id,mode=mode,top_k=top_k)
    state=AgentState(query=request.query,user_id=request.user_id)
    registry=registry or REGISTRY
    try:
        state.plan=generate_plan(state.query,state.user_id,planner_mode,planner_client or client)
    except (LLMUnavailable,LLMResponseError,ValueError):
        state.status='failed'
        state.error=ToolError(code='planning_failed',message='计划生成或校验失败，未执行商品搜索。')
        return state
    state.step_history=[StepRecord(action=s.action,name=s.name) for s in state.plan.steps]
    if on_plan:
        on_plan(state.plan)
    if plan_only:
        return state
    state.status='running'
    analysis=None
    for step,record in zip(state.plan.steps,state.step_history):
        if step.skip or (step.action=='rerank' and not state.filtered_candidates):
            record.status='skipped'
            record.summary={'reason':'no_user_id' if step.action=='load_profile' else 'no_qualified_candidates'}
            continue
        record.status='running'
        started=perf_counter()
        try:
            if step.action=='understand':
                analysis=analyze_query(state.query,mode=mode,client=client)
                state.intent=analysis.intent
                state.warnings.extend(analysis.warnings)
                record.summary={'intent_status':state.intent.status,'parser':analysis.parser}
                if state.intent.status!='ready':
                    state.status=state.intent.status
            elif step.action=='load_profile':
                registry.invoke('get_user_profile',{'user_id':state.user_id},state,'user_profile')
                record.summary={'profile_loaded':bool(state.user_profile)}
            elif step.action=='search':
                state.rewritten_queries=rewrite_query(state.query,analysis=analysis).queries
                rankings={}
                for i,text in enumerate(state.rewritten_queries):
                    name='vector_search' if step.method=='vector' else 'search_products'
                    args={'query':text,'top_k':150}
                    if name=='search_products': args['method']=step.method
                    result=registry.invoke(name,args,state)
                    if state.status=='failed': break
                    rankings[f'q{i}']=result.data['results']
                    state.candidates=fuse_rankings(rankings,sum(len(r) for r in rankings.values()))
                record.summary={'method':step.method,'query_count':len(state.rewritten_queries),'candidate_count':len(state.candidates)}
            elif step.action=='filter':
                registry.invoke('filter_products',{'products':[p.model_dump() for p in state.candidates],
                    'intent':state.intent.model_dump()},state,'filtered_candidates')
                record.summary={'before':len(state.candidates),'after':len(state.filtered_candidates)}
                if state.status!='failed' and not state.filtered_candidates:
                    state.warnings.append('召回候选中无合格商品，未放宽条件或自动重搜。')
            elif step.action=='rerank':
                registry.invoke('rerank_products',{'query':state.query,'products':[p.model_dump() for p in state.filtered_candidates[:50]],
                    'top_k':top_k},state,'results')
                record.summary={'input_count':min(50,len(state.filtered_candidates)),'returned_count':len(state.results)}
            elif step.action=='validate':
                state.validation_report=validate_results(state,top_k,current_catalog)
                record.summary={'passed':state.validation_report.passed,'checked_count':state.validation_report.checked_count}
                if not state.validation_report.passed:
                    state.results=[]
                    state.status='failed'
                    state.error=ToolError(code='result_validation_failed',message='最终商品校验失败，未返回未经校验的结果。')
            record.status='failed' if state.status=='failed' else 'completed'
        except (LLMUnavailable,LLMResponseError):
            record.status='failed';state.status='failed'
            state.error=ToolError(code='understanding_failed',message='意图理解调用或校验失败。')
        except Exception:
            record.status='failed';state.status='failed'
            state.error=ToolError(code='execution_failed',message='计划步骤执行失败，请检查本地资源。')
        finally:
            if step.action=='validate' and record.status=='failed':
                if state.validation_report is None:
                    state.validation_report=ValidationReport(passed=False,checked_count=len(state.results),
                        violations=[{'reason':'validation_resource_unavailable'}],
                        rejected_results=[p.model_dump() for p in state.results])
                state.results=[]
            record.latency_ms=round((perf_counter()-started)*1000,2)
        if state.status in {'failed','clarify','out_of_scope'}:
            for pending in state.step_history:
                if pending.status=='pending':
                    pending.status='skipped';pending.summary={'reason':'task_'+state.status}
            break
    else:
        state.status='completed'
        if len(state.results)<top_k:
            state.warnings.append('结果少于Top K，未补入不合格商品。')
    return state
