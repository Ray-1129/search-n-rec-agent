"""Separate real Redis mixed-workload experiment; never substitutes for cache-free timing."""
import argparse
import os
from pathlib import Path
import random
from unittest.mock import patch
from uuid import uuid4

from evaluation import search_dataset as ds
from evaluation.search_evaluation import metrics
from ranking import reranker as rr
from ranking.service import compare_rerank
from retrieval.keyword_search import KeywordSearch
from retrieval.vector_search import VectorSearch
from retrieval.hybrid_search import HybridSearch
from retrieval.search_cache import SearchCache
from retrieval.performance import trace_request
from tools.rerank_experiment import input_hash, statistics


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    args=parser.parse_args()
    root=args.root
    outcome=ds.read_json(root/'outcome.json')
    config=outcome['chosen'] if outcome.get('accepted') else dict(backend='torch',threads=4,batch=4,buckets=False)
    output=root/'redis_mixed'
    output.mkdir(parents=True,exist_ok=False)
    os.environ.update(RERANK_BACKEND=config['backend'],RERANK_THREADS=str(config['threads']),
                      RERANK_ONNX_SPINNING=str(config.get('spinning',True)).lower(),
                      RERANK_BATCH_SIZE=str(config['batch']),RERANK_LENGTH_BUCKETS=str(config['buckets']).lower())
    if config.get('onnx_dir'):
        os.environ['RERANK_ONNX_DIR']=str(config['onnx_dir'])
    import torch
    import psutil
    if config.get('high_qos'):
        from tools.windows_process_qos import power_state
        power_state(high_qos=True)
    if config.get('affinity'):
        psutil.Process().cpu_affinity([int(v) for v in config['affinity'].split(',')])
    torch.set_num_threads(config['threads'] if config['backend']=='torch' else 4)
    rr.get_reranker.cache_clear()
    ds.validate(ds.DEFAULT_BASE,require_release=True)
    manifest,products,queries=ds.load(ds.DEFAULT_BASE)
    hybrid=HybridSearch(KeywordSearch(products),VectorSearch(products))
    rr.get_reranker()
    references={r['query_id']:r for r in ds.read_rows(root/'capture'/'records.jsonl')}
    expected={r['query_id']:r for r in ds.read_rows(root/'capture'/'candidates.jsonl')}
    grades={q['query_id']:{} for q in queries}
    for row in ds.read_rows(ds.DEFAULT_BASE/'qrels.jsonl'):grades[row['query_id']][row['product_id']]=row['grade']
    records=[]
    summaries=[]
    original=rr.rerank_products
    def rank(query,candidates,top_k,scorer=None):
        qid=next(q['query_id'] for q in queries if q['query']==query)
        if input_hash(candidates)!=expected[qid]['input_sha256']:raise ValueError('Candidate mismatch')
        return original(query,candidates,top_k,scorer)
    for percentage in (0,50,90,100):
        prefix='rerank-mixed:'+uuid4().hex
        recall=SearchCache(enabled=True,prefix=prefix+':recall',ttl=600)
        cache=SearchCache(enabled=True,prefix=prefix+':rank',ttl=600)
        cache.connection().ping()
        try:
            with patch('retrieval.hybrid_search.get_hybrid_engine',return_value=hybrid), \
                 patch('retrieval.search_cache.get_search_cache',return_value=recall), \
                 patch.object(rr,'get_rerank_cache',return_value=cache), \
                 patch('ranking.service.rerank_products',side_effect=rank):
                warm=compare_rerank(queries[0]['query'],10)['reranked_results']
                before=cache.snapshot()['methods']['rerank']
                hit_count=20*percentage//100
                workload=[queries[0]]*hit_count+queries[1:21-hit_count]
                random.Random(4101).shuffle(workload)
                rows=[]
                for index,q in enumerate(workload):
                    with trace_request('redis_mixed',emit=False) as trace:
                        results=compare_rerank(q['query'],10)['reranked_results']
                    ids=[p['product_id'] for p in results]
                    if q['query_id']==queries[0]['query_id'] and results!=warm:
                        raise ValueError('Cached result differs from real warmup')
                    row=dict(scenario=f'repeat_{percentage}',query_id=q['query_id'],repeat=index,
                             trace=trace,rss_bytes=psutil.Process().memory_info().rss,
                             primary_type=q['primary_type'],category=q['category'],
                             results=[dict(product_id=p['product_id'],score=p['score']) for p in results],
                             metrics=metrics(ids,grades[q['query_id']]),
                             same_top10=ids==[p['product_id'] for p in references[q['query_id']]['results']])
                    rows.append(row);records.append(row)
                    ds.write_rows(output/'records.jsonl',records)
                after=cache.snapshot()['methods']['rerank']
                hits,misses=after['hit']-before['hit'],after['miss']-before['miss']
                if hits!=hit_count or hits+misses!=20:raise ValueError('Unexpected actual cache hit rate')
                summary=dict(statistics(rows),repeat_percentage=percentage,hits=hits,misses=misses,
                             actual_hit_rate=hits/(hits+misses),cache=cache.snapshot())
                summaries.append(summary)
                ds.write_json(output/'summary.json',dict(status='completed_so_far',config=config,scenarios=summaries))
                print(f'Redis {percentage}%: mean={summary["mean_ms"]:.2f}ms P95={summary["p95_ms"]:.2f}ms hit={hits}/20',flush=True)
        finally:
            cache.close();recall.close()
    ds.write_json(output/'summary.json',dict(status='completed',config=config,scenarios=summaries,
                  release_sha256=ds.digest((ds.DEFAULT_BASE/'release.json').read_bytes()),
                  note='Constructed repeat ratios; not a production traffic hit-rate estimate'))


if __name__=='__main__':main()
