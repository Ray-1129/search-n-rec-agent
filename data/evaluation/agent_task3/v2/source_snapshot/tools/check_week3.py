"""Run a fixed tool/state pipeline; external LLM is explicitly opt-in."""
import argparse
import json
from pathlib import Path
from agent.pipeline import run_pipeline
from tools.agent_tools import REGISTRY

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--query', default='100元以内的无涂层不锈钢奶锅')
    parser.add_argument('--user-id')
    parser.add_argument('--mode', choices=['rules', 'llm'], default='rules', help='llm calls the configured provider and incurs usage.')
    parser.add_argument('--top-k', type=int, default=10, choices=range(1, 51), metavar='1..50')
    parser.add_argument('--output', type=Path, help='Save the complete request-local state as JSON.')
    parser.add_argument('--list-tools', action='store_true')
    parser.add_argument('--planned', action='store_true')
    parser.add_argument('--plan-only', action='store_true')
    parser.add_argument('--planner-mode', choices=['rules','llm'], default='rules')
    parser.add_argument('--resume', help='Resume a saved task ID.')
    parser.add_argument('--task-status', help='Read a saved task ID without executing.')
    args = parser.parse_args()
    task_id=None
    if args.task_status:
        from agent.checkpoint import TaskStore,progress
        print(json.dumps(progress(TaskStore().get(args.task_status)),ensure_ascii=False,indent=2));return
    if args.list_tools:
        print(json.dumps(REGISTRY.describe(), ensure_ascii=False, indent=2))
        return
    if args.resume:
        from agent.checkpoint import TaskStore,run_task
        from agent.model_registry import model_client,require_model
        store=TaskStore();item=store.get(args.resume);client=model_client(item['request'].get('llm_model','default')) if item['request']['mode']=='llm' or item['request'].get('planner_mode')=='llm' else None
        if client:require_model(item['request'].get('llm_model','default'),client)
        state=run_task(store,args.resume,client);task_id=args.resume;args.planned=True
    elif args.planned or args.plan_only:
        from agent.planned_pipeline import run_planned_pipeline
        def show_plan(plan):
            print(json.dumps({'phase':'plan','plan':plan.model_dump()},ensure_ascii=False,indent=2),flush=True)
        if args.plan_only:
            state=run_planned_pipeline(args.query,args.user_id,args.mode,args.top_k,args.planner_mode,plan_only=True,on_plan=show_plan)
        else:
            from agent.checkpoint import TaskStore,dependencies,run_task
            from agent.model_registry import model_client,require_model
            client=model_client() if args.mode=='llm' or args.planner_mode=='llm' else None
            if client:require_model('default',client)
            store=TaskStore();item,_=store.create(dict(query=args.query,user_id=args.user_id,mode=args.mode,top_k=args.top_k,planner_mode=args.planner_mode),dependencies(client))
            task_id=item['task_id'];print(json.dumps({'task_id':task_id},ensure_ascii=False),flush=True)
            state=run_task(store,task_id,client,on_plan=show_plan)
    else:
        state = run_pipeline(args.query, args.user_id, args.mode, args.top_k)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(state.model_dump_json(indent=2), encoding='utf-8')
    report = {'status': state.status, 'intent': state.intent.model_dump() if state.intent else None,
        'rewritten_queries': state.rewritten_queries, 'user_id': state.user_id,
        'profile_loaded': bool(state.user_profile), 'candidate_count': len(state.candidates),
        'filtered_count': len(state.filtered_candidates), 'returned_count': len(state.results),
        'retry_count': state.retry_count, 'tool_history': [h.model_dump() for h in state.tool_history],
        'warnings': state.warnings, 'error': state.error.model_dump() if state.error else None,
        'results': [p.model_dump() for p in state.results]}
    if args.planned or args.plan_only:
        report.update(user_profile=state.user_profile,ranking_history=state.ranking_history,answer=state.answer,quality_history=state.quality_history,routing_history=state.routing_history,search_rounds=state.search_rounds,plan=state.plan.model_dump() if state.plan else None,
            step_history=[r.model_dump() for r in state.step_history],
            validation_report=state.validation_report.model_dump() if state.validation_report else None)
    if task_id:report['task_id']=task_id
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if state.status == 'failed':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
