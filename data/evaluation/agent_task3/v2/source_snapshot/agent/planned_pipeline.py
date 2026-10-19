"""Plan-driven execution with deterministic final validation; bounded conditional retrieval."""
from time import perf_counter
from agent.pipeline import PipelineInput
from agent.state import AgentState
from agent.planner import generate_plan, StepRecord, ValidationReport, TaskPlan
from agent.query_enhancement import analyze_query, rewrite_query, ALIASES, Analysis
from tools.agent_tools import REGISTRY, ToolError, catalog
from retrieval.hybrid_search import fuse_rankings
from retrieval.attribute_filter import rejection_reasons
from retrieval.llm import LLMUnavailable, LLMResponseError
from agent.routing import decide_route, retry_tasks
from agent.quality import assess_quality, generate_answer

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

def execute_search_round(state,registry,tasks,rankings,route_ids,attempted,strategy):
    record={'round':state.retry_count,'strategy':strategy,'tasks':[], 'status':'running',
            'candidate_count':len(state.candidates),'qualified_count':None}
    state.search_rounds.append(record)
    started=perf_counter()
    for task in tasks:
        query,method,depth=task['query'],task['method'],task['depth']
        key=(query,method,depth)
        if key in attempted:continue
        attempted.add(key)
        args={'query':query,'top_k':depth}
        name='vector_search' if method=='vector' else 'search_products'
        if name=='search_products':args['method']=method
        result=registry.invoke(name,args,state)
        record['tasks'].append(dict(task,status=result.status,returned_count=result.data.get('returned_count',0)))
        if state.status=='failed':
            record['status']='failed';break
        route=(query,method)
        if route not in route_ids:route_ids[route]=f'q{len(route_ids)}'
        # A deeper retrieval replaces, rather than votes twice for, the same route.
        rankings[route_ids[route]]=result.data['results']
        state.candidates=fuse_rankings(rankings,sum(len(r) for r in rankings.values()))
        if query not in state.rewritten_queries:state.rewritten_queries.append(query)
    else:record['status']='completed'
    record['candidate_count']=len(state.candidates)
    record['latency_ms']=round((perf_counter()-started)*1000,2)
    record['query_map']={value:key[0] for key,value in route_ids.items()}
    return record

