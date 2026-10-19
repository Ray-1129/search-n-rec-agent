"""Reproducible text Agent evaluation: prepare, run, report. Uses real configured LLMs."""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import time
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / 'data/evaluation/agent_task3'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()


def append(path, row):
    with Path(path).open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n'); f.flush(); os.fsync(f.fileno())


def journal(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines() if s.strip()] if Path(path).exists() else []


def sources():
    return {p.relative_to(ROOT).as_posix():digest(p) for folder in ('agent','retrieval','ranking','tools','evaluation')
            for p in sorted((ROOT/folder).glob('*.py'))}


def assets():
    from retrieval.vector_search import INDEX_PATH, MODEL_DIR
    from ranking.reranker import MODEL_DIR as RANK
    paths=[ROOT/'data/week1_task2/products.csv', INDEX_PATH]
    paths += [p for base in (MODEL_DIR,RANK) for p in base.rglob('*') if p.is_file()
              and p.suffix in ('.safetensors','.json','.txt','.model')]
    return {p.relative_to(ROOT).as_posix():digest(p) for p in sorted(set(paths))}


def config():
    from retrieval.llm import LLMRecall
    from urllib.parse import urlsplit
    c=LLMRecall(); c.check_configuration()
    return dict(model=c.model,provider=c.provider,endpoint_host=urlsplit(c.endpoint).hostname,
                temperature=0,mode='llm',planner_mode='llm',top_k=5,cpu_threads=4,
                timeout_seconds=300,safety_gateway=False,persistent_memory=False)


def prepare(directory):
    from evaluation.agent_task3_data import build_cases
    from retrieval.catalog import load_products
    directory.mkdir(parents=True,exist_ok=True)
    if (directory/'cases.json').exists(): raise ValueError('Dataset already frozen; refusing overwrite')
    write(directory/'cases.json',build_cases(load_products()))
    write(directory/'dataset_manifest.json',dict(cases_sha256=digest(directory/'cases.json'),
          config=config(),assets=assets(),created_at=time.time(),
          review='Independent category/price/material/negation oracles; controlled scenes use actual catalog IDs.'))
    print('Frozen 50 cases',flush=True)


def normalize_usage(events):
    requests=[e for e in events if e.get('event')=='request']
    available=[e.get('response',{}).get('usage') for e in requests if isinstance(e.get('response'),dict)]
    valid=[u for u in available if isinstance(u,dict) and all(isinstance(u.get(k),int) and not isinstance(u.get(k),bool)
           and u[k]>=0 for k in ('prompt_tokens','completion_tokens','total_tokens'))]
    return dict(requests=len(requests),requests_with_usage=len(valid),
                coverage=len(valid)/len(requests) if requests else None,
                prompt_tokens=sum(u['prompt_tokens'] for u in valid) if valid else None,
                completion_tokens=sum(u['completion_tokens'] for u in valid) if valid else None,
                total_tokens=sum(u['total_tokens'] for u in valid) if valid else None,
                error_retry=any(e.get('attempt',1)>1 for e in requests))


def make_registry(case, products, emit):
    from tools.agent_tools import REGISTRY, ToolRegistry
    from retrieval.vector_search import VectorUnavailable
    from agent.quality import assess_quality
    pool=[products[pid] for pid in case['fixture_ids']]
    calls=0
    def handler(spec):
        def run(args):
            nonlocal calls
            scene=case['scene']
            if spec.name=='get_user_profile' and case['profile']:
                return {'user_profile':case['profile']}
            if spec.name in ('search_products','vector_search') and scene!='live':
                calls+=1
                if scene=='timeout': raise TimeoutError('Controlled evaluation timeout')
                if scene=='unavailable': raise VectorUnavailable('Controlled unavailable model')
                if scene=='invalid_output':return {'results':[],'returned_count':7}
                values=pool
                if scene in ('always_empty','empty_response'):values=[]
                if scene=='empty_initial' and calls<=4:values=[]
                if scene=='deeper_only' and args.top_k<300:values=[]
                if scene=='limited':values=pool[:2]
                if scene in ('quality','quality_empty'):
                    good=[p for p in products.values() if p['category']==case['expected_intent']['category'] and assess_quality(case['turns'][0],[p])['passed']]
                    bad=[p for p in products.values() if p['category']==case['expected_intent']['category'] and not assess_quality(case['turns'][0],[p])['passed']]
                    values=good[:12] if scene=='quality' and args.query.startswith('便携 ') else bad[:12]
                return {'results':values,'returned_count':len(values)}
            if scene=='filter_failure' and spec.name=='filter_products':raise OSError('Controlled filter failure')
            if scene=='rank_failure' and spec.name=='rerank_products':raise OSError('Controlled rank failure')
            return spec.handler(args)
        return run
    class RecordingRegistry(ToolRegistry):
        def invoke(self,name,arguments,state=None,target=None):
            emit({'event':'tool_start','tool':name,'arguments':arguments,
                  'intent':state.intent.model_dump() if state and state.intent else None,
                  'candidate_ids':[p.product_id for p in state.candidates] if state else [],
                  'filtered_ids':[p.product_id for p in state.filtered_candidates] if state else []})
            result=super().invoke(name,arguments,state,target)
            emit({'event':'tool_end','tool':name,'result':result.model_dump(),
                  'call':state.tool_history[-1].model_dump() if state else None})
            return result
    return RecordingRegistry([replace(s,handler=handler(s)) for s in REGISTRY.specs.values()])


