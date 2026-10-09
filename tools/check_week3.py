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
    args = parser.parse_args()
    if args.list_tools:
        print(json.dumps(REGISTRY.describe(), ensure_ascii=False, indent=2))
        return
    if args.planned or args.plan_only:
        from agent.planned_pipeline import run_planned_pipeline
        def show_plan(plan):
            print(json.dumps({'phase':'plan','plan':plan.model_dump()},ensure_ascii=False,indent=2),flush=True)
        state = run_planned_pipeline(args.query,args.user_id,args.mode,args.top_k,args.planner_mode,
            plan_only=args.plan_only,on_plan=show_plan)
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
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if state.status == 'failed':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