def run_planned_pipeline(query,user_id=None,mode='rules',top_k=10,planner_mode='rules',
                         registry=None,client=None,planner_client=None,plan_only=False,on_plan=None,current_catalog=None,conversation=None,checkpoint=None):
    request=PipelineInput(query=query,user_id=user_id,mode=mode,top_k=top_k)
    state=AgentState(query=request.query,user_id=request.user_id)
    registry=registry or REGISTRY
    boundary=checkpoint.boundary() if checkpoint else None
    if boundary:
        state=AgentState.model_validate(boundary['state'])
        checkpoint.cursor=boundary['cursor']
    if checkpoint:
        registry=checkpoint.registry(registry)
        checkpoint.state=state
    try:
        if not boundary:state.plan=(checkpoint.call('plan', {'query':state.query,'user_id':state.user_id,'mode':planner_mode}, lambda:generate_plan(state.query,state.user_id,planner_mode,planner_client or client), TaskPlan) if checkpoint else generate_plan(state.query,state.user_id,planner_mode,planner_client or client))
    except (LLMUnavailable,LLMResponseError,ValueError):
        state.status='failed'
        state.error=ToolError(code='planning_failed',message='计划生成或校验失败，未执行商品搜索。')
        state.answer=state.error.message
        return state
    if checkpoint:checkpoint.save(state)
    if not boundary:state.step_history=[StepRecord(action=s.action,name=s.name) for s in state.plan.steps]
    if on_plan:
        on_plan(state.plan)
    if plan_only:
        return state
    state.status='running'
    analysis=Analysis.model_validate(boundary['analysis']) if boundary and boundary['analysis'] else None
    rankings=boundary['rankings'] if boundary else {}
    route_ids={(q,m):r for q,m,r in boundary['routes']} if boundary else {}
    attempted={tuple(t) for t in boundary['attempted']} if boundary else set()
    for stage_index,(step,record) in enumerate(zip(state.plan.steps,state.step_history)):
        if boundary and stage_index<boundary['next_stage']:continue
        if step.skip or (step.action=='rerank' and not state.filtered_candidates):
            record.status='skipped'
            record.summary={'reason':'no_user_id' if step.action=='load_profile' else 'no_qualified_candidates'}
            if checkpoint:checkpoint.finish_stage(state,analysis,rankings,route_ids,attempted,stage_index+1)
            continue
        record.status='running'
        if checkpoint:checkpoint.save(state)
        started=perf_counter()
        try:
            if step.action=='understand':
                analysis=(checkpoint.call('understand',{'query':state.query,'mode':mode,'conversation':conversation},lambda:analyze_query(state.query,mode=mode,client=client,conversation=conversation),Analysis) if checkpoint else analyze_query(state.query,mode=mode,client=client,conversation=conversation))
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
                tasks=[{'query':q,'method':step.method,'depth':150} for q in state.rewritten_queries]
                execute_search_round(state,registry,tasks,rankings,route_ids,attempted,'initial')
                record.summary={'method':step.method,'query_count':len(state.rewritten_queries),'candidate_count':len(state.candidates)}
            elif step.action=='filter':
                registry.invoke('filter_products',{'products':[p.model_dump() for p in state.candidates],
                    'intent':state.intent.model_dump()},state,'filtered_candidates')
                record.summary={'before':len(state.candidates),'after':len(state.filtered_candidates)}
                if state.status!='failed':
                    state.search_rounds[-1]['qualified_count']=len(state.filtered_candidates)
                    strategy_stage=1
                    method=state.plan.steps[2].method
                    while state.status!='failed':
                        tasks=[]
                        while strategy_stage<=2 and not tasks:
                            tasks=retry_tasks(state.intent,state.query,state.rewritten_queries,method,attempted,strategy_stage)
                            strategy_stage+=1
                        action,reason=decide_route(state.intent.status,len(state.filtered_candidates),state.retry_count,bool(tasks))
                        state.routing_history.append({'round':state.retry_count,'action':action,'reason':reason,
                            'qualified_count':len(state.filtered_candidates),'threshold':5})
                        if action!='retry_search':break
                        state.retry_count+=1
                        search_record=execute_search_round(state,registry,tasks,rankings,route_ids,attempted,
                            'new_aliases' if strategy_stage==2 else 'deeper_recall')
                        state.step_history[2].latency_ms+=search_record['latency_ms']
                        if state.status=='failed':
                            state.step_history[2].status='failed'
                            state.routing_history.append({'round':state.retry_count,'action':'stop','reason':'tool_failed',
                                'qualified_count':len(state.filtered_candidates)})
                            break
                        registry.invoke('filter_products',{'products':[p.model_dump() for p in state.candidates],
                            'intent':state.intent.model_dump()},state,'filtered_candidates')
                        search_record['qualified_count']=len(state.filtered_candidates)
                        if state.status=='failed':
                            state.routing_history.append({'round':state.retry_count,'action':'stop','reason':'filter_failed',
                                'qualified_count':len(state.filtered_candidates)})
                    state.step_history[2].summary.update(candidate_count=len(state.candidates),
                        query_count=len(state.rewritten_queries),rounds=len(state.search_rounds))
                    record.summary.update(before=len(state.candidates),after=len(state.filtered_candidates),
                        rounds=len(state.search_rounds))
                    if state.status!='failed' and len(state.filtered_candidates)<5:
                        state.warnings.append('补搜结束仍不足5个合格候选；仅返回已有合格商品，未放宽条件，不证明全库无合格商品。')
            elif step.action=='rerank':
                registry.invoke('rerank_products',{'query':state.query,'products':[p.model_dump() for p in state.filtered_candidates[:50]],
                    'top_k':top_k,**({'user_profile':state.user_profile} if state.user_profile else {})},state,'results')
                state.ranking_history.append({'round':state.retry_count,'personalized':bool(state.user_profile),
                    'input_count':min(50,len(state.filtered_candidates)),'returned_count':len(state.results)})
                record.summary={'input_count':min(50,len(state.filtered_candidates)),'returned_count':len(state.results)}
            elif step.action=='validate':
                state.validation_report=validate_results(state,top_k,current_catalog)
                # Integrity failures stop immediately; quality retries only use valid products.
                if state.validation_report.passed and state.results:
                    while state.status!='failed':
                        quality=assess_quality(state.query,state.results)
                        quality['round']=state.retry_count
                        state.quality_history.append(quality)
                        if quality['passed']:break
                        method=state.plan.steps[2].method
                        terms=' '.join(quality['features'])
                        depth=150 if not any(r['strategy']=='quality_evidence' for r in state.search_rounds) else 300
                        tasks=[{'query':terms+' '+alias,'method':method,'depth':depth}
                               for alias in ALIASES[state.intent.category]
                               if (terms+' '+alias,method,depth) not in attempted][:5]
                        can_retry=state.retry_count<2 and bool(tasks)
                        state.routing_history.append({'round':state.retry_count,
                            'action':'retry_search' if can_retry else 'finish_limited',
                            'reason':'low_quality' if can_retry else 'quality_retry_exhausted',
                            'qualified_count':len(state.filtered_candidates)})
                        if not can_retry:
                            rejected={p['product_id'] for p in quality['unsupported']}
                            state.results=[p for p in state.results if p.product_id not in rejected]
                            state.warnings.append('功能词证据不足且补搜额度或策略已用完；仅返回有证据支持的商品。')
                            break
                        state.retry_count+=1
                        state.results=[]
                        search_record=execute_search_round(state,registry,tasks,rankings,route_ids,attempted,'quality_evidence')
                        if state.status=='failed':break
                        registry.invoke('filter_products',{'products':[p.model_dump() for p in state.candidates],
                            'intent':state.intent.model_dump()},state,'filtered_candidates')
                        search_record['qualified_count']=len(state.filtered_candidates)
                        if state.status=='failed':break
                        # Prefer evidenced candidates for the bounded rerank pool; no hard condition is relaxed.
                        state.filtered_candidates.sort(key=lambda p:not assess_quality(state.query,[p])['passed'])
                        evidenced=[p for p in state.filtered_candidates if assess_quality(state.query,[p])['passed']]
                        rerank_pool=(evidenced or state.filtered_candidates)[:50]
                        if rerank_pool:
                            registry.invoke('rerank_products',{'query':state.query,
                                'products':[p.model_dump() for p in rerank_pool],
                                'top_k':top_k,**({'user_profile':state.user_profile} if state.user_profile else {})},state,'results')
                        state.ranking_history.append({'round':state.retry_count,'personalized':bool(state.user_profile),
                            'input_count':len(rerank_pool),'returned_count':len(state.results)})
                        if state.status=='failed':break
                        state.validation_report=validate_results(state,top_k,current_catalog)
                        if not state.validation_report.passed:break
                    state.step_history[2].summary.update(candidate_count=len(state.candidates),rounds=len(state.search_rounds))
                    state.step_history[3].summary.update(after=len(state.filtered_candidates),rounds=len(state.search_rounds))
                    state.step_history[4].summary.update(returned_count=len(state.results))
                    if state.status!='failed' and state.validation_report.passed:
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
        except Exception as exc:
            from agent.checkpoint import TaskConflict
            if isinstance(exc,TaskConflict):raise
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
        if checkpoint:
            if record.status=='completed':checkpoint.finish_stage(state,analysis,rankings,route_ids,attempted,stage_index+1)
            checkpoint.save(state)
        if state.status in {'failed','clarify','out_of_scope'}:
            if not state.routing_history or state.routing_history[-1]['action']!='stop':
                state.routing_history.append({'round':state.retry_count,'action':'stop','reason':state.status,
                    'qualified_count':len(state.filtered_candidates)})
            for pending in state.step_history:
                if pending.status=='pending':
                    pending.status='skipped';pending.summary={'reason':'task_'+state.status}
            break
    else:
        state.status='completed'
        if len(state.results)<top_k:
            state.warnings.append('结果少于Top K，未补入不合格商品。')
        state.answer=generate_answer(state)
    if state.status=='failed':
        # Offline consumers use answer as the human-readable terminal response too.
        # Keep the structured error for diagnostics and never present partial results.
        state.results=[]
        state.answer=state.error.message if state.error else '任务执行失败，请稍后重试。'
    if checkpoint:checkpoint.save(state)
    return state
