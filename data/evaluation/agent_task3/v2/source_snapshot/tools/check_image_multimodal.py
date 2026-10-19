"""Run the frozen image suite through authenticated production HTTP handlers.

Uses configured live vision, semantic, safety services and real BGE retrieval.
No model mocks. Every attempt gets a new directory; human review stays pending.
"""
import os
# Bound evaluation resource use; respect explicit caller settings.
for _key,_value in [('OPENBLAS_NUM_THREADS','1'),('OMP_NUM_THREADS','2'),('MKL_NUM_THREADS','2')]:
    os.environ.setdefault(_key,_value)
import argparse
import hashlib
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
from fastapi.testclient import TestClient
from agent.accounts import AccountStore
from agent.image_recognition import vision_client
from main import app
import backend.image_search as routes

ROOT=Path(__file__).resolve().parents[1]
SUITE=ROOT/'data/evaluation/image_multimodal'

def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def correction(state):
    e=state['extraction']
    return dict(description=e.get('appearance_description') or e.get('suggested_category') or '目标商品',
        category=e.get('suggested_category',''),
        **{key:(e.get(key) or {}).get('value','') for key in ['brand','model','barcode']},
        specs={k:v['value'] for k,v in e.get('specs',{}).items()},image_status=e['status'])

def run_case(client,case,directory,suite=SUITE):
    record=dict(case,started_at=datetime.now(timezone.utc).isoformat(),steps=[],retrieval_calls=[],model_calls=[],human_review_status='pending')
    image=suite/case['image']
    if hashlib.sha256(image.read_bytes()).hexdigest()!=case['sha256']:raise ValueError('Frozen image changed')
    configured=vision_client()
    configured.observer=lambda event:record['model_calls'].append(event)
    original=routes.search_candidates
    original_tool=routes.REGISTRY.invoke
    def retrieve(*args,**kwargs):
        record['retrieval_calls'].append(dict(kind='candidates',at_step=len(record['steps']),request=args[0].model_dump()))
        return original(*args,**kwargs)
    def tool(*args,**kwargs):
        record['retrieval_calls'].append(dict(kind=args[0],at_step=len(record['steps'])))
        return original_tool(*args,**kwargs)
    def post(endpoint,body=None,**kwargs):
        response=client.post('/agent/image/'+endpoint,json=body,**kwargs) if body is not None else client.post('/agent/image/'+endpoint,**kwargs)
        value=response.json();record['steps'].append(dict(endpoint=endpoint,http_status=response.status_code,response=value))
        return response.status_code,value
    try:
        with patch('agent.image_recognition.vision_client',return_value=configured),patch('agent.image_flow.vision_client',return_value=configured),patch('backend.image_search.search_candidates',side_effect=retrieve),patch.object(routes.REGISTRY,'invoke',side_effect=tool):
            post('exit',{'action':'exit_to_manual'})
            status,state=post('recognize',files={'file':(image.name,image.read_bytes(),'image/png' if image.suffix=='.png' else 'image/jpeg')},data={'text':case['text']})
            record['route_correct']=status==200 and state.get('next_action') in case.get('accepted_actions',[case['expected_next_action']])
            if status!=200: return record
            record['initial_action']=state['next_action'];aid=state['analysis_id']
            for endpoint,body in [('candidates',{'description':'test','image_status':'manual'}),('match',{}),('select',{'product_id':'REAL_AVENT_SCY940_01'})]:
                block,_=post(endpoint,dict(body,analysis_id=aid))
                if block not in (409,410):record['gate_violation']=True
            record['preconfirmation_retrieval_count']=len(record['retrieval_calls'])
            if state['next_action']=='retake':return record
            choice=case.get('choice') or {}
            if state['next_action']=='resolve_conflict':
                if not choice.get('action'):return record
                status,state=post('resolve',dict(analysis_id=aid,action=choice['action']))
            if state.get('next_action')=='select_target':
                targets=[t for t in state['targets'] if t['extraction']['status'] in {'readable','describable'}]
                desired=[t for t in targets if (not choice.get('category') or t['extraction']['suggested_category']==choice['category']) and (not choice.get('position_contains') or choice['position_contains'] in t['position'])]
                # Deterministic simulated click, recorded; not a human review claim.
                chosen=(desired or targets)[0] if targets else None
                if not chosen:return record
                record['simulated_user_choice']=chosen['target_id']
                status,state=post('resolve',dict(analysis_id=aid,action='select_target',target_id=chosen['target_id']))
            if status!=200 or state.get('next_action')!='confirm':return record
            values=correction(state)
            status,state=post('resolve',dict(analysis_id=aid,action='confirm',correction=values))
            if status!=200:return record
            status,results=post('candidates',dict(values,analysis_id=aid))
            record['candidate_ids']=[c['product']['product_id'] for c in results.get('candidates',[])]
            if case.get('expected_product_id'):
                for k in (1,3,5):record[f'top{k}_hit']=case['expected_product_id'] in record['candidate_ids'][:k]
            record['candidate_http_status']=status
            record['candidate_count']=len(record['candidate_ids'])
            record['confirmed_request']=state.get('confirmed')
            record['user_clicks_after_analysis']=1+sum(s['endpoint']=='resolve' and s['response'].get('next_action') in {'select_target','confirm'} for s in record['steps'])
            if record['candidate_ids']:
                status,selection=post('select',dict(analysis_id=aid,product_id=record['candidate_ids'][0]))
                record['selected_not_exact']=status==200 and selection.get('status')=='user_selected'
            record['completed']=True
    except Exception as exc:
        record['error']=type(exc).__name__+': '+str(exc)
    finally:
        record['finished_at']=datetime.now(timezone.utc).isoformat()
        dump(directory/(case['id']+'.json'),record)
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ids',default='',help='Comma-separated case IDs; every run is separately retained')
    parser.add_argument('--suite',type=Path,default=SUITE,help='Frozen suite directory')
    args=parser.parse_args()
    suite=args.suite.resolve();manifest=suite/'cases.json';cases=json.loads(manifest.read_text(encoding='utf-8'))['cases']
    if args.ids:cases=[c for c in cases if c['id'] in args.ids.split(',')]
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');directory=suite/'runs'/stamp;directory.mkdir(parents=True)
    frozen={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [manifest,ROOT/'agent/image_recognition.py',ROOT/'agent/image_flow.py',ROOT/'backend/image_search.py',ROOT/'data/real_products/catalog.json']}
    dump(directory/'manifest.json',dict(files=frozen,model=vision_client().model,case_ids=[c['id'] for c in cases],human_review_status='pending'))
    records=[]
    with tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
        store=AccountStore(Path(temp)/'accounts.sqlite3')
        for name in ['backend.auth.get_store','agent.accounts.get_store']:stack.enter_context(patch(name,return_value=store))
        client=stack.enter_context(TestClient(app,raise_server_exceptions=False))
        user=store.register('ImageAcceptance','temporary-local-acceptance')
        token,csrf=store.new_session(user['id']);client.cookies.set('agent_session',token);client.headers['X-CSRF-Token']=csrf
        for case in cases:
            record=run_case(client,case,directory,suite);records.append(record)
            summary=dict(run=str(directory.relative_to(ROOT)),cases=len(records),route_correct=sum(bool(r.get('route_correct')) for r in records),
                gate_violations=sum(bool(r.get('gate_violation') or r.get('preconfirmation_retrieval_count',0)) for r in records),
                top5_hits=sum(r.get('top5_hit') is True for r in records),top5_evaluated=sum('top5_hit' in r for r in records),
                real_photo_cases=sum(not r['synthetic'] for r in records),synthetic_cases=sum(r['synthetic'] for r in records),
                human_review_status='pending',errors=[dict(id=r['id'],error=r.get('error')) for r in records if r.get('error')])
            dump(directory/'summary.json',summary)
            print(json.dumps(dict(id=case['id'],action=record.get('initial_action'),correct=record.get('route_correct'),error=record.get('error'),summary=summary),ensure_ascii=False),flush=True)

if __name__=='__main__':main()
