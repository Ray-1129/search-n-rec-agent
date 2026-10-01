"""Same-pool Hybrid vs Hybrid+Rerank comparison."""
from time import perf_counter
from retrieval.hybrid_search import hybrid_search
from retrieval.multi_query import filtered_search
from ranking.reranker import rerank_products, MODEL_ID, REVISION

def compare_rerank(query, top_k=10, filtered=False, mode='llm', scorer=None, recall=None):
    from retrieval.keyword_search import validate_search
    validate_search(query,top_k)
    if top_k>50:
        raise ValueError('top_k must be <=50')
    start=perf_counter()
    context=None
    if recall:
        candidates=recall(query,50)
    elif filtered:
        context=filtered_search(query,50,mode,'hybrid')
        candidates=context['results']
    else:
        candidates=hybrid_search(query,50)
    recall_ms=(perf_counter()-start)*1000
    start=perf_counter()
    reranked=rerank_products(query,candidates,top_k,scorer)
    rerank_ms=(perf_counter()-start)*1000
    baseline=[dict(p,recall_rank=i+1) for i,p in enumerate(candidates[:top_k])]
    a={p['product_id'] for p in baseline}; b={p['product_id'] for p in reranked}
    return {'query':query,'candidate_count':len(candidates),'requested_candidates':50,'top_k':top_k,
            'model':MODEL_ID,'revision':REVISION,'rerank_score_type':'cross_encoder_logit',
            'hard_filters_applied':bool(context and context['hard_filters_applied']),
            'analysis':context['analysis'] if context else None,
            'hybrid_results':baseline,'reranked_results':reranked,
            'overlap_count':len(a & b),
            'latency_ms':{'recall':round(recall_ms,2),'rerank':round(rerank_ms,2),'total':round(recall_ms+rerank_ms,2)},
            'warnings':(context.get('warnings',[]) if context else ['未启用硬过滤；重排模型不能保证满足价格等硬约束。'])}