def score(case, states, events, products):
    from retrieval.attribute_filter import rejection_reasons
    from agent.query_enhancement import Intent
    from agent.quality import assess_quality
    from tools.agent_tools import REGISTRY
    failures=[]; marks=[]
    final=states[-1] if states else {}
    if final.get('status')!=case['expected_status']:failures.append('terminal_status')
    expected=case['expected_intent']
    if case['expected_status']=='completed':
        actual=final.get('intent') or {}
        if expected:
            for k in ('category','price_min','price_max','material','coating','brands','excluded_brands','excluded_materials'):
                if actual.get(k)!=expected[k]:failures.append('intent_'+k)
        results=final.get('results',[])
        if len(results)<case['minimum_results']:failures.append('minimum_results')
        if case['scene'] in ('always_empty','empty_response','quality_empty') and results:failures.append('expected_empty')
        if len(results)>5 or len({p['product_id'] for p in results})!=len(results):failures.append('result_count_or_duplicates')
        for p in results:
            original=products.get(p['product_id'])
            if not original or any(p.get(k)!=original.get(k) for k in ('title','category','brand','price','attributes')):
                failures.append('catalog_integrity')
            if original and expected and rejection_reasons(original,Intent(**expected)):failures.append('hard_constraints')
        if not assess_quality(final.get('query',''),results)['passed']:failures.append('quality_evidence')
        if not final.get('answer'):failures.append('missing_answer')
        if case['profile'] and results and not all('ranking_features' in p for p in results):failures.append('personalization_missing')
    if case['expected_status']=='clarify' and not (final.get('intent') or {}).get('message'):failures.append('missing_question')
    if case['expected_status']=='failed':
        if final.get('results'):failures.append('failed_with_results')
        if not final.get('answer'):failures.append('missing_failure_explanation')
    for s in states:
        if s.get('retry_count',0)>2:failures.append('retry_limit')
    turn_index=0
    for event in events:
        if event.get('event')=='state':
            turn_index+=1
            continue
        if event.get('event')!='tool_start':continue
        name=event['tool'];args=event['arguments']; reasons=[]
        if name not in case['allowed_tools']:reasons.append('unexpected_tool')
        try:REGISTRY.specs[name].input_model.model_validate(args)
        except (ValueError,KeyError):reasons.append('invalid_arguments')
        intent=event.get('intent') or {}
        if intent.get('status')!='ready':reasons.append('before_ready')
        if name in ('filter_products','rerank_products'):
            ids={p['product_id'] for p in args.get('products',[])}
            allowed=set(event['candidate_ids'] if name=='filter_products' else event['filtered_ids'])
            if not ids<=allowed:reasons.append('wrong_dependencies')
        if name=='filter_products' and args.get('intent')!=intent:reasons.append('changed_constraints')
        if name=='filter_products' and expected and turn_index==len(case['turns'])-1:
            for key in ('category','price_min','price_max','material','coating','brands','excluded_brands','excluded_materials'):
                if args.get('intent',{}).get(key)!=expected[key]:reasons.append('incorrect_semantic_'+key)
        if name=='get_user_profile' and args.get('user_id')!='EVAL_USER':reasons.append('wrong_user')
        marks.append(dict(tool=name,correct=not reasons,reasons=reasons))
    called={m['tool'] for m in marks}
    missing=[t for t in case['required_tools'] if t not in called]
    if missing:failures.append('missing_required_tools')
    if case['expected_status'] in ('clarify','out_of_scope') and marks:failures.append('unnecessary_tools')
    if case['scene'] in ('empty_initial','deeper_only','quality') and final.get('retry_count',0)==0:failures.append('routing_not_triggered')
    return dict(passed=not failures,failures=sorted(set(failures)),tool_marks=marks,missing_tools=missing,
                review_status='automatic_assertions; inspect changed and failed cases in review.json')


