"""Real local BGE/reranker smoke test; optional configured LLM acceptance."""
import argparse,json,sqlite3
from pathlib import Path
from rag.service import ProductQuestion,answer_product_question
from retrieval.llm import LLMRecall

def main():
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');p.add_argument('--output',type=Path,default=Path('data/rag/acceptance.json'));a=p.parse_args()
    report={'live_requested':a.live,'llm_verified':False,'cases':[]}
    try:
        if a.live:LLMRecall().check_configuration()
        for pid,q,expected in [('SIM0017601','请概括模拟用户评价里希望补充的信息。','answered'),('SIM0004001','没有操作说明应该怎么办？','answered'),('SIM0017601','这个锅能用电磁炉吗？','insufficient_evidence')]:
            result=answer_product_question(ProductQuestion(product_id=pid,question=q,retrieval='enhanced',mode='llm' if a.live else 'extractive'))
            assert result['sources'] and all(s['product_id']==pid and s['synthetic'] for s in result['sources'])
            assert all('rerank_score' in s for s in result['sources'])
            if a.live:assert result['status']==expected,f'Unexpected answer state for {pid}'
            report['cases'].append(result)
            print(json.dumps({'case':len(report['cases']),'status':result['status']},ensure_ascii=False),flush=True)
        report.update(status='passed',llm_verified=a.live)
    except Exception as exc:
        report.update(status='failed',error_type=type(exc).__name__)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'},ensure_ascii=False))
    if report['status']!='passed':raise SystemExit(1)
if __name__=='__main__':main()
