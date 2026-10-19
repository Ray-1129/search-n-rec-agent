"""Offline evaluation of frozen knowledge; never changes production RAG."""
import hashlib,json,math,time,uuid
from pathlib import Path
from statistics import mean
import numpy as np
from evaluation.product_golden import validate,sha,read,write,approved,evidence_metrics,human_ndcg,review
from evaluation.chunk_experiment import chunk_document,load_tokenizer
from retrieval.vector_search import TextEncoder,normalized,MODEL_ID,MODEL_REVISION,QUERY_INSTRUCTION
from ranking.reranker import get_reranker,REVISION as RERANK_REVISION
from rag.service import PROMPT,GroundedAnswer
from retrieval.llm import LLMRecall,LLMResponseError

def dataset_hash(base,formal):return sha((Path(base)/('questions.golden.jsonl' if formal else 'questions.draft.jsonl')).read_bytes())
def run(base,sizes,output,split='dev',rerank=False,allow_draft=False,qrels_path=None,enc=None,tok=None,scorer=None):
    base=Path(base);formal=not allow_draft;docs,qs,m=validate(base,formal)
    if Path(output).exists():raise ValueError('Refuse overwriting a report')
    if not sizes or any(type(s) is not int or s<1 or s>510 for s in sizes):raise ValueError('Sizes must be 1..510')
    if rerank and len(sizes)>2:raise ValueError('Rerank comparison requires at most two shortlisted sizes')
    if split not in ('dev','test'):raise ValueError('Invalid split')
    qhash=dataset_hash(base,formal)
    if split=='test':
        if allow_draft:raise ValueError('No draft test evaluation')
        frozen=json.loads((base/'selection.freeze.json').read_text(encoding='utf-8'))
        if frozen['questions_sha256']!=qhash or frozen['corpus_sha256']!=m['documents_sha256'] or frozen['sizes']!=sizes or frozen['rerank']!=rerank:raise ValueError('Configuration does not match frozen selection')
        with (base/'test.started.json').open('x',encoding='utf-8') as f:json.dump({'started_at':time.time(),'output':str(output)},f)
    selected=[q for q in qs if q['split']==split];docids={x for q in selected for x in q['scope_doc_ids']}
    docs=[d for d in docs if d['doc_id'] in docids]
    enc=enc or TextEncoder();tok=tok or load_tokenizer();labels=read(qrels_path) if qrels_path else []
    if any(x['questions_sha256']!=qhash for x in labels):raise ValueError('Stale qrels')
    if len({(x['question_id'],x['size'],x['chunk_id']) for x in labels})!=len(labels):raise ValueError('Duplicate qrels')
    result={'status':'DRAFT_NOT_GOLDEN' if allow_draft else 'human_reviewed_questions','split':split,'questions_sha256':qhash,'corpus_sha256':m['documents_sha256'],'embedding_model':MODEL_ID,'embedding_revision':MODEL_REVISION,'reranker_revision':RERANK_REVISION if rerank else None,'top_k':4,'candidate_k':20,'budget':1024,'overlap':0,'rerank':rerank,'records':[],'summaries':[]}
    for size in sizes:
        chunks=[c for d in docs for c in chunk_document(d,tok,size)]
        texts=[c['text'] for c in chunks]
        if any(len(x)>enc.model.max_seq_length for x in enc.model.tokenizer(texts,truncation=False)['input_ids']):raise ValueError('No silent embedding truncation')
        vectors=normalized(enc.encode_documents(texts),len(texts))
        for q in selected:
            start=time.perf_counter();pool_indices=[i for i,c in enumerate(chunks) if c['doc_id'] in q['scope_doc_ids']];pool=[chunks[i] for i in pool_indices]
            if len(enc.model.tokenizer(QUERY_INSTRUCTION+q['question'],truncation=False)['input_ids'])>enc.model.max_seq_length:raise ValueError('Query too long')
            v=normalized(enc.encode_query(q['question']),1)[0];scores=vectors[pool_indices]@v
            order=sorted(range(len(pool)),key=lambda i:(-float(scores[i]),pool[i]['chunk_id']))[:20]
            candidates=[dict(pool[i],retrieval_score=float(scores[i]),retrieval_rank=j+1) for j,i in enumerate(order)]
            recall_ms=(time.perf_counter()-start)*1000;start=time.perf_counter();ranked=candidates
            if rerank:
                rs=(scorer or get_reranker()).score_texts(q['question'],[c['text'] for c in candidates],strict=True)
                if len(rs)!=len(candidates) or any(not math.isfinite(float(x)) for x in rs):raise ValueError('Invalid rerank scores')
                ranked=[dict(candidates[i],rerank_score=float(rs[i])) for i in sorted(range(len(rs)),key=lambda i:(-float(rs[i]),i))]
            rerank_ms=(time.perf_counter()-start)*1000 if rerank else 0
            budget=[];used=0
            for c in ranked:
                if used+c['tokens']>1024:break
                budget.append(c);used+=c['tokens']
            qlabels={x['chunk_id']:x for x in labels if x['question_id']==q['question_id'] and x['size']==size}
            metrics=evidence_metrics(q,ranked[:4]);metrics.update(qrels_complete=bool(qlabels),ndcg_human=human_ndcg(q,ranked[:4],pool,qlabels),context_tokens=sum(c['tokens'] for c in ranked[:4]),budget_context_tokens=used,budget_evidence_recall=evidence_metrics(q,budget)['evidence_recall'])
            result['records'].append(dict(question_id=q['question_id'],product_id=q['product_id'],size=size,answerability=q['answerability'],question=q['question'],metrics=metrics,recall_ms=recall_ms,rerank_ms=rerank_ms,candidates=candidates,sources=ranked[:4],pool=pool))
        current=[r for r in result['records'] if r['size']==size]
        summary={'size':size,'questions':len(current),'evidence_questions':sum(r['answerability']!='absent' for r in current)}
        for key in ('evidence_recall','complete_evidence','ndcg_human','context_tokens','budget_context_tokens','budget_evidence_recall'):
            values=[r['metrics'][key] for r in current if r['metrics'][key] is not None];summary[key]=mean(values) if values else None;summary[key+'_n']=len(values)
        result['summaries'].append(summary)
    Path(output).parent.mkdir(parents=True,exist_ok=True);Path(output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# 商品RAG检索对比',f"状态：{result['status']}；集合：{split}；rerank={rerank}",
           '证据覆盖按必要证据组计算，组内等价出处任选；无证据题不进入覆盖率分母。人工NDCG为空表示尚未标注或无正相关块。',
           '|size|题数|有证据题数|证据Recall@4|完整证据命中率|预算覆盖|人工NDCG@4|',
           '|---|---|---|---|---|---|---|']
    for x in result['summaries']:
        lines.append('|'+ '|'.join(str(x[k]) for k in ['size','questions','evidence_questions','evidence_recall','complete_evidence','budget_evidence_recall','ndcg_human'])+'|')
    lines += ['', '## 未找齐证据的题目（需人工核实原因）']
    for r in result['records']:
        if r['metrics']['complete_evidence']==0:lines.append(f"- {r['question_id']} / size={r['size']}：{r['question']}；覆盖={r['metrics']['evidence_recall']}")
    Path(output).with_suffix('.md').write_text('\n'.join(lines),encoding='utf-8')
    return result