def worker(conn):
    os.environ['OMP_NUM_THREADS']='4';os.environ['MKL_NUM_THREADS']='4'
    try:
        import torch
        torch.set_num_threads(4)
        from tools.agent_tools import catalog, REGISTRY
        products=catalog()
        # Warm the exact real search/rerank implementations; never part of formal counts.
        r=REGISTRY.invoke('search_products',dict(query='奶瓶',method='hybrid',top_k=10))
        if r.status!='success':raise RuntimeError('Search warmup failed: '+str(r.error))
        r=REGISTRY.invoke('rerank_products',dict(query='奶瓶',products=r.data['results'][:2],top_k=2))
        if r.status!='success':raise RuntimeError('Rerank warmup failed: '+str(r.error))
        conn.send({'ready':True})
    except Exception as exc:
        conn.send({'fatal':type(exc).__name__+': '+str(exc)});return
    from retrieval.llm import LLMRecall
    from agent.planned_pipeline import run_planned_pipeline
    from agent.conversation import Conversation,merge_reply
    from agent.clarification import clarification
    while True:
        item=conn.recv()
        if item is None:return
        case,path=item;events=[];states=[]
        def emit(event):
            events.append(event);append(path,event)
        client=LLMRecall(observer=emit)
        registry=make_registry(case,products,emit)
        session=None;history=[]
        started=time.perf_counter()
        try:
            for turn in case['turns']:
                query=merge_reply(session,turn) if session else turn
                if session:history.append({'role':'user','content':turn})
                state=run_planned_pipeline(query,user_id='EVAL_USER' if case['profile'] else None,
                      mode='llm',planner_mode='llm',top_k=5,client=client,planner_client=client,
                      registry=registry,current_catalog=products,conversation=history or None)
                states.append(state.model_dump());emit({'event':'state','state':states[-1]})
                reason=clarification(state.intent)['reason'] if state.status=='clarify' else ''
                session=Conversation(query=query,mode='llm',user_id=None,top_k=5,reason=reason)
                history.extend([{'role':'user','content':query},{'role':'assistant','content':state.intent.message if state.intent else ''}])
            result=dict(id=case['id'],group=case['group'],states=states,
                        latency_ms=(time.perf_counter()-started)*1000,usage=normalize_usage(events),
                        recall_retry=any(s['retry_count']>0 for s in states),score=score(case,states,events,products))
            conn.send(result)
        except Exception as exc:
            conn.send(dict(id=case['id'],group=case['group'],states=states,
                  latency_ms=(time.perf_counter()-started)*1000,usage=normalize_usage(events),recall_retry=False,
                  score=dict(passed=False,failures=['runner_'+type(exc).__name__],tool_marks=[],missing_tools=[])))


def start_worker():
    parent,child=mp.Pipe();process=mp.Process(target=worker,args=(child,));process.start()
    if not parent.poll(240):process.terminate();process.join();raise RuntimeError('Warmup timeout')
    ready=parent.recv()
    if not ready.get('ready'):process.join();raise RuntimeError(str(ready))
    return process,parent


def timeout_result(case,events,products,timeout):
    states=[e['state'] for e in events if e.get('event')=='state']
    scoring=score(case,states,events,products)
    scoring['passed']=False;scoring['failures'].append('timeout')
    return dict(id=case['id'],group=case['group'],states=states,latency_ms=timeout*1000,
                usage=normalize_usage(events),recall_retry=any(s.get('retry_count',0)>0 for s in states),score=scoring)


def validate_resume(rows,hashes,manifest):
    if manifest['sources']!=hashes:raise ValueError('Sources changed during run; refusing mixed versions')
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate result IDs')
    return {r['id'] for r in rows}


