"""Same-pool Hybrid vs Hybrid+Rerank comparison."""
from time import perf_counter
from retrieval.performance import measured
from retrieval.hybrid_search import hybrid_search
from retrieval.multi_query import filtered_search
from ranking.reranker import rerank_products, MODEL_ID, REVISION

@measured('ranking.compare')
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
    pipeline = [{'stage':'Query','status':'completed','query':query}]
    if context:
        analysis=context.get('analysis', {})
        ready=analysis.get('intent', {}).get('status')=='ready'
        searched=bool(context.get('hard_filters_applied'))
        pipeline += [
            {'stage':'Intent','status':'completed','output':analysis},
            {'stage':'Rewrite Query','status':'completed' if ready else 'skipped','queries':context.get('queries',[])},
            {'stage':'Recall','status':'completed' if searched else 'skipped',
             'query_map':context.get('query_map',{}),
             'candidate_k_per_query':context.get('candidate_k_per_query'),
             'unique_candidate_count':context.get('candidate_count_before_filter',0)},
            {'stage':'Filter','status':'completed' if searched else 'skipped',
             'before':context.get('candidate_count_before_filter',0),
             'after':context.get('candidate_count_after_filter',0),
             'selected_for_rerank':len(candidates)}]
    else:
        pipeline += [{'stage':stage,'status':'skipped'} for stage in ['Intent','Rewrite Query']]
        pipeline += [{'stage':'Recall','status':'completed','unique_candidate_count':len(candidates)},
                     {'stage':'Filter','status':'skipped'}]
    pipeline += [{'stage':'Rerank','status':'completed' if candidates else 'skipped',
                  'input_count':len(candidates),'output_count':len(reranked),'model':MODEL_ID},
                 {'stage':'Results','status':'completed','returned_count':len(reranked)}]
    return {'pipeline':pipeline,'query':query,'candidate_count':len(candidates),'requested_candidates':50,'top_k':top_k,
            'model':MODEL_ID,'revision':REVISION,'rerank_score_type':'cross_encoder_logit',
            'hard_filters_applied':bool(context and context['hard_filters_applied']),
            'analysis':context['analysis'] if context else None,
            'hybrid_results':baseline,'reranked_results':reranked,
            'overlap_count':len(a & b),
            'latency_ms':{'recall':round(recall_ms,2),'rerank':round(rerank_ms,2),'total':round(recall_ms+rerank_ms,2)},
            'warnings':(context.get('warnings',[]) if context else ['未启用硬过滤；重排模型不能保证满足价格等硬约束。'])}
