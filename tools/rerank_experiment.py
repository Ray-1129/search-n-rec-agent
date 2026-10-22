"""Cache-free, paired reranker experiments against a published dataset."""
import argparse
from collections import Counter
import importlib.metadata
import json
import os
import platform
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np
from evaluation import search_dataset as ds
from evaluation.search_evaluation import metrics
from ranking import reranker as rr
from retrieval.performance import trace_request


def input_hash(products):
    return ds.digest(ds.encoded([(p['product_id'], rr.document(p), p['score']) for p in products]))


def statistics(rows):
    times = [r['trace']['total_ms'] for r in rows]
    judged = [r for r in rows if r['metrics'] is not None]
    return dict(n=len(rows), mean_ms=mean(times), p50_ms=float(np.percentile(times,50)),
                p95_ms=float(np.percentile(times,95)), min_ms=min(times), max_ms=max(times),
                judged_n=len(judged), metrics={k:mean(r['metrics'][k] for r in judged)
                    for k in ('recall_at_10','mrr_at_10','ndcg_at_10')} if judged else {},
                max_rss_bytes=max(r['rss_bytes'] for r in rows),
                equal_top10=sum(r.get('same_top10',False) for r in rows))


def selections(queries, scope):
    if scope == 'all': return queries
    if scope == 'two': return [q for q in queries if q['query_id'] in ('SQ001','SQ013')]
    counts = Counter()
    selected = []
    for q in queries:
        if counts[q['primary_type']] < 2:
            selected.append(q)
            counts[q['primary_type']] += 1
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, default=ds.DEFAULT_BASE)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--backend', choices=['torch','onnx_fp32','onnx_int8'], default='torch')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--batch', type=int, default=4)
    parser.add_argument('--buckets', action='store_true')
    parser.add_argument('--onnx-dir',type=Path)
    parser.add_argument('--affinity',help='Explicit comma-separated logical CPUs; experiment process only')
    parser.add_argument('--high-qos',action='store_true',help='Windows only: disable execution-speed throttling for this process')
    parser.add_argument('--no-spinning',action='store_true',help='Disable idle ORT worker spinning')
    parser.add_argument('--scope', choices=['all','calibration','two'], default='all')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--fixed-candidates', action='store_true', help='Screening only: exclude retrieval time')
    args = parser.parse_args()
    args.dataset=args.dataset.resolve()
    args.output=args.output.resolve()
    if args.output==args.dataset or args.dataset in args.output.parents:
        parser.error('Output must be outside frozen dataset')
    if args.repeats < 1 or not 1 <= args.threads <= 64 or not 1 <= args.batch <= 64:
        parser.error('Invalid repeats/threads/batch')
    if args.fixed_candidates and not args.reference:
        parser.error('Fixed candidates require a reference run')
    ds.validate(args.dataset, require_release=True)
    manifest, products, queries = ds.load(args.dataset)
    all_ids = {p['product_id'] for p in products}
    queries = selections(queries,args.scope)
    grades = {q['query_id']: {} for q in queries}
    for r in ds.read_rows(args.dataset / 'qrels.jsonl'):
        if r['query_id'] in grades: grades[r['query_id']][r['product_id']] = r['grade']
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ.update(SEARCH_CACHE_ENABLED='false',RERANK_CACHE_ENABLED='false',
                      RERANK_BACKEND=args.backend,RERANK_THREADS=str(args.threads),
                      RERANK_ONNX_SPINNING=str(not args.no_spinning).lower(),
                      RERANK_BATCH_SIZE=str(args.batch),RERANK_LENGTH_BUCKETS=str(args.buckets).lower())
    if args.onnx_dir:os.environ['RERANK_ONNX_DIR']=str(args.onnx_dir.resolve())
    import torch
    import psutil
    process = psutil.Process()
    qos=None
    if args.high_qos:
        from tools.windows_process_qos import power_state
        qos=power_state(high_qos=True)
    if args.affinity:
        affinity=[int(value) for value in args.affinity.split(',')]
        if not affinity or not set(affinity)<=set(process.cpu_affinity()):
            raise ValueError('Requested affinity must be within available CPUs')
        process.cpu_affinity(affinity)
    # Retrieval uses Torch even when reranking uses ORT: keep its arithmetic
    # configuration identical to the reference, independently of ORT threads.
    torch.set_num_threads(args.threads if args.backend=='torch' else 4)
    rr.get_reranker.cache_clear()
    source_hashes = {}
    for folder in ('ranking','retrieval'):
        for p in sorted(Path(folder).glob('*.py')):
            target = args.output / 'source_snapshot' / p
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(p.read_bytes())
            source_hashes[str(p)] = ds.digest(p.read_bytes())
    source_hashes[str(Path(__file__).relative_to(Path.cwd()))] = ds.digest(Path(__file__).read_bytes())
    for name in ('windows_process_qos','inspect_cpu_sets','prepare_reranker_onnx',
                 'optimize_reranker_onnx','run_rerank_optimization'):
        path=Path('tools')/(name+'.py')
        source_hashes[str(path)]=ds.digest(path.read_bytes())
        snapshot=args.output/'source_snapshot'/path
        snapshot.parent.mkdir(parents=True,exist_ok=True)
        snapshot.write_bytes(path.read_bytes())
    reference, reference_candidates = {}, {}
    if args.reference:
        original = ds.read_json(args.reference / 'run.json')
        if original['release_sha256'] != ds.digest((args.dataset/'release.json').read_bytes()):
            raise ValueError('Reference dataset release differs')
        reference = {r['query_id']:r for r in ds.read_rows(args.reference/'records.jsonl')}
        reference_candidates = {r['query_id']:r for r in ds.read_rows(args.reference/'candidates.jsonl')}
    run = dict(status='running',started_at=ds.now(), backend=args.backend,threads=args.threads,
               batch=args.batch,buckets=args.buckets,repeats=args.repeats,scope=args.scope,
               caches_enabled=False,measurement='rerank_only' if args.fixed_candidates else 'hybrid_top50_plus_rerank_top10',
               query_ids=[q['query_id'] for q in queries], reference=str(args.reference) if args.reference else None,
               release_sha256=ds.digest((args.dataset/'release.json').read_bytes()), code_sha256=source_hashes,
               models=manifest['models'], config=manifest['config'], cpu_affinity=process.cpu_affinity(),
               hardware=platform.processor(),platform=platform.platform(),
               torch_interop_threads=torch.get_num_interop_threads(),
               retrieval_torch_threads=torch.get_num_threads(),
               process_qos=qos,
               onnx_spinning=not args.no_spinning if args.backend!='torch' else None,
               ort_interop_threads=1 if args.backend!='torch' else None,
               packages={n:importlib.metadata.version(n) for n in ('torch','transformers','onnxruntime','numpy','psutil')})
    from ranking.onnx_backend import ARTIFACT_DIR, file_hash
    run['source_weights_sha256']=file_hash(rr.MODEL_DIR/'model.safetensors')
    run['runtime_identity']=rr.cache_version([])
    if args.backend!='torch':
        artifact_manifest=(ARTIFACT_DIR/(args.backend+'.json')).read_bytes()
        (args.output/'backend_artifact.json').write_bytes(artifact_manifest)
        run['backend_manifest_sha256']=ds.digest(artifact_manifest)
    ds.write_json(args.output/'run.json',run)
    records, pending = [], []
    try:
        start = perf_counter()
        hybrid = None
        if not args.fixed_candidates:
            from retrieval.keyword_search import KeywordSearch
            from retrieval.vector_search import VectorSearch
            from retrieval.hybrid_search import HybridSearch
            hybrid = HybridSearch(KeywordSearch(products), VectorSearch(products))
        actual = rr.get_reranker()
        class Observer:
            last = None
            def score(self,query,products):
                self.last = actual.score(query,products)
                return self.last
        observer = Observer()
        run['cold_load_ms'] = (perf_counter()-start)*1000
        # Identical warmup count; excluded from all reported samples.
        q = queries[0]
        warm = reference_candidates[q['query_id']]['products'] if args.fixed_candidates else hybrid.search(q['query'],50)
        run['warmup_candidates']=2
        rr.rerank_products(q['query'],warm[:2],2,observer)
        with (args.output/'records.jsonl').open('w',encoding='utf-8') as stream, \
             (args.output/'candidates.jsonl').open('w',encoding='utf-8') as pool_stream:
            for repeat in range(args.repeats):
                for q in queries:
                    qid = q['query_id']
                    with trace_request('cache_free_hybrid_rerank',emit=False) as trace:
                        candidates = (reference_candidates[qid]['products'] if args.fixed_candidates
                                      else hybrid.search(q['query'],50))
                        results = rr.rerank_products(q['query'],candidates,10,observer)
                    checksum = input_hash(candidates)
                    if qid in reference_candidates and checksum != reference_candidates[qid]['input_sha256']:
                        ds.write_json(args.output/'input_mismatch.json',dict(query_id=qid,
                            expected=reference_candidates[qid],actual=dict(input_sha256=checksum,products=candidates)))
                        raise ValueError('Candidate/text/order/recall-score mismatch: '+qid)
                    ids = [p['product_id'] for p in results]
                    if any(pid not in all_ids for pid in ids): raise ValueError('Unknown result ID')
                    missing = [pid for pid in ids if pid not in grades[qid]]
                    pending.extend(dict(query_id=qid,product_id=pid) for pid in missing)
                    row = dict(query_id=qid,query=q['query'],primary_type=q['primary_type'],category=q['category'],
                               repeat=repeat, trace=trace, rss_bytes=process.memory_info().rss,
                               input_sha256=checksum, results=[dict(product_id=p['product_id'],score=p['score'],
                               grade=grades[qid].get(p['product_id'])) for p in results],
                               scores50=observer.last, metrics=None if missing else metrics(ids,grades[qid]),
                               unjudged=missing, same_top10=(ids==[p['product_id'] for p in reference[qid]['results']]) if qid in reference else True)
                    if qid in reference:
                        row['logit_max_abs_delta']=max(abs(a-b) for a,b in zip(observer.last,reference[qid]['scores50']))
                    records.append(row)
                    stream.write(json.dumps(row,ensure_ascii=False)+'\n'); stream.flush()
                    if repeat == 0:
                        pool_stream.write(json.dumps(dict(query_id=qid,input_sha256=checksum,products=candidates),ensure_ascii=False)+'\n')
                        pool_stream.flush()
                    print(f'{args.backend} t{args.threads} b{args.batch} {qid} round{repeat+1}/{args.repeats}: {trace["total_ms"]:.1f}ms same={row["same_top10"]} unjudged={len(missing)}',flush=True)
                    if (args.fixed_candidates and args.scope=='two' and qid in reference and
                            trace['total_ms'] > 2*reference[qid]['trace']['total_ms']):
                        ds.write_json(args.output/'summary.json',statistics(records))
                        run.update(status='screened_out',reason='first_probe_more_than_twice_reference',records=len(records))
                        print('SCREENED_OUT: first probe is over twice the baseline; not a formal result',flush=True)
                        return
        summary = statistics(records)
        summary['per_round'] = [statistics([r for r in records if r['repeat']==i]) for i in range(args.repeats)]
        summary['groups'] = {dimension:{value:statistics([r for r in records if r[dimension]==value])
                             for value in sorted({r[dimension] for r in records})} for dimension in ('primary_type','category')}
        if reference:
            paired = []
            for row in records:
                old = reference[row['query_id']]
                paired.append(dict(query_id=row['query_id'],repeat=row['repeat'],
                    before=old['metrics'],after=row['metrics'], same_top10=row['same_top10']))
            ds.write_json(args.output/'paired_quality.json',paired)
        if pending: ds.write_json(args.output/'unjudged_results.json',pending)
        ds.write_json(args.output/'summary.json',summary)
        ds.validate(args.dataset,require_release=True)
        run.update(status='completed',records=len(records),unjudged_results=len(pending))
    except BaseException as exc:
        run.update(status='failed',error_type=type(exc).__name__,error=str(exc),records=len(records))
        raise
    finally:
        run['finished_at']=ds.now()
        run['max_rss_bytes']=getattr(process.memory_info(),'peak_wset',process.memory_info().rss)
        ds.write_json(args.output/'run.json',run)


if __name__ == '__main__':
    main()