def export_qrels(report,output):
    rows=[]
    for r in report['records']:
        for c in r['pool']:rows.append(dict(questions_sha256=report['questions_sha256'],question_id=r['question_id'],size=r['size'],chunk_id=c['chunk_id'],question=r['question'],text=c['text'],grade=None,review=review()))
    if Path(output).exists():raise ValueError('Do not overwrite labels')
    write(output,rows)

def generate_answers(base,report,output_dir,client=None):
    base=Path(base);docs,qs,m=validate(base,True);qhash=dataset_hash(base,True)
    if report['questions_sha256']!=qhash or report['corpus_sha256']!=m['documents_sha256']:raise ValueError('Stale report')
    if len({r['size'] for r in report['records']})>2:raise ValueError('LLM eval restricted to two shortlisted sizes')
    out=Path(output_dir)
    if out.exists():raise ValueError('Do not overwrite blinded answers')
    client=client or LLMRecall();client.check_configuration();out.mkdir(parents=True)
    write(out/'private_map.jsonl',[]);write(out/'answers.blind.jsonl',[])
    for r in report['records']:
        sources=[{'source_id':c['chunk_id'],'text':c['text']} for c in r['sources']]
        payload={'model':client.model,'temperature':0,'max_tokens':1800,'response_format':{'type':'json_object'},'messages':[{'role':'system','content':PROMPT+'\nJSON Schema:\n'+json.dumps(GroundedAnswer.model_json_schema(),ensure_ascii=False)},{'role':'user','content':json.dumps({'question':r['question'],'evidence':sources},ensure_ascii=False)}]}
        if client.is_deepseek:payload['thinking']={'type':'disabled'}
        start=time.perf_counter();error=None;result=None
        try:
            choice=(client.transport or client._post)(payload)['choices'][0]
            if choice.get('finish_reason')!='stop':raise ValueError('Truncated generation')
            result=GroundedAnswer.model_validate_json(choice['message']['content']).model_dump()
            allowed={c['source_id']:c['text'] for c in sources}
            for claim in result['claims']:
                for c in claim['citations']:
                    if not c['quote'].strip() or c['source_id'] not in allowed or c['quote'] not in allowed[c['source_id']]:raise ValueError('Invalid citation')
        except Exception as exc:
            error=type(exc).__name__;result=None
        aid=uuid.uuid4().hex
        # Blinded reviewer sees evidence text but no size/rank/config identifiers.
        public_ids={c['source_id']:f'E{i+1}' for i,c in enumerate(sources)}
        if result:
            for claim in result['claims']:
                for c in claim['citations']:c['source_id']=public_ids[c['source_id']]
        blind=dict(answer_id=aid,question_id=r['question_id'],question=r['question'],answer=result,error=error,evidence=[{'source_id':public_ids[c['source_id']],'text':c['text']} for c in sources],correct_complete=None,citations_supported=None,review=review())
        private=dict(answer_id=aid,size=r['size'],rerank=report['rerank'],question_id=r['question_id'],questions_sha256=qhash,corpus_sha256=m['documents_sha256'],model=client.model,prompt_sha256=sha(PROMPT.encode()),temperature=0,latency_ms=(time.perf_counter()-start)*1000)
        for name,row in [('answers.blind.jsonl',blind),('private_map.jsonl',private)]:
            with (out/name).open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')

