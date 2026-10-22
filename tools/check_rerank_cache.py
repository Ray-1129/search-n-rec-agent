"""Final-code acceptance: real model/Redis expiry, exact results, safe fallback."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter, sleep
from unittest.mock import patch
from uuid import uuid4

from ranking import reranker as rr
from retrieval.hybrid_search import get_hybrid_engine
from retrieval.search_cache import SearchCache
from ranking.personalization import personalize
from retrieval.performance import trace_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime',type=Path,help='Optional validated_runtime.json from completed inference experiments')
    args = parser.parse_args()
    config=None
    if args.runtime:
        config=json.loads(args.runtime.read_text(encoding='utf-8'))['config']
        outcome=json.loads((args.runtime.parent/'outcome.json').read_text(encoding='utf-8'))
        if not outcome.get('accepted') or config!=outcome['chosen']:
            raise ValueError('A completed accepted runtime is required')
        os.environ.update(RERANK_BACKEND=config['backend'],RERANK_THREADS=str(config['threads']),
                          RERANK_ONNX_SPINNING=str(config.get('spinning',True)).lower(),
                          RERANK_BATCH_SIZE=str(config['batch']),RERANK_LENGTH_BUCKETS=str(config['buckets']).lower())
        if config.get('onnx_dir'):os.environ['RERANK_ONNX_DIR']=str(Path(config['onnx_dir']).resolve())
        if config.get('affinity'):
            import psutil
            psutil.Process().cpu_affinity([int(v) for v in config['affinity'].split(',')])
        if config.get('high_qos'):
            from tools.windows_process_qos import power_state
            power_state(high_qos=True)
    import torch
    torch.set_num_threads(4)
    query = '宝宝辅食奶锅'
    products = get_hybrid_engine().search(query, 50)
    rr.get_reranker()
    cache = SearchCache(enabled=False, ttl=1, prefix='rerank-acceptance:' + uuid4().hex)
    cache.connection().ping()
    results, timings = {}, {}
    def call(name):
        with patch.object(rr, 'get_rerank_cache', return_value=cache), trace_request(name, emit=False) as trace:
            results[name] = rr.rerank_products(query, products, 50)
        timings[name] = trace
    call('baseline')
    cache.enabled = True
    call('miss')
    call('hit')
    assert results['baseline'] == results['miss'] == results['hit']
    sleep(1.1)
    call('expired')
    assert results['expired'] == results['baseline']
    assert cache.rows['rerank']['hit'] == 1 and cache.rows['rerank']['miss'] == 2
    for material in ('玻璃', '304不锈钢'):
        profile = dict(preferred_material=[material])
        assert personalize(results['hit'], profile, 10) == personalize(results['baseline'], profile, 10)
    payload = cache.connection().get(next(cache.connection().scan_iter(match=cache.prefix + ':*')))
    assert all(set(p) == {'product_id','score'} for p in json.loads(payload))
    from redis import Redis
    from redis.retry import Retry
    from redis.backoff import NoBackoff
    unavailable = Redis.from_url('redis://127.0.0.1:0/0', socket_connect_timeout=.2,
                                 socket_timeout=.2, retry=Retry(NoBackoff(), 0))
    original = cache.client
    try:
        cache.client = unavailable
        call('unavailable')
        assert results['unavailable'] == results['baseline']
        assert cache.rows['rerank']['errors'] >= 1
    finally:
        unavailable.close()
        cache.client = original
    report = dict(status='passed', runtime_config=config, timings=timings, counters=cache.snapshot(),
                  checks=dict(exact_results=True, actual_ttl_expiry=True,
                              personalized_matches_baseline=True, compact_payload=True, unavailable_fallback=True),
                  source_sha256={str(p): __import__('hashlib').sha256(p.read_bytes()).hexdigest()
                                 for p in [Path('ranking/reranker.py'), Path('retrieval/search_cache.py'),
                                           Path('retrieval/performance.py')]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report['checks']))
    cache.close()


if __name__ == '__main__':
    main()
