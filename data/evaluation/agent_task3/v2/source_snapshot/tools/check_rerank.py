"""Real-model same-pool comparisons, not a labeled quality benchmark."""
import json
from pathlib import Path
from ranking.service import compare_rerank

def main():
    cases=[]
    for query in ['宝宝辅食奶锅','100元左右的小奶锅','不要涂层的不锈钢锅']:
        r=compare_rerank(query)
        assert r['candidate_count']==50
        assert len(r['reranked_results'])==10
        assert len({p['product_id'] for p in r['reranked_results']})==10
        scores=[p['rerank_score'] for p in r['reranked_results']]
        assert scores==sorted(scores,reverse=True)
        cases.append(r)
        print(json.dumps({'query':query,'candidates':r['candidate_count'],'overlap':r['overlap_count'],'latency_ms':r['latency_ms']},ensure_ascii=False),flush=True)
    r=compare_rerank('100元以内的无涂层不锈钢奶锅',filtered=True,mode='rules')
    assert r['hard_filters_applied'] and r['reranked_results']
    for p in r['reranked_results']:
        assert p['price']<=100 and p['attributes']['coating'] is False and p['attributes']['material'].endswith('不锈钢')
    cases.append(r)
    target=Path('data/search/rerank_acceptance.json')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps({'status':'passed','quality_improvement_verified':False,'cases':cases},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Real model acceptance passed; results saved to '+str(target),flush=True)
if __name__=='__main__':main()
