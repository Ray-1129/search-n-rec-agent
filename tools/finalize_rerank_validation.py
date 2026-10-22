"""Verify persisted formal and cache evidence without re-running inference."""
import argparse
import math
from pathlib import Path
from evaluation import search_dataset as ds


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--regression-count',type=int,default=69)
    args=parser.parse_args()
    root=args.root
    outcome=ds.read_json(root/'outcome.json')
    if outcome['status']!='completed':raise ValueError('Formal run incomplete')
    ds.validate(ds.DEFAULT_BASE,require_release=True)
    release=ds.digest((ds.DEFAULT_BASE/'release.json').read_bytes())
    refs={r['query_id']:r for r in ds.read_rows(root/'capture'/'records.jsonl')}
    pools={r['query_id']:r for r in ds.read_rows(root/'capture'/'candidates.jsonl')}
    counts={kind:0 for kind in ('baseline','optimized')}
    max_logit_delta=0.
    checked_sources={}
    stages={kind:{} for kind in counts}
    for entry in outcome['schedule']:
        directory=Path(entry['directory'])
        run=ds.read_json(directory/'run.json')
        if run['status']!='completed' or run['release_sha256']!=release or run['caches_enabled']:
            raise ValueError('Invalid formal metadata')
        for name,expected in run['code_sha256'].items():
            if ds.digest(Path(name).read_bytes())!=expected:
                snapshot=directory/'source_snapshot'/Path(name)
                if (not snapshot.is_file() or ds.digest(snapshot.read_bytes())!=expected or
                        Path(name).read_bytes().replace(b'\r\n',b'\n')!=snapshot.read_bytes().replace(b'\r\n',b'\n')):
                    raise ValueError('Source drift: '+name)
            checked_sources[name]=expected
        rows=ds.read_rows(directory/'records.jsonl')
        if len(rows)!=100 or len({r['query_id'] for r in rows})!=100:raise ValueError('Query coverage')
        counts[entry['kind']]+=len(rows)
        for row in rows:
            if row['input_sha256']!=pools[row['query_id']]['input_sha256']:raise ValueError('Input drift')
            if row['unjudged'] or row['metrics'] is None or len(row['scores50'])!=50:
                raise ValueError('Incomplete quality data')
            if not all(math.isfinite(v) for v in row['scores50']):raise ValueError('Invalid score')
            if entry['kind']=='optimized':max_logit_delta=max(max_logit_delta,row['logit_max_abs_delta'])
            for name,value in row['trace']['stages'].items():
                stages[entry['kind']].setdefault(name,[]).append(value['ms'])
    if counts!={'baseline':300,'optimized':300}:raise ValueError('Formal coverage')
    mixed=ds.read_rows(root/'redis_mixed'/'records.jsonl')
    for row in mixed:
        if row['metrics']!=refs[row['query_id']]['metrics']:raise ValueError('Cache per-query quality changed')
    cache=ds.read_json(root/'cache_acceptance.json')
    if cache['status']!='passed' or not all(cache['checks'].values()):raise ValueError('Cache acceptance failed')
    from statistics import mean
    report=dict(status='passed',formal_counts=counts,frozen_release_sha256=release,
                source_sha256=checked_sources,max_fp32_logit_abs_delta=max_logit_delta,
                redis_paired_query_count=len(mixed),redis_all_paired_metrics_equal=True,
                stage_means_ms={kind:{name:mean(values) for name,values in group.items()} for kind,group in stages.items()},
                regression=dict(passed=args.regression_count,command='PYTHONPATH=tests python -m unittest test_onnx_reranker test_rerank_performance test_search_evaluation test_search_cache test_rerank test_search test_accounts -q',
                    note='Prior observed successful related regression run; not a claim that the entire suite was re-verified'))
    ds.write_json(root/'validation.json',report)
    print({k:v for k,v in report.items() if k not in ('source_sha256','stage_means_ms')})


if __name__=='__main__':main()
