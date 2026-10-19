"""Product RAG offline retrieval checks; --live tests configured LLM."""
import argparse,json
from pathlib import Path
from rag.service import ProductQuestion,answer_product_question
from retrieval.llm import LLMRecall,LLMUnavailable,LLMResponseError

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',help='Use configured API; incurs usage.')
    parser.add_argument('--output',type=Path,default=Path('data/search/product_rag_acceptance.json'))
    args=parser.parse_args()
    report={'live_requested':args.live,'llm_verified':False,'cases':[]}
    try:
        if args.live:LLMRecall().check_configuration()
        mode='llm' if args.live else 'extractive'
        for pid,q,field in [('SIM0017601','材质是什么','attributes.material'),('SIM0017601','有没有涂层','attributes.coating'),('SIM0004001','容量多少毫升','attributes.capacity_ml')]:
            r=answer_product_question(ProductQuestion(product_id=pid,question=q,mode=mode))
            assert any(s['field']==field for s in r['sources'])
            assert r['status']==('answered' if args.live else 'evidence_only')
            report['cases'].append(r)
        r=answer_product_question(ProductQuestion(product_id='SIM0017601',question='这个不锈钢锅能用电磁炉吗',mode=mode))
        if args.live:assert r['status']=='insufficient_evidence','Must not infer induction compatibility'
        report['cases'].append(r)
        report.update(status='passed',llm_verified=args.live)
    except (LLMUnavailable,LLMResponseError,AssertionError,OSError) as exc:
        report.update(status='failed',error_type=type(exc).__name__)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'},ensure_ascii=False))
    if report['status']!='passed':raise SystemExit(1)
if __name__=='__main__':main()
