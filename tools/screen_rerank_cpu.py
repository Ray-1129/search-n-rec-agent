"""Isolated-process CPU screening; never switch a live model's thread pool."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from evaluation import search_dataset as ds


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TOKENIZERS_PARALLELISM='false')
    results=[]
    for threads in (1,2,4,8):
        for batch in (1,2,4):
            for bucket in (False,True):
                output=args.output/f't{threads}_b{batch}_bucket{int(bucket)}'
                row=dict(threads=threads,batch=batch,buckets=bucket,directory=str(output))
                if not (output/'run.json').exists():
                    command=[sys.executable,'-m','tools.rerank_experiment','--reference',str(args.reference),
                             '--output',str(output),'--backend','torch','--threads',str(threads),'--batch',str(batch),
                             '--scope','two','--fixed-candidates']
                    if bucket:command.append('--buckets')
                    child=subprocess.Popen(command,env=env)
                    try:child.wait(timeout=150)
                    except subprocess.TimeoutExpired:
                        # Only the process tree just created by this Popen is eligible.
                        if os.name=='nt':subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],check=False)
                        else:child.kill()
                        row['failure']='timeout; no sample admitted'
                if (output/'run.json').exists() and ds.read_json(output/'run.json')['status']=='completed':
                    row.update(mean_ms=ds.read_json(output/'summary.json')['mean_ms'],status='completed')
                else:row.update(status='failed',mean_ms=None)
                results.append(row)
                ds.write_json(args.output/'screen.json',results)
                print('CPU_GRID '+str(row),flush=True)
    completed=[r for r in results if r['status']=='completed']
    if not completed:raise RuntimeError('No CPU configuration completed')
    ds.write_json(args.output/'shortlist.json',sorted(completed,key=lambda r:r['mean_ms'])[:2])


if __name__=='__main__': main()
