"""Explicit live LLM acceptance or offline real-catalog multi-query smoke check."""
import argparse
import json
from pathlib import Path
from agent.query_enhancement import analyze_query, rewrite_query
from retrieval.multi_query import multi_query_search
from retrieval.llm import LLMRecall, LLMUnavailable, LLMResponseError
from retrieval.vector_search import VectorUnavailable


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', help='Call configured LLM; incurs provider usage.')
    parser.add_argument('--method', choices=['bm25', 'hybrid'], default='bm25')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = {'live_requested': args.live, 'llm_verified': False, 'cases': []}
    stage = 'configuration'
    try:
        if args.live:
            LLMRecall().check_configuration()
            examples = [('100元以内给宝宝做辅食的锅，不要涂层', 'ready'),
                        ('今天是什么日子', 'out_of_scope'),
                        ('想买点东西', 'clarify')]
            for query, status in examples:
                stage = 'query_understanding'
                report['current_query'] = query
                result = analyze_query(query)
                report['cases'].append(result.model_dump())
                assert result.intent.status == status, f'Expected status={status}, actual={result.intent.status}'
                if status == 'ready':
                    assert result.intent.category == '辅食奶锅', 'Expected category=辅食奶锅'
                    assert result.intent.price_max == 100, 'Expected price_max=100'
                    assert result.intent.coating is False, 'Expected coating=false'
                    rewritten = rewrite_query(query, analysis=result)
                    assert len(rewritten.queries) > 1
            report['llm_verified'] = True
        # This check uses real products and actual local indexes; it is not an LLM test.
        stage = 'local_recall'
        report.pop('current_query', None)
        result = multi_query_search('宝宝辅食锅', mode='rules', method=args.method, top_k=10)
        assert result['returned_count'] > 0
        assert len(result['queries']) > 1
        ids = [p['product_id'] for p in result['results']]
        assert len(ids) == len(set(ids))
        report['local_recall'] = result
        report['status'] = 'passed'
    except (LLMUnavailable, LLMResponseError, VectorUnavailable, OSError, AssertionError) as exc:
        report.update(status='failed', error_type=type(exc).__name__, failed_stage=stage)
        if isinstance(exc, AssertionError):
            report['failure_detail'] = str(exc) or 'Acceptance assertion failed; inspect saved case.'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('cases','local_recall')}, ensure_ascii=False))
    if report['status'] != 'passed':
        raise SystemExit(1)

if __name__ == '__main__':
    main()
