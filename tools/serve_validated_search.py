"""Explicitly launch the search service with a completed, quality-approved experiment config."""
import argparse
import hashlib
import json
import os
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validation-root',type=Path,required=True)
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args()
    root=args.validation_root.resolve()
    outcome=json.loads((root/'outcome.json').read_text(encoding='utf-8'))
    validated=json.loads((root/'validated_runtime.json').read_text(encoding='utf-8'))
    if outcome.get('status')!='completed' or not outcome.get('accepted'):
        raise ValueError('Completed performance and quality approval required')
    config=validated['config']
    if config!=outcome['chosen']:raise ValueError('Validated config differs from accepted outcome')
    from evaluation import search_dataset as ds
    ds.validate(ds.DEFAULT_BASE,require_release=True)
    if ds.digest((ds.DEFAULT_BASE/'release.json').read_bytes())!=validated['source_release_sha256']:
        raise ValueError('Frozen dataset release differs')
    entry=next(e for e in outcome['schedule'] if e['kind']=='optimized')
    run=json.loads((Path(entry['directory'])/'run.json').read_text(encoding='utf-8'))
    for name,expected in run['code_sha256'].items():
        path=Path(name)
        if path.parts[0] in ('ranking','retrieval') and hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            snapshot=Path(entry['directory'])/'source_snapshot'/path
            # Git checks out .py as LF; preserve raw evidence, tolerate only CRLF/LF conversion.
            if (not snapshot.is_file() or hashlib.sha256(snapshot.read_bytes()).hexdigest()!=expected or
                    path.read_bytes().replace(b'\r\n',b'\n')!=snapshot.read_bytes().replace(b'\r\n',b'\n')):
                raise ValueError('Search/ranking source changed since acceptance: '+name)
    os.environ.update(OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',TOKENIZERS_PARALLELISM='false',
        RERANK_BACKEND=config['backend'],RERANK_THREADS=str(config['threads']),
        RERANK_ONNX_SPINNING=str(config.get('spinning',True)).lower(),
        RERANK_BATCH_SIZE=str(config['batch']),RERANK_LENGTH_BUCKETS=str(config['buckets']).lower())
    if config.get('onnx_dir'):os.environ['RERANK_ONNX_DIR']=str(Path(config['onnx_dir']).resolve())
    import psutil
    if config.get('affinity'):
        cpus=[int(v) for v in config['affinity'].split(',')]
        if not set(cpus)<=set(psutil.Process().cpu_affinity()):raise ValueError('CPU affinity unavailable on this host')
        psutil.Process().cpu_affinity(cpus)
    qos=None
    if config.get('high_qos'):
        from tools.windows_process_qos import power_state
        qos=power_state(high_qos=True)
    import torch
    torch.set_num_threads(4 if config['backend']!='torch' else config['threads'])
    from ranking.onnx_backend import file_hash
    from ranking.reranker import MODEL_DIR
    if file_hash(MODEL_DIR/'model.safetensors')!=run['source_weights_sha256']:
        raise ValueError('Source model changed since acceptance')
    if config['backend']!='torch':
        from ranking.onnx_backend import validate_artifact
        validate_artifact(config['backend'])
    print(json.dumps(dict(status='validated',config=config,cpu_affinity=psutil.Process().cpu_affinity(),qos=qos),ensure_ascii=False),flush=True)
    if args.check_only:return
    import uvicorn
    uvicorn.run('main:app',host=args.host,port=args.port,log_level='info')


if __name__=='__main__':main()
