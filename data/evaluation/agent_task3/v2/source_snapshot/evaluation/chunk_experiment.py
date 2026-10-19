"""Offline chunk-size experiments; source spans survive different chunk boundaries."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
from time import perf_counter
from retrieval.strategy import Strategy
from retrieval.vector_search import MODEL_DIR, MODEL_ID, MODEL_REVISION


def load_tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION,
        cache_dir=str(MODEL_DIR/'cache'), local_files_only=True, use_fast=True, trust_remote_code=False)


def chunk_document(doc, tokenizer, size, overlap=0):
    if type(size) is not int or size<1 or type(overlap) is not int or not 0<=overlap<size:
        raise ValueError('Require size > overlap >= 0')
    text=doc['text']
    offsets=tokenizer(text,add_special_tokens=False,return_offsets_mapping=True,truncation=False)['offset_mapping']
    chunks=[]
    for first in range(0,len(offsets),size-overlap):
        last=min(first+size,len(offsets))
        start=0 if first==0 else offsets[first][0]
        end=offsets[last][0] if last<len(offsets) else len(text)
        chunks.append({'chunk_id':f"{doc['doc_id']}:{size}:{overlap}:{first}",
                       'doc_id':doc['doc_id'],'start':start,'end':end,'tokens':last-first,
                       'text':text[start:end]})
        if last==len(offsets):break
    return chunks


def ndcg(grades, ideal_grades, k):
    def dcg(values):
        return sum((2**g-1)/math.log2(i+2) for i,g in enumerate(values[:k]))
    ideal=dcg(sorted(ideal_grades,reverse=True))
    return dcg(grades)/ideal if ideal else None


def covered(evidence, chunks):
    """Full coverage of a gold span, allowing adjacent retrieved chunks to combine."""
    cursor=evidence['start']
    intervals=sorted((c['start'],c['end']) for c in chunks if c['doc_id']==evidence['doc_id'])
    for start,end in intervals:
        if end<=cursor:continue
        if start>cursor:break
        cursor=max(cursor,end)
        if cursor>=evidence['end']:return True
    return False


def evidence_recall(evidence,chunks):
    return mean(covered(e,chunks) for e in evidence) if evidence else None


def evidence_grade(chunk,evidence):
    relevant=[e for e in evidence if e['doc_id']==chunk['doc_id']]
    if not relevant:return 0
    full=sum(chunk['start']<=e['start'] and chunk['end']>=e['end'] for e in relevant)
    if full:
        return 3 if full==len(evidence) else 2
    return 1 if any(chunk['start']<e['end'] and chunk['end']>e['start'] for e in relevant) else 0


def validate(documents,questions):
    docs={d['doc_id']:d for d in documents}
    if len(docs)!=len(documents) or not docs:raise ValueError('Empty or duplicate documents')
    for d in documents:
        if not d.get('source') or not d.get('text','').strip():raise ValueError('Source/text required')
    ids=set()
    for q in questions:
        if q['question_id'] in ids:raise ValueError('Duplicate question')
        ids.add(q['question_id'])
        if not q.get('question','').strip():raise ValueError('Empty question')
        if q['split'] not in ('dev','test'):raise ValueError('Invalid split')
        if type(q['answerable']) is not bool or bool(q['evidence'])!=q['answerable']:raise ValueError('Invalid answerability')
        if not q.get('scope_doc_ids') or not set(q['scope_doc_ids'])<=docs.keys():raise ValueError('Invalid retrieval scope')
        for e in q['evidence']:
            if e['doc_id'] not in q['scope_doc_ids']:raise ValueError('Evidence outside scope')
            text=docs[e['doc_id']]['text']
            if not (0<=e['start']<e['end']<=len(text)) or text[e['start']:e['end']]!=e['quote']:
                raise ValueError('Evidence span/quote mismatch')
    dev={d for q in questions if q['split']=='dev' for d in q['scope_doc_ids']}
    test={d for q in questions if q['split']=='test' for d in q['scope_doc_ids']}
    if dev & test:raise ValueError('Document leakage between dev and test')


def run(documents,questions,tokenizer,sizes=(128,256,512),ks=(1,3,5),budget=1024,split='dev',overlap=0,method='bm25',encoder=None):
    validate(documents,questions)
    if method not in ('bm25','vector'):raise ValueError('Unknown retrieval method')
    if method=='vector' and encoder is None:
        from retrieval.vector_search import TextEncoder
        encoder=TextEncoder()
    selected=[q for q in questions if q['split']==split]
    if not selected:raise ValueError('No questions for selected split')
    if any(k<1 for k in ks) or budget<1:raise ValueError('Invalid K or budget')
    verified=all(q.get('review_status')=='human_verified' and q.get('reviewer','').strip() for q in selected)
    report={'benchmark_status':'human_reviewed' if verified else 'DRAFT_NOT_GOLDEN',
            'split':split,'retriever':method,'tokenizer':MODEL_ID,'revision':MODEL_REVISION,
            'questions_sha256':hashlib.sha256(json.dumps(questions,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            'overlap_tokens':overlap,'token_budget':budget,'question_count':len(selected),
            'corpus_sha256':hashlib.sha256(json.dumps(documents,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            'warnings':['NDCG evidence grades are automatic span-based proxies, not human relevance judgments.',
                        'No-answer questions are excluded from recall/NDCG means; nonempty retrieval is not an answerability decision.'],
            'document_lengths':{d['doc_id']:len(tokenizer(d['text'],add_special_tokens=False,truncation=False)['input_ids']) for d in documents},
            'configurations':[]}
    for size in sizes:
        chunks=[c for d in documents for c in chunk_document(d,tokenizer,size,overlap)]
        records=[]
        vectors=None
        if method=='vector':
            import numpy as np
            # Reject silent model truncation, including special tokens.
            limit=encoder.model.max_seq_length
            actual=encoder.model.tokenizer([c['text'] for c in chunks],truncation=False)['input_ids']
            if any(len(ids)>limit for ids in actual):
                raise ValueError(f'Chunk exceeds encoder limit {limit} including special tokens; reduce size')
            from retrieval.vector_search import normalized
            vectors=normalized(encoder.encode_documents([c['text'] for c in chunks]),len(chunks))
        for q in selected:
            pool=[c for c in chunks if c['doc_id'] in q['scope_doc_ids']]
            start=perf_counter()
            if method=='bm25':
                index=Strategy([{'title':c['text'],'category':'','brand':''} for c in pool])
                scores=index.score_text(q['question'])
                eligible=[i for i in scores if scores[i]>0]
            else:
                from retrieval.vector_search import QUERY_INSTRUCTION
                if len(encoder.model.tokenizer(QUERY_INSTRUCTION+q['question'],truncation=False)['input_ids'])>limit:
                    raise ValueError('Query exceeds encoder limit')
                query_vector=normalized(encoder.encode_query(q['question']),1)[0]
                positions=[i for i,c in enumerate(chunks) if c['doc_id'] in q['scope_doc_ids']]
                scores=dict(enumerate((vectors[positions] @ query_vector).tolist()))
                eligible=list(scores)
            order=sorted(eligible,key=lambda i:(-scores[i],pool[i]['chunk_id']))
            ranked=[pool[i] for i in order];elapsed=(perf_counter()-start)*1000
            grades={c['chunk_id']:evidence_grade(c,q['evidence']) for c in pool}
            manual=q.get('chunk_grades',{}).get(str(size))
            if manual is not None:
                if not set(c['chunk_id'] for c in pool)<=manual.keys() or any(type(g) is not int or g not in (0,1,2,3) for g in manual.values()):
                    raise ValueError('Manual qrels must grade all scoped chunks with 0..3')
            row={'question_id':q['question_id'],'answerable':q['answerable'],'search_ms':elapsed,'metrics':{},
                 'retrieved':[dict(c,score=float(scores[i])) for c,i in zip(ranked,order)][:max(ks)]}
            for k in ks:
                top=ranked[:k]
                row['metrics'][str(k)]={'evidence_recall':evidence_recall(q['evidence'],top),
                    'ndcg_human':ndcg([manual[c['chunk_id']] for c in top],[manual[c['chunk_id']] for c in pool],k) if manual is not None else None,
                    'ndcg_span_proxy':ndcg([grades[c['chunk_id']] for c in top],list(grades.values()),k),
                    'context_tokens':sum(c['tokens'] for c in top)}
            budget_chunks=[];used=0
            for c in ranked:
                if used+c['tokens']>budget:break
                budget_chunks.append(c);used+=c['tokens']
            row['budget_evidence_recall']=evidence_recall(q['evidence'],budget_chunks)
            row['budget_context_tokens']=used
            records.append(row)
        summary={}
        for k in ks:
            summary[str(k)]={}
            for metric in ('evidence_recall','ndcg_human','ndcg_span_proxy','context_tokens'):
                vals=[r['metrics'][str(k)][metric] for r in records if r['answerable'] and r['metrics'][str(k)][metric] is not None]
                summary[str(k)][metric]=mean(vals) if vals else None
        vals=[r['budget_evidence_recall'] for r in records if r['budget_evidence_recall'] is not None]
        report['configurations'].append({'size':size,'chunk_count':len(chunks),'metrics':summary,
            'budget_evidence_recall':mean(vals) if vals else None,'records':records})
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--documents',type=Path,required=True);p.add_argument('--questions',type=Path,required=True)
    p.add_argument('--sizes',type=int,nargs='+',default=[128,256,512]);p.add_argument('--ks',type=int,nargs='+',default=[1,3,5])
    p.add_argument('--method',choices=['bm25','vector'],default='bm25')
    p.add_argument('--overlap',type=int,default=0);p.add_argument('--budget',type=int,default=1024)
    p.add_argument('--split',choices=['dev','test'],default='dev');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    def read(path):return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    report=run(read(a.documents),read(a.questions),load_tokenizer(),a.sizes,a.ks,a.budget,a.split,a.overlap,a.method)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('configurations','document_lengths')},ensure_ascii=False))
if __name__=='__main__':main()
