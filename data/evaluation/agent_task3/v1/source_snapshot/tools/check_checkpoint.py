"""Offline acceptance: terminate a private worker after a durable search result.

No network settings or running user server are changed. Resume happens in a new
Python process using real local embedding/reranking models.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from agent.checkpoint import TaskStore, dependencies, run_task, progress
from tools.agent_tools import REGISTRY

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'data/agent_tasks/acceptance'

def worker(phase,case):
    WORK.mkdir(parents=True,exist_ok=True)
    store=TaskStore(WORK/(case+'.sqlite3'))
    path=WORK/(case+'.json')
    if phase=='interrupt':
        query='100元以内的无涂层不锈钢奶锅' if case=='normal' else '5元以内的无涂层不锈钢奶锅'
        item,_=store.create(dict(query=query,user_id=None,mode='rules',top_k=10,planner_mode='rules'),dependencies())
        path.write_text(json.dumps({'task_id':item['task_id']}),encoding='utf-8')
        tid=item['task_id']
    else:tid=json.loads(path.read_text(encoding='utf-8'))['task_id']
    before=store.get(tid)
    successful_keys={op['key'] for op in before['operations']}
    actual=[]
    class RecordingRegistry:
        def invoke(self,name,args,state=None,target=None):
            from agent.checkpoint import digest
            key=digest([name,args,target])
            if phase=='resume' and key in successful_keys:
                raise AssertionError('Already completed call repeated')
            actual.append({'tool':name,'query':args.get('query'),'depth':args.get('top_k')})
            return REGISTRY.invoke(name,args,state,target)
    def interrupt(kind,cursor):
        if kind in {'search_products','vector_search'} and (case=='normal' or checkpoint_state_retry(store,tid)==1):
            os._exit(77) # private worker, checkpoint already transactionally committed
    state=run_task(store,tid,registry=RecordingRegistry(),after_commit=interrupt if phase=='interrupt' else None)
    report={'case':case,'task_id':tid,'interruption':'worker process exited after successful search checkpoint',
            'previous_progress':progress(before),'status':state.status,'retry_count':state.retry_count,
            'returned_count':len(state.results),'validation_passed':state.validation_report.passed if state.validation_report else None,
            'resumed_actual_calls':actual,'completed_operations_repeated':False,
            'routing_history':state.routing_history,'results':[p.model_dump() for p in state.results]}
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if state.status!='completed':raise RuntimeError('Local acceptance failed')

def checkpoint_state_retry(store,tid):
    return (store.get(tid).get('state') or {}).get('retry_count',0)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',choices=['interrupt','resume'])
    parser.add_argument('--case',choices=['normal','insufficient'],default='normal')
    args=parser.parse_args()
    if args.worker:return worker(args.worker,args.case)
    reports=[]
    env=dict(os.environ,HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    for case in ('normal','insufficient'):
        command=[sys.executable,'-m','tools.check_checkpoint','--case',case]
        interrupted=subprocess.run(command+['--worker','interrupt'],cwd=ROOT,env=env)
        if interrupted.returncode!=77:raise RuntimeError('Worker did not reach the intended checkpoint')
        subprocess.run(command+['--worker','resume'],cwd=ROOT,env=env,check=True)
        reports.append(json.loads((WORK/(case+'.json')).read_text(encoding='utf-8')))
    target=ROOT/'tmp/week3_checkpoint_acceptance.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps({'real_local_models':True,'external_llm_calls':0,'cases':reports},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'evidence':str(target),'cases':[{k:r[k] for k in ('case','status','retry_count','returned_count','validation_passed','completed_operations_repeated')} for r in reports]},ensure_ascii=False))

if __name__=='__main__':main()
