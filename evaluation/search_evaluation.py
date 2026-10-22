"""Reproducible component benchmark against a published pooled search dataset."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import mean

from evaluation import search_dataset as ds

ROUTES = ('bm25', 'vector', 'hybrid', 'hybrid_rerank')
METRICS = ('recall_at_10', 'mrr_at_10', 'ndcg_at_10')
ROOT = Path(__file__).resolve().parents[1]


def metrics(ids, grades):
    """Strict judged Top10; grade >=2 is relevant, graded NDCG retains grade 1."""
    if len(ids) > 10 or len(set(ids)) != len(ids):
        raise ValueError('Expected at most ten unique product IDs')
    if any(type(g) is not int or g not in range(4) for g in grades.values()):
        raise ValueError('Invalid relevance grade')
    if any(pid not in grades for pid in ids):
        raise ValueError('Unjudged result')
    relevant = {pid for pid, g in grades.items() if g >= 2}
    if not relevant:
        raise ValueError('Query has no judged positive')
    dcg = sum((2 ** grades[pid] - 1) / math.log2(i + 2) for i, pid in enumerate(ids))
    ideal = sum((2 ** g - 1) / math.log2(i + 2)
                for i, g in enumerate(sorted(grades.values(), reverse=True)[:10]))
    return dict(recall_at_10=len(set(ids) & relevant) / len(relevant),
                mrr_at_10=next((1 / (i + 1) for i, pid in enumerate(ids) if pid in relevant), 0),
                ndcg_at_10=dcg / ideal)


def summarize(records):
    output = []
    for dimension in ('overall', 'primary_type', 'category'):
        groups = ['all'] if dimension == 'overall' else sorted({r[dimension] for r in records})
        for group in groups:
            for route in ROUTES:
                rows = [r for r in records if r['method'] == route and
                        (dimension == 'overall' or r[dimension] == group)]
                if rows:
                    import numpy as np
                    output.append(dict(dimension=dimension, group=group, method=route, n=len(rows),
                                       **{key: mean(r['metrics'][key] for r in rows) for key in METRICS},
                                       mean_latency_ms=mean(r['latency_ms'] for r in rows),
                                       p50_latency_ms=float(np.percentile([r['latency_ms'] for r in rows],50)),
                                       p95_latency_ms=float(np.percentile([r['latency_ms'] for r in rows],95))))
    return output


def score_records(records, queries, grades, products):
    expected = {(q['query_id'], route) for q in queries for route in ROUTES}
    keys = [(r['query_id'], r['method']) for r in records]
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError('Missing, extra or duplicate query/method records')
    pending = []
    for row in records:
        ids = [p['product_id'] for p in row['results']]
        if any(pid not in products for pid in ids):
            raise ValueError('Unknown catalog product')
        pending.extend(dict(query_id=row['query_id'], product_id=pid, method=row['method'])
                       for pid in ids if pid not in grades[row['query_id']])
    if pending:
        return pending
    for row in records:
        row['metrics'] = metrics([p['product_id'] for p in row['results']], grades[row['query_id']])
    return []


def compact(items, grades):
    return [dict(product_id=p['product_id'], rank=i + 1, score=float(p['score']),
                 grade=grades.get(p['product_id']),
                 **{key: p[key] for key in ('route_scores', 'route_ranks', 'recall_rank', 'recall_score') if key in p})
            for i, p in enumerate(items)]


def report(output, records, summaries, products, dataset=ds.DEFAULT_BASE):
    query_count = len({r['query_id'] for r in records})
    lines = ['# Task 2：Search Evaluation', '',
             f'{query_count}条查询；{len(products):,}条模拟商品；四路真实本地检索。所有指标按查询宏平均。', '',
             'Recall@10与MRR@10以grade≥2为相关；NDCG@10采用2^grade−1增益及log2(rank+1)折扣。',
             'Recall分母和NDCG理想排序来自每题全部已标注候选，不代表全库穷尽相关性。', '',
             '标签为AI建议后用户确认；抽查状态按用户指示登记，未执行独立逐项复核。',
             '数据用于开发与回归，四路方法也参与过建池；本结果不是独立泛化测试。',
             '未加入改写、过滤、画像或Agent补搜，未调参或修改生产默认值。', '',
             '耗时为单次顺序运行的组件耗时，模型冷加载另存run.json，不代表线上P95。', '']
    for dimension, title in [('overall', '总体对比'), ('primary_type', '查询类型'), ('category', '商品品类')]:
        lines += ['## ' + title, '', '|分组|方法|题数|Recall@10|MRR@10|NDCG@10|平均毫秒|',
                  '|---|---|---:|---:|---:|---:|---:|']
        for s in summaries:
            if s['dimension'] == dimension:
                lines.append(f"|{s['group']}|{s['method']}|{s['n']}|{s['recall_at_10']:.4f}|{s['mrr_at_10']:.4f}|{s['ndcg_at_10']:.4f}|{s['mean_latency_ms']:.2f}|")
        lines.append('')
    by = {(r['query_id'], r['method']): r for r in records}
    pairs = []
    for qid in sorted({r['query_id'] for r in records}):
        a, b = by[qid, 'hybrid'], by[qid, 'hybrid_rerank']
        pairs.append((b['metrics']['ndcg_at_10'] - a['metrics']['ndcg_at_10'], qid, a, b))
    wins = sum(d > 1e-12 for d, *_ in pairs)
    losses = sum(d < -1e-12 for d, *_ in pairs)
    lines += ['## 重排配对分析', '', f'NDCG@10提升{wins}题、持平{query_count-wins-losses}题、退步{losses}题。', '']
    for title, selected in [('提升案例', sorted((p for p in pairs if p[0] > 1e-12), key=lambda p: (-p[0], p[1]))[:5]),
                            ('退步案例', sorted((p for p in pairs if p[0] < -1e-12), key=lambda p: (p[0], p[1]))[:5])]:
        lines += ['### ' + title, '']
        for delta, qid, a, b in selected:
            lines += [f"- {qid}：{a['query']}；NDCG {a['metrics']['ndcg_at_10']:.4f} → {b['metrics']['ndcg_at_10']:.4f}（差值{delta:+.4f}）。",
                      '  Hybrid等级顺序：' + str([p['grade'] for p in a['results']]) +
                      '；重排等级顺序：' + str([p['grade'] for p in b['results']]) + '。']
            before, after = {p['product_id'] for p in a['results']}, {p['product_id'] for p in b['results']}
            for label, ids in [('进入Top10', after-before), ('离开Top10', before-after)]:
                lines.append('  ' + label + '：' + ('；'.join(f"{pid} {products[pid]['title']}" for pid in sorted(ids)) or '无') + '。')
        if not selected:
            lines.append('无。')
        lines.append('')
    lines += ['## 复现', '', '原始记录：records.jsonl；逐题指标：per_query.csv；汇总：summary.json / summary.csv。',
              '运行配置、数据和源码哈希：run.json；历史排序差异：pool_comparison.json。',
              f'离线复算：`python -m evaluation.search_evaluation --dataset "{Path(dataset).as_posix()}" --rescore <运行目录>`。', '']
    (output / 'report.md').write_text('\n'.join(lines), encoding='utf-8')


def csv_write(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(dataset, output, rescore=False):
    dataset, output = dataset.resolve(), output.resolve()
    if output == dataset or dataset in output.parents:
        raise ValueError('Output must be outside frozen dataset')
    if not (dataset / 'release.json').is_file():
        raise ValueError('Published release required')
    ds.validate(dataset, require_release=True)
    manifest, products_list, queries = ds.load(dataset)
    products = {p['product_id']: p for p in products_list}
    grades = {q['query_id']: {} for q in queries}
    for row in ds.read_rows(dataset / 'qrels.jsonl'):
        grades[row['query_id']][row['product_id']] = row['grade']
    if rescore:
        saved = ds.read_json(output / 'run.json')
        if saved['release_sha256'] != ds.digest((dataset / 'release.json').read_bytes()):
            raise ValueError('Rescore dataset differs from original run')
        records = ds.read_rows(output / 'records.jsonl')
        for row in records:
            row.pop('metrics', None)
        if score_records(records, queries, grades, products):
            raise ValueError('Unjudged results in saved records')
        actual = summarize(records)
        saved_summary = ds.read_json(output / 'summary.json')
        if len(actual) != len(saved_summary) or any(any(a.get(k) != v for k,v in b.items()) for a,b in zip(actual,saved_summary)):
            raise ValueError('Offline summary differs')
        print('Offline rescore matches all saved summary values.', flush=True)
        return
    output.mkdir(parents=True, exist_ok=False)
    sources = sorted(p for folder in ('evaluation', 'retrieval', 'ranking') for p in (ROOT / folder).glob('*.py'))
    metadata = dict(status='running', started_at=ds.now(), dataset=str(dataset),
                    release_sha256=ds.digest((dataset / 'release.json').read_bytes()),
                    catalog_sha256=manifest['catalog_sha256'], models=manifest['models'],
                    config=manifest['config'], python=sys.version, platform=platform.platform(),
                    rerank_backend=os.environ.get('RERANK_BACKEND','torch'),
                    result_caches_disabled=os.environ.get('RERANK_CACHE_ENABLED')=='false' and os.environ.get('SEARCH_CACHE_ENABLED')=='false',
                    code_sha256={str(p.relative_to(ROOT)): ds.digest(p.read_bytes()) for p in sources},
                    packages={name: importlib.metadata.version(name) for name in
                              ('numpy', 'torch', 'transformers', 'sentence-transformers', 'faiss-cpu')})
    ds.write_json(output / 'run.json', metadata)
    records = []
    try:
        from retrieval.keyword_search import KeywordSearch
        from retrieval.vector_search import VectorSearch, INDEX_PATH, MODEL_ID, MODEL_REVISION
        from retrieval.hybrid_search import HybridSearch, RRF_CONSTANT, candidate_depth
        from ranking.reranker import get_reranker, rerank_products, MODEL_ID as RM, REVISION
        expected = dict(embedding_model=MODEL_ID, embedding_revision=MODEL_REVISION,
                        reranker_model=RM, reranker_revision=REVISION, rrf_constant=RRF_CONSTANT,
                        hybrid10_depth_per_route=candidate_depth(10), hybrid50_depth_per_route=candidate_depth(50))
        if expected != manifest['models']:
            raise ValueError('Model configuration differs from frozen pooling configuration')
        start = time.perf_counter()
        keyword = KeywordSearch(products_list)
        vector = VectorSearch(products_list)
        hybrid = HybridSearch(keyword, vector)
        scorer = get_reranker()
        metadata['cold_load_ms'] = (time.perf_counter() - start) * 1000
        metadata['index_sha256'] = ds.digest(INDEX_PATH.read_bytes())
        ds.write_json(output / 'run.json', metadata)
        with (output / 'records.jsonl').open('w', encoding='utf-8') as stream:
            for q in queries:
                qid, text = q['query_id'], q['query']
                for route in ROUTES:
                    start = time.perf_counter()
                    candidates = None
                    if route == 'bm25':
                        results = keyword.search(text, 10)
                    elif route == 'vector':
                        results = vector.search(text, 10)
                    elif route == 'hybrid':
                        results = hybrid.search(text, 10)
                    else:
                        candidates = hybrid.search(text, 50)
                        results = rerank_products(text, candidates, 10, scorer)
                    row = dict(query_id=qid, query=text, primary_type=q['primary_type'], category=q['category'],
                               method=route, latency_ms=(time.perf_counter()-start)*1000,
                               results=compact(results, grades[qid]))
                    if candidates is not None:
                        row['rerank_input'] = compact(candidates, grades[qid])
                    records.append(row)
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                    stream.flush()
                print(f'{qid}: four routes completed ({len(records)}/400)', flush=True)
        pending = score_records(records, queries, grades, products)
        if pending:
            ds.write_json(output / 'unjudged_results.json', pending)
            raise ValueError('Unjudged results: create a new dataset version before formal scoring')
        summaries = summarize(records)
        differences = []
        for r in records:
            pool = ds.read_json(dataset / 'pools' / (r['query_id'] + '.json'))
            old = sorted((s['rank'], c['product_id']) for c in pool['candidates'] for s in c['sources'] if s['route'] == r['method'])
            actual = [p['product_id'] for p in r['results']]
            if actual != [pid for _, pid in old]:
                differences.append(dict(query_id=r['query_id'], method=r['method'], historical=[pid for _, pid in old], current=actual))
        ds.write_json(output / 'pool_comparison.json', dict(compared=len(records), different=len(differences), differences=differences))
        ds.write_rows(output / 'records.jsonl', records)
        ds.write_json(output / 'summary.json', summaries)
        csv_write(output / 'summary.csv', summaries)
        csv_write(output / 'per_query.csv', [dict(query_id=r['query_id'], method=r['method'],
                  primary_type=r['primary_type'], category=r['category'], **r['metrics'], latency_ms=r['latency_ms']) for r in records])
        report(output, records, summaries, products, dataset)
        ds.validate(dataset, require_release=True)
        metadata.update(status='completed', completed_records=len(records), historical_differences=len(differences))
    except Exception as exc:
        metadata.update(status='failed', completed_records=len(records), error_type=type(exc).__name__, error=str(exc))
        raise
    finally:
        metadata['finished_at'] = ds.now()
        ds.write_json(output / 'run.json', metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ds.DEFAULT_BASE)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--rescore', type=Path)
    parser.add_argument('--backend', choices=['torch','onnx_fp32','onnx_int8'])
    parser.add_argument('--threads', type=int)
    parser.add_argument('--disable-cache', action='store_true')
    args = parser.parse_args()
    if args.backend:
        os.environ['RERANK_BACKEND']=args.backend
        from ranking.reranker import get_reranker
        get_reranker.cache_clear()
    if args.threads:
        if not 1 <= args.threads <= 64: parser.error('threads must be 1..64')
        os.environ['RERANK_THREADS']=str(args.threads)
    if args.disable_cache:
        os.environ.update(SEARCH_CACHE_ENABLED='false',RERANK_CACHE_ENABLED='false')
    if bool(args.output) == bool(args.rescore):
        parser.error('Specify exactly one of --output or --rescore')
    run(args.dataset, args.rescore or args.output, bool(args.rescore))


if __name__ == '__main__':
    main()
