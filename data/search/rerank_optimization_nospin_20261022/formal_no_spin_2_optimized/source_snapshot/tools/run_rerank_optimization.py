"""Sequential optimization stages; formal measurement never overlaps tests/models."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from evaluation import search_dataset as ds
from tools.rerank_experiment import statistics


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--phase',choices=['screen','screen_optimized','screen_affinity','formal'],required=True)
    parser.add_argument('--affinity',help='Logical CPU set applied equally to final baseline and candidate')
    parser.add_argument('--high-qos',action='store_true')
    parser.add_argument('--no-spinning',action='store_true')
    args=parser.parse_args()
    root=args.root
    reference=root/'capture'
    if ds.read_json(reference/'run.json')['status']!='completed':raise ValueError('Complete capture required')
    env=dict(os.environ,OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',TOKENIZERS_PARALLELISM='false')

    def execute(output,config,scope='calibration',repeats=2,fixed=True):
        if (output/'run.json').exists():
            if ds.read_json(output/'run.json')['status']=='completed':return True
            print('Preserving failed/incomplete experiment: '+str(output),flush=True)
            return False
        command=[sys.executable,'-m','tools.rerank_experiment','--output',str(output),'--reference',str(reference),
                 '--backend',config['backend'],'--threads',str(config['threads']),'--batch',str(config['batch']),
                 '--scope',scope,'--repeats',str(repeats)]
        if config.get('buckets'):command.append('--buckets')
        if config.get('onnx_dir'):command+=['--onnx-dir',config['onnx_dir']]
        if config.get('affinity'):command+=['--affinity',config['affinity']]
        if config.get('high_qos'):command.append('--high-qos')
        if config.get('spinning') is False:command.append('--no-spinning')
        if fixed:command.append('--fixed-candidates')
        print('START '+str(output),flush=True)
        return subprocess.run(command,env=env).returncode==0

    refs={r['query_id']:r for r in ds.read_rows(reference/'records.jsonl')}
    def quality(output):
        records=ds.read_rows(output/'records.jsonl')
        if any(r['metrics'] is None for r in records):return False,'unjudged_results'
        from statistics import mean
        for key in ('recall_at_10','mrr_at_10','ndcg_at_10'):
            if mean(r['metrics'][key] for r in records)+1e-12 < mean(refs[r['query_id']]['metrics'][key] for r in records):
                return False,'metric_regression:'+key
        return True,'all_three_metrics_nondecreasing'

    if args.phase=='screen':
        screen=root/'cpu_grid'
        if not (screen/'shortlist.json').exists():
            subprocess.run([sys.executable,'-m','tools.screen_rerank_cpu','--reference',str(reference),
                            '--output',str(screen)],env=env,check=True)
        shortlist=ds.read_json(screen/'shortlist.json')
        configs=[dict(backend='torch',threads=r['threads'],batch=r['batch'],buckets=r['buckets']) for r in shortlist]
        configs += [dict(backend=b,threads=4,batch=4,buckets=False) for b in ('onnx_fp32','onnx_int8')]
        decisions=[]
        for i,config in enumerate(configs):
            output=root/('screen_'+str(i)+'_'+config['backend'])
            if execute(output,config):
                passed,reason=quality(output)
                decisions.append(dict(config=config,directory=str(output),quality_pass=passed,reason=reason,
                                      summary=ds.read_json(output/'summary.json')))
            else:decisions.append(dict(config=config,directory=str(output),quality_pass=False,reason='runtime_failure'))
        ds.write_json(root/'screen_selection.json',sorted(decisions,key=lambda d:d.get('summary',{}).get('mean_ms',float('inf'))))
        return

    if args.phase=='screen_optimized':
        decisions=ds.read_json(root/'screen_selection.json')
        for backend in ('onnx_fp32','onnx_int8'):
            for threads in (4,8):
                config=dict(backend=backend,threads=threads,batch=4,buckets=False,
                            onnx_dir='models/reranker/onnx_optimized')
                output=root/f'screen_optimized_{backend}_t{threads}'
                if execute(output,config):
                    passed,reason=quality(output)
                    decisions.append(dict(config=config,directory=str(output),quality_pass=passed,reason=reason,
                                          summary=ds.read_json(output/'summary.json')))
                else:decisions.append(dict(config=config,directory=str(output),quality_pass=False,reason='runtime_failure'))
        ds.write_json(root/'screen_selection.json',sorted(decisions,key=lambda d:d.get('summary',{}).get('mean_ms',float('inf'))))
        return
    if args.phase=='screen_affinity':
        if not args.affinity:parser.error('--affinity required for affinity screening')
        config=dict(backend='onnx_fp32',threads=8,batch=4,buckets=False,
                    onnx_dir='models/reranker/onnx_optimized',affinity=args.affinity)
        if args.high_qos:config['high_qos']=True
        if args.no_spinning:config['spinning']=False
        output=root/('screen_affinity_onnx_fp32_t8'+('_high_qos' if args.high_qos else ''))
        if args.no_spinning:output=output.with_name(output.name+'_no_spin')
        if not execute(output,config,fixed=not args.no_spinning):raise RuntimeError('Affinity screening failed')
        passed,reason=quality(output)
        decisions=ds.read_json(root/'screen_selection.json')
        decisions.append(dict(config=config,directory=str(output),quality_pass=passed,reason=reason,
                              summary=ds.read_json(output/'summary.json')))
        ds.write_json(root/'screen_selection.json',sorted(decisions,key=lambda d:d.get('summary',{}).get('mean_ms',float('inf'))))
        return
    decisions=ds.read_json(root/'screen_selection.json')
    if args.affinity:
        decisions=[d for d in decisions if d['config'].get('affinity')==args.affinity]
    decisions=[d for d in decisions if d['config'].get('high_qos',False)==args.high_qos]
    decisions=[d for d in decisions if d['config'].get('spinning',True)==(not args.no_spinning)]
    preflights=[]
    chosen=None
    for i,decision in enumerate(decisions):
        if not decision['quality_pass']:continue
        prefix='preflight_no_spin_' if args.no_spinning else ('preflight_high_qos_' if args.high_qos else ('preflight_affinity_' if args.affinity else 'preflight_v2_'))
        output=root/(prefix+str(i)+'_'+decision['config']['backend'])
        if execute(output,decision['config'],scope='all',repeats=1,fixed=False):
            passed,reason=quality(output)
            preflights.append(dict(config=decision['config'],directory=str(output),quality_pass=passed,reason=reason,
                                   summary=ds.read_json(output/'summary.json')))
            if passed:
                chosen=decision['config']
                break
        else:preflights.append(dict(config=decision['config'],directory=str(output),quality_pass=False,reason='runtime_failure'))
    ds.write_json(root/'preflight_selection.json',preflights)
    baseline=dict(backend='torch',threads=4,batch=4,buckets=False)
    if args.affinity:baseline['affinity']=args.affinity
    if args.high_qos:baseline['high_qos']=True
    if args.no_spinning:baseline['spinning']=False
    if chosen is None:
        ds.write_json(root/'outcome.json',dict(status='no_qualified_candidate',preflights=preflights))
        chosen=baseline
    schedule=[]
    for round_id in range(3):
        order=['baseline','optimized'] if round_id!=1 else ['optimized','baseline']
        for kind in order:
            if chosen==baseline and kind=='optimized':continue
            config=baseline if kind=='baseline' else chosen
            tag='no_spin_' if args.no_spinning else ('high_qos_' if args.high_qos else ('affinity_' if args.affinity else ''))
            output=root/f"formal_{tag}{round_id+1}_{kind}"
            if not execute(output,config,scope='all',repeats=1,fixed=False):
                raise RuntimeError('Formal run failed: '+str(output))
            passed,reason=quality(output)
            schedule.append(dict(round=round_id+1,kind=kind,config=config,directory=str(output),quality_pass=passed,reason=reason))
            ds.write_json(root/'formal_schedule.json',schedule)
    combined={}
    for kind in ('baseline','optimized'):
        records=[r for entry in schedule if entry['kind']==kind for r in ds.read_rows(Path(entry['directory'])/'records.jsonl')]
        if records:
            combined[kind]=statistics(records)
            combined[kind]['quality_pass']=all(s['quality_pass'] for s in schedule if s['kind']==kind)
    if 'optimized' in combined:
        combined['optimized']['quality_pass'] = (combined['optimized']['quality_pass'] and
            combined['optimized']['n']==300 and combined['optimized']['judged_n']==300 and
            all(combined['optimized']['metrics'][k]+1e-12>=combined['baseline']['metrics'][k]
                for k in ('recall_at_10','mrr_at_10','ndcg_at_10')))
    accepted=('optimized' in combined and combined['optimized']['quality_pass'] and
              combined['optimized']['mean_ms'] < combined['baseline']['mean_ms'])
    result=dict(status='completed',chosen=chosen,accepted=accepted,summaries=combined,
                phase_target_met=accepted and combined['optimized']['mean_ms']<3000,
                final_target_met=accepted and combined['optimized']['mean_ms']<=2000,
                schedule=schedule,reference=str(reference))
    ds.write_json(root/'outcome.json',result)
    if accepted:
        # A validated proposal only; no running service or global default is changed.
        ds.write_json(root/'validated_runtime.json',dict(config=chosen,acceptance=str(root/'outcome.json'),
                      source_release_sha256=ds.digest((ds.DEFAULT_BASE/'release.json').read_bytes())))


if __name__=='__main__':main()
