"""Multi-query candidate recall; hard filtering belongs to Week 2 Task 3."""
from agent.query_enhancement import rewrite_query
from retrieval.hybrid_search import hybrid_search, fuse_rankings, candidate_depth
from retrieval.keyword_search import search_by_keyword
from retrieval.vector_search import vector_search


def multi_query_search(query, top_k=10, mode='llm', method='hybrid', client=None, search_fn=None, apply_filters=False):
    if type(top_k) is not int or not 1 <= top_k <= 100:
        raise ValueError('top_k must be 1..100')
    if method not in ('hybrid', 'bm25', 'vector'):
        raise ValueError('Invalid search method')
    rewritten = rewrite_query(query, mode, client)
    output = rewritten.model_dump()
    output.update(results=[], returned_count=0, method=method, score_type='multi_query_rrf',
                  hard_filters_applied=False)
    if not rewritten.queries:
        return output
    search_fn = search_fn or {'hybrid': hybrid_search, 'bm25': search_by_keyword, 'vector': vector_search}[method]
    depth = candidate_depth(top_k)
    rankings = {f'q{i}': search_fn(q, depth) for i, q in enumerate(rewritten.queries)}
    output['query_map'] = {f'q{i}': q for i, q in enumerate(rewritten.queries)}
    # Fuse the whole retrieved union before filtering, then truncate to top_k.
    fused = fuse_rankings(rankings, sum(len(items) for items in rankings.values()))
    output['candidate_count_before_filter'] = len(fused)
    if apply_filters:
        from retrieval.attribute_filter import filter_products
        fused = filter_products(fused, rewritten.analysis.intent)
        output['hard_filters_applied'] = True
        output['candidate_count_after_filter'] = len(fused)
    output['results'] = fused[:top_k]
    for product in output['results']:
        product['matched_queries'] = [output['query_map'][source] for source in product['sources']]
    output['returned_count'] = len(output['results'])
    output['candidate_k_per_query'] = depth
    output['warnings'] = list(rewritten.analysis.warnings)
    if not apply_filters:
        output['warnings'].append('候选召回尚未执行价格、材质等硬过滤；不能视为满足全部约束的最终推荐。')
    elif len(output['results']) < top_k:
        output['warnings'].append('本次召回候选中满足条件的商品不足；未补齐或放宽条件，不代表全库不存在更多商品。')
    return output


def filtered_search(query, top_k=10, mode='llm', method='hybrid'):
    return multi_query_search(query, top_k, mode, method, apply_filters=True)
