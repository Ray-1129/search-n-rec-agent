"""Real local Redis/model benchmark; no LLM calls, no shared-key deletion."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
from datetime import datetime, timezone
import importlib.metadata
from statistics import mean
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from evaluation import search_dataset as ds
from evaluation.search_evaluation import metrics
from ranking import reranker as rr
from ranking.service import compare_rerank
from retrieval.keyword_search import KeywordSearch
from retrieval.vector_search import VectorSearch
from retrieval.hybrid_search import HybridSearch
from retrieval.search_cache import SearchCache
from retrieval.performance import trace_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=2)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error('At least two repetitions required')
    args.output.mkdir(parents=True, exist_ok=False)
    started_at = datetime.now(timezone.utc).isoformat()
    source_files = [Path(__file__), Path('ranking/reranker.py'), Path('ranking/service.py'),
                    Path('retrieval/search_cache.py'), Path('retrieval/performance.py'),
                    Path('retrieval/hybrid_search.py'), Path('retrieval/keyword_search.py'), Path('retrieval/vector_search.py')]
    source_hashes = {}
    for path in source_files:
        relative = path.resolve().relative_to(Path.cwd().resolve())
        target = args.output / 'source_snapshot' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
        source_hashes[str(relative)] = ds.digest(path.read_bytes())
    ds.validate(ds.DEFAULT_BASE, require_release=True)
    manifest, products, queries = ds.load(ds.DEFAULT_BASE)
    count = Counter()
    selected = []
    for q in queries:
        if count[q['primary_type']] < 2:
            count[q['primary_type']] += 1
            selected.append(q)
    grades = {q['query_id']: {} for q in selected}
    for r in ds.read_rows(ds.DEFAULT_BASE / 'qrels.jsonl'):
        if r['query_id'] in grades:
            grades[r['query_id']][r['product_id']] = r['grade']
    import torch
    torch.set_num_threads(4)
    started = perf_counter()
    keyword, vector = KeywordSearch(products), VectorSearch(products)
    hybrid = HybridSearch(keyword, vector)
    rr.get_reranker()
    cold_ms = (perf_counter() - started) * 1000
    # Warm both computation kernels, not result caches; excluded from samples.
    rr.rerank_products(selected[0]['query'], hybrid.search(selected[0]['query'], 50), 10)
    prefix = 'hybrid-perf:' + uuid4().hex
    recall_cache = SearchCache(enabled=True, prefix=prefix + ':recall', ttl=600)
    rank_cache = SearchCache(enabled=True, prefix=prefix + ':rank', ttl=600)
    disabled = SearchCache()
    recall_cache.connection().ping()
    version = dict(catalog=keyword.catalog_sha256, vector=vector.metadata, rrf_constant=60, candidate_depth=150)
    records, baseline, checks = [], {}, []

    def execute(name, q, repeat, *, use_recall=False, use_rank=False, batch=4, buckets=False, depth=50):
        def recall(text, k):
            return (recall_cache.search('hybrid', text, k, version, lambda: hybrid.search(text, k))
                    if use_recall else hybrid.search(text, k))[:depth]
        with patch.dict(os.environ, RERANK_BATCH_SIZE=str(batch), RERANK_LENGTH_BUCKETS=str(buckets).lower()), \
             patch.object(rr, 'get_rerank_cache', return_value=rank_cache if use_rank else disabled), \
             trace_request(name, emit=False) as trace:
            result = compare_rerank(q['query'], 10, recall=recall)['reranked_results']
        ids = [p['product_id'] for p in result]
        key = q['query_id']
        if name == 'baseline':
            baseline.setdefault(key, result)
        reference = baseline[key]
        unjudged = [pid for pid in ids if pid not in grades[key]]
        score = None if unjudged else metrics(ids, grades[key])
        row = dict(scenario=name, query_id=key, primary_type=q['primary_type'], repeat=repeat,
                   result_ids=ids, scores=[p['score'] for p in result], trace=trace,
                   exact_results=result == reference, ids_equal=ids == [p['product_id'] for p in reference],
                   unjudged=unjudged, metrics=score)
        records.append(row)
        with (args.output / 'records.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(f'{name}: {key} repeat={repeat} ms={trace["total_ms"]:.1f} ids_equal={row["ids_equal"]}', flush=True)

    scenarios = [('baseline', {}), ('recall_cache_hot', dict(use_recall=True)),
                 ('rank_cache_miss', dict(use_recall=True, use_rank=True)),
                 ('rank_cache_hot', dict(use_recall=True, use_rank=True)),
                 ('batch8_buckets', dict(batch=8, buckets=True)), ('depth25', dict(depth=25))]
    for name, options in scenarios:
        if name == 'recall_cache_hot':
            for q in selected:
                recall_cache.search('hybrid', q['query'], 50, version, lambda q=q: hybrid.search(q['query'], 50))
        before_recall, before_rank = recall_cache.snapshot(), rank_cache.snapshot()
        for repeat in range(1 if name == 'rank_cache_miss' else args.repeats):
            for q in selected:
                execute(name, q, repeat, **options)
        checks.append(dict(scenario=name, recall_before=before_recall, recall_after=recall_cache.snapshot(),
                           rank_before=before_rank, rank_after=rank_cache.snapshot()))
    # Payload size comparison uses the same 50 real candidates.
    sample = hybrid.search(selected[0]['query'], 50)
    full = len(json.dumps(sample, ensure_ascii=False).encode())
    compact = len(json.dumps([dict(product_id=p['product_id'], score=p['score']) for p in sample]).encode())
    summary = []
    for check in checks:
        name = check['scenario']
        rows = [r for r in records if r['scenario'] == name]
        values = [r['trace']['total_ms'] for r in rows]
        def delta(kind, event):
            method = 'rerank' if kind == 'rank' else 'hybrid'
            return check[kind + '_after']['methods'][method][event] - check[kind + '_before']['methods'][method][event]
        hits = delta('rank', 'hit') + delta('recall', 'hit')
        misses = delta('rank', 'miss') + delta('recall', 'miss')
        judged = [r for r in rows if r['metrics'] is not None]
        stages = sorted({s for r in rows for s in r['trace'].get('stages', {})})
        summary.append(dict(scenario=name, n=len(rows), p50_ms=float(np.percentile(values, 50)),
                            p95_ms=float(np.percentile(values, 95)),
                            recall_hits=delta('recall', 'hit'), recall_misses=delta('recall', 'miss'),
                            rank_hits=delta('rank', 'hit'), rank_misses=delta('rank', 'miss'),
                            cache_hit_rate=hits / (hits + misses) if hits + misses else None,
                            exact_result_count=sum(r['exact_results'] for r in rows),
                            equal_ids_count=sum(r['ids_equal'] for r in rows), judged_n=len(judged),
                            metrics={k: mean(r['metrics'][k] for r in judged) for k in ('recall_at_10','mrr_at_10','ndcg_at_10')} if judged else {},
                            stage_mean_ms={s: mean(r['trace'].get('stages', {}).get(s, {}).get('ms', 0) for r in rows) for s in stages}))
    result = dict(status='completed', scope='warmed serial component benchmark; not HTTP or full Agent',
                  query_ids=[q['query_id'] for q in selected], query_types=dict(count), repeats=args.repeats,
                  threads=torch.get_num_threads(), interop_threads=torch.get_num_interop_threads(),
                  cpu=platform.processor(), python=platform.python_version(), platform=platform.platform(),
                  started_at=started_at, finished_at=datetime.now(timezone.utc).isoformat(),
                  code_sha256=source_hashes,
                  packages={name: importlib.metadata.version(name) for name in ('torch','transformers','numpy','redis')},
                  started_note='See per-sample ordered records; scenarios executed serially in listed order',
                  release_sha256=ds.digest((ds.DEFAULT_BASE / 'release.json').read_bytes()),
                  models=manifest['models'], cold_load_ms=cold_ms, ttl_seconds=600,
                  redis_version=recall_cache.connection().info('server')['redis_version'],
                  payload_bytes=dict(full_candidates50=full, ids_scores50=compact), summaries=summary,
                  counters=checks)
    ds.write_json(args.output / 'summary.json', result)
    recall_cache.close()
    rank_cache.close()
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