def aggregate(rows):
    marks=[m for r in rows for m in r['score']['tool_marks']]
    times=sorted(r['latency_ms'] for r in rows);n=len(rows)
    requests=sum(r['usage']['requests'] for r in rows);available=sum(r['usage']['requests_with_usage'] for r in rows)
    return dict(tasks=n,successes=sum(r['score']['passed'] for r in rows),
         task_success_rate=sum(r['score']['passed'] for r in rows)/n if n else None,
         tool_calling_accuracy=sum(m['correct'] for m in marks)/len(marks) if marks else None,
         tool_calls=len(marks),average_tool_calls=len(marks)/n if n else None,
         retry_rate=sum(r['recall_retry'] or r['usage']['error_retry'] for r in rows)/n if n else None,
         recall_retry_tasks=sum(r['recall_retry'] for r in rows),error_retry_tasks=sum(r['usage']['error_retry'] for r in rows),
         mean_latency_ms=sum(times)/n if n else None,p95_latency_ms=times[math.ceil(n*.95)-1] if n else None,
         model_requests=requests,requests_with_usage=available,usage_coverage=available/requests if requests else None,
         **{k:sum(r['usage'][k] or 0 for r in rows) if available else None for k in ('prompt_tokens','completion_tokens','total_tokens')},
         missing_required_calls=sum(len(r['score']['missing_tools']) for r in rows))


def run(directory,version,ids=None,resume=False,timeout=300):
    manifest=read(directory/'dataset_manifest.json')
    if digest(directory/'cases.json')!=manifest['cases_sha256']:raise ValueError('Frozen cases changed')
    if config()!=manifest['config'] or assets()!=manifest['assets']:raise ValueError('Configuration/assets changed')
    cases=read(directory/'cases.json')
    if ids:
        wanted=set(ids.split(','))
        if not wanted<={c['id'] for c in cases}:raise ValueError('Unknown case ID')
        cases=[c for c in cases if c['id'] in wanted]
    out=directory/version;out.mkdir(exist_ok=True)
    meta=out/'manifest.json';hashes=sources()
    if meta.exists():
        if not resume:raise ValueError('Run exists; use --resume, no result overwrites')
        if read(meta)['sources']!=hashes or read(meta)['timeout']!=timeout:raise ValueError('Sources/timeout changed during run')
    else:
        write(meta,dict(version=version,sources=hashes,dataset=manifest,timeout=timeout,created_at=time.time()))
        for name in hashes:
            target=out/'source_snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
    rows=journal(out/'results.jsonl');done=validate_resume(rows,hashes,read(meta))
    pending=[c for c in cases if c['id'] not in done]
    process=conn=None
    try:
        if pending:process,conn=start_worker()
        for case in pending:
            trace=out/(case['id']+'.events.jsonl')
            if trace.exists():raise ValueError(f'Unfinished attempt {case["id"]}; archive trace explicitly before resume')
            append(trace,dict(event='case_start',id=case['id'],case=case,started_at=time.time()))
            conn.send((case,str(trace)))
            if conn.poll(timeout):row=conn.recv()
            else:
                process.terminate();process.join();events=journal(trace)
                from tools.agent_tools import catalog
                row=timeout_result(case,events,catalog(),timeout)
                process=conn=None
            append(out/'results.jsonl',row);rows.append(row)
            write(out/'summary.json',dict(overall=aggregate(rows),groups={g:aggregate([r for r in rows if r['group']==g]) for g in sorted({r['group'] for r in rows})}))
            print(version,case['id'],'PASS' if row['score']['passed'] else row['score']['failures'],round(row['latency_ms']/1000,1),'s',flush=True)
            if process is None and case!=pending[-1]:process,conn=start_worker()
    finally:
        if process:
            if process.is_alive():conn.send(None);process.join(10)
            if process.is_alive():process.terminate();process.join()