def summarize_answers(base,directory):
    _,qs,m=validate(base,True);by={q['question_id']:q for q in qs};qhash=dataset_hash(base,True)
    answers=read(Path(directory)/'answers.blind.jsonl');mapping={r['answer_id']:r for r in read(Path(directory)/'private_map.jsonl')}
    if not answers or len({r['answer_id'] for r in answers})!=len(answers) or set(mapping)!={r['answer_id'] for r in answers}:raise ValueError('Missing or duplicate answer records')
    if len({(r['model'],r['prompt_sha256'],r['temperature']) for r in mapping.values()})!=1:raise ValueError('Generation settings must stay fixed')
    groups={}
    for r in answers:
        p=mapping[r['answer_id']]
        if p['questions_sha256']!=qhash or p['corpus_sha256']!=m['documents_sha256']:raise ValueError('Stale answer evaluation')
        if not approved(r['review']) or type(r['correct_complete']) is not bool:raise ValueError('Human answer review required')
        if r['answer'] and r['answer']['claims'] and type(r['citations_supported']) is not bool:raise ValueError('Citation review required')
        groups.setdefault((p['size'],p['rerank']),[]).append((r,by[r['question_id']],p))
    result=[]
    for (size,rerank),rows in groups.items():
        if len({q['question_id'] for r,q,p in rows})!=len(rows):raise ValueError('Duplicate question evaluations')
        abstain=[r for r,q,p in rows if q['expected_behavior']=='abstain'];answerable=[r for r,q,p in rows if q['expected_behavior']!='abstain'];cited=[r for r,q,p in rows if r['answer'] and r['answer']['claims']]
        refuses=lambda r:bool(r['answer'] and r['answer']['status']=='insufficient_evidence')
        result.append(dict(size=size,rerank=rerank,n=len(rows),correct_complete_rate=mean(r['correct_complete'] and not r['error'] for r,q,p in rows),citation_supported_rate=mean(r['citations_supported'] for r in cited) if cited else None,citation_n=len(cited),correct_abstention_rate=mean(refuses(r) and r['correct_complete'] for r in abstain) if abstain else None,abstention_n=len(abstain),false_abstention_rate=mean(refuses(r) for r in answerable) if answerable else None,answerable_n=len(answerable),errors=sum(bool(r['error']) for r,q,p in rows),mean_latency_ms=mean(p['latency_ms'] for r,q,p in rows)))
    return result


def attach_qrels(base,report,labels,output):
    """Score an existing immutable retrieval run without re-running the test set."""
    _,qs,m=validate(base,True)
    qhash=dataset_hash(base,True)
    if report['questions_sha256']!=qhash or report['corpus_sha256']!=m['documents_sha256']:raise ValueError('Stale report')
    if any(x['questions_sha256']!=qhash for x in labels):raise ValueError('Stale qrels')
    if len({(x['question_id'],x['size'],x['chunk_id']) for x in labels})!=len(labels):raise ValueError('Duplicate qrels')
    if Path(output).exists():raise ValueError('Do not overwrite report')
    for r in report['records']:
        current={x['chunk_id']:x for x in labels if x['question_id']==r['question_id'] and x['size']==r['size']}
        if not current:raise ValueError('Missing question qrels')
        r['metrics']['ndcg_human']=human_ndcg({},r['sources'],r['pool'],current)
        r['metrics']['qrels_complete']=True
    for s in report['summaries']:
        vals=[r['metrics']['ndcg_human'] for r in report['records'] if r['size']==s['size'] and r['metrics']['ndcg_human'] is not None]
        s['ndcg_human']=mean(vals) if vals else None;s['ndcg_human_n']=len(vals)
    Path(output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report