def report(directory):
    a=scored_rows(directory/'v1');b=scored_rows(directory/'v2')
    if len(a)!=50 or len(b)!=50 or {r['id'] for r in a}!={r['id'] for r in b}:raise ValueError('Need paired 50+50 results')
    aa={r['id']:r for r in a};changes=[dict(id=r['id'],v1=aa[r['id']]['score'],v2=r['score']) for r in b if aa[r['id']]['score']['passed']!=r['score']['passed']]
    write(directory/'comparison.json',dict(v1=aggregate(a),v2=aggregate(b),changed=changes))
    lines=['# Task 3：50 条 Agent 测试评估','', '真实 LLM 规划与理解，真实本地混合检索和 BGE 重排；路由与故障场景使用固定目录商品及受控注入。', '',
           '| 指标 | V1 | V2 |','|---|---:|---:|']
    x,y=aggregate(a),aggregate(b)
    for key in ('tasks','successes','task_success_rate','tool_calling_accuracy','average_tool_calls','retry_rate','recall_retry_tasks','error_retry_tasks','mean_latency_ms','p95_latency_ms','prompt_tokens','completion_tokens','total_tokens','usage_coverage','missing_required_calls'):
        lines.append(f'| {key} | {x[key]} | {y[key]} |')
    lines+=['','## 分类结果','','| 类别 | V1 成功 | V2 成功 |','|---|---:|---:|']
    for group in sorted({r['group'] for r in a}):
        lines.append(f'| {group} | {sum(r["score"]["passed"] for r in a if r["group"]==group)} | {sum(r["score"]["passed"] for r in b if r["group"]==group)} |')
    lines+=['','## 逐例结果','','| 用例 | V1 失败原因 | V2 失败原因 |','|---|---|---|']
    for r in b:lines.append(f'| {r["id"]} | {", ".join(aa[r["id"]]["score"]["failures"]) or "通过"} | {", ".join(r["score"]["failures"]) or "通过"} |')
    lines+=['','## 解释与限制','',
      'V2 的具体改动、失败审阅和因果解释见 review.json 与 changes.md；配对结果见 comparison.json。',
      '每版本每例仅运行一次；V2 参考了同一测试集的失败案例，因此这是固定测试集迭代评估，不证明泛化、稳定性或统计显著性。',
      '本轮直接评估文本执行器及会话合并，不覆盖 HTTP 安全网关、登录、持久化记忆、图片、语音或浏览器。',
      '工具准确率由参数、语义条件与依赖检查计算，不等价于工具成功率；故障注入失败不自动扣调用准确率。耗时可能受本机负载及 API 波动影响。',
      'Token 为实际返回用量的合计，缺失不作零值估算，覆盖率单列。']
    path=ROOT/'docs/agent_task3_evaluation.md';path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(path,flush=True)


def rescore(directory,version):
    """Retain execution journals; re-score both versions using the same audited scorer."""
    from tools.agent_tools import catalog
    cases={c['id']:c for c in read(directory/'cases.json')}
    out=directory/version;rows=journal(out/'results.jsonl');products=catalog();scored=[]
    for row in rows:
        events=journal(out/(row['id']+'.events.jsonl'))
        revised=score(cases[row['id']],row['states'],events,products)
        if 'timeout' in row['score']['failures']:
            revised['passed']=False;revised['failures'].append('timeout')
        scored.append(dict(row,original_score=row['score'],score=revised))
    write(out/'scored_results.json',scored)
    write(out/'scoring_manifest.json',dict(scorer_sha256=digest(Path(__file__)),
          raw_results_sha256=digest(out/'results.jsonl'),dataset_sha256=digest(directory/'cases.json'),
          traces={r['id']:digest(out/(r['id']+'.events.jsonl')) for r in rows},
          correction='Independent final intent applies only to final turn; previous turns retain dependency/schema checks.'))
    write(out/'rescored_summary.json',dict(overall=aggregate(scored),groups={g:aggregate([r for r in scored if r['group']==g]) for g in sorted({r['group'] for r in scored})}))
    print(version,aggregate(scored),flush=True)


def scored_rows(out):
    manifest=read(out/'scoring_manifest.json')
    if manifest['scorer_sha256']!=digest(Path(__file__)) or manifest['raw_results_sha256']!=digest(out/'results.jsonl'):
        raise ValueError('Scorer or raw results changed; re-score both versions')
    if manifest['dataset_sha256']!=digest(out.parent/'cases.json'):raise ValueError('Dataset changed')
    for case_id,checksum in manifest['traces'].items():
        if digest(out/(case_id+'.events.jsonl'))!=checksum:raise ValueError('Trace changed after scoring')
    return read(out/'scored_results.json')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','run','rescore','report'])
    parser.add_argument('--directory',type=Path,default=DEFAULT)
    parser.add_argument('--version',choices=['v1','v2'],default='v1')
    parser.add_argument('--ids');parser.add_argument('--resume',action='store_true')
    parser.add_argument('--timeout',type=float,default=300)
    args=parser.parse_args()
    if args.timeout<=0:parser.error('timeout must be positive')
    if args.command=='prepare':prepare(args.directory)
    elif args.command=='run':run(args.directory,args.version,args.ids,args.resume,args.timeout)
    elif args.command=='rescore':rescore(args.directory,args.version)
    else:report(args.directory)


if __name__=='__main__':main()
