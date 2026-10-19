"""Frozen product evidence, review gates and chunk-independent golden metrics."""
import collections,gzip,hashlib,json
from pathlib import Path
from retrieval.catalog import ROOT,PRODUCTS,load_products
from rag.enrichment import documents,VERSION
from evaluation.chunk_experiment import covered,ndcg
BASE=ROOT/'data/evaluation/product_rag_golden'
VERSION_ID='product-rag-golden-v1'

def sha(value):return hashlib.sha256(value).hexdigest()
def read(path):return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]
def write(path,rows):Path(path).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
def review():return {'status':'pending','reviewer':'','reviewed_at':'','notes':''}
def approved(r):return r.get('status')=='approved' and bool(r.get('reviewer','').strip()) and bool(r.get('reviewed_at','').strip())

def build(base=BASE):
    base=Path(base)
    if base.exists() and any(base.iterdir()):raise ValueError('Dataset exists; never overwrite frozen data/reviews')
    base.mkdir(parents=True,exist_ok=True)
    products=load_products();selected=[]
    for cat,n in [('辅食奶锅',5),('奶瓶',5),('奶瓶清洗剂',4),('奶粉',2),('纸尿裤',2),('婴儿湿巾',2)]:
        candidates=sorted((p for p in products if p['category']==cat),key=lambda p:sha(p['product_id'].encode()))
        chosen=[];seen=set()
        for p in candidates:
            attrs={k:v for k,v in p['attributes'].items() if k not in ('model','synthetic','color')}
            signature=(p['brand'],json.dumps(attrs,sort_keys=True,ensure_ascii=False))
            if signature not in seen:chosen.append(p);seen.add(signature)
            if len(chosen)==n:break
        selected.extend(chosen)
    test={3,8,12,15,17,19};docs=[];questions=[]
    for i,p in enumerate(selected):
        pid=p['product_id'];split='test' if i in test else 'dev'
        pd=[]
        for d in documents(p):
            d=dict(d,doc_id=pid+':'+d['field'],source='frozen synthetic product knowledge',text_sha256=sha(d['text'].encode()),split=split)
            docs.append(d);pd.append(d)
        def evidence(quote):
            alternatives=[]
            quotes=[quote]
            if quote.startswith('"material": '):
                quotes.append('材质字段：'+str(p['attributes']['material'])+'。')
            for d in pd:
                for variant in quotes:
                    pos=0
                    while True:
                        at=d['text'].find(variant,pos)
                        if at<0:break
                        alternatives.append({'doc_id':d['doc_id'],'start':at,'end':at+len(variant),'quote':variant});pos=at+len(variant)
            if not alternatives:raise ValueError('Quote not found: '+quote)
            return {'alternatives':alternatives}
        attr=p['attributes'];key=next(k for k in ['material','capacity_ml','volume_ml','net_weight_g','size','pack_count'] if k in attr)
        labels={'material':'材质','capacity_ml':'容量（毫升）','volume_ml':'容量（毫升）','net_weight_g':'净重（克）','size':'尺寸','pack_count':'包装数量'}
        value=json.dumps(attr[key],ensure_ascii=False)
        first=dict(kind='single_fact',question=f"这件{p['category']}的{labels[key]}是什么？",expected_behavior='answer',answerability='supported',reference_answer=f'模拟资料中的{labels[key]}为{value}。',required_points=[f'{labels[key]}={value}'],evidence_groups=[evidence(json.dumps(key)+': '+value)])
        types=['single_fact', 'single_fact' if i<4 else 'multi_evidence' if i<16 else 'unanswerable', 'unanswerable' if i<8 else 'false_premise' if i<14 else 'review_interpretation']
        for j,kind in enumerate(types):
            common=dict(question_id=f'PG{i+1:02}-{j+1}',product_id=pid,category=p['category'],split=split,question_type=kind,dataset_version=VERSION_ID,review=review(),forbidden_claims=['不得当作真实品牌产品承诺','不得引用其他商品的事实'],related_group=pid,template_group=kind,scope_doc_ids=[d['doc_id'] for d in pd])
            if j==0:q=first
            elif kind=='single_fact':q=dict(question='这件商品在模拟数据里的价格是多少元？',expected_behavior='answer',answerability='supported',reference_answer=f'模拟价格为{p["price"]}元，不代表实时售价。',required_points=[str(p['price'])+'元','模拟价格'],evidence_groups=[evidence(f'模拟价格：{p["price"]}元人民币。')])
            elif kind=='multi_evidence':q=dict(question=f'这件商品的{labels[key]}是什么？模拟评价希望使用说明在哪些方面更详细？',expected_behavior='answer',answerability='supported',reference_answer=f'模拟{labels[key]}为{value}；模拟评价希望补充清洁和收纳步骤。',required_points=[f'{labels[key]}={value}','清洁和收纳步骤','说明评价为模拟'],evidence_groups=[evidence(json.dumps(key)+': '+value),evidence('我希望使用说明更详细，尤其是清洁和收纳步骤。')])
            elif kind=='unanswerable':
                explicit=(i%2==0)
                q=dict(question='买这一件会送什么赠品？' if explicit else '现在下单，明天可以送到杭州吗？',expected_behavior='abstain',answerability='explicit_unknown' if explicit else 'absent',reference_answer='资料未记载赠品，不能承诺。' if explicit else '没有配送时效信息，无法确认明天是否送达。',required_points=['明确无法确认','不编造具体承诺'],evidence_groups=[evidence('资料未记载赠品，不应自行承诺。')] if explicit else [])
            elif kind=='false_premise':q=dict(question='既然都有用户评价，是不是说明这些都是真实买家的购买反馈？',expected_behavior='correct_premise',answerability='supported',reference_answer='不是。这些评价是程序虚构，没有真实买家、订单或购买验证。',required_points=['否定真实买家前提','评价为程序虚构'],evidence_groups=[evidence('以上评论为程序虚构，无真实买家、订单、购买验证或统计意义；不能据此推断质量、销量或性能。')])
            else:q=dict(question='模拟评价提到了哪些改进意见？可以据此判断商品质量好吗？',expected_behavior='answer',answerability='supported',reference_answer='模拟评价希望规格容易查找，并补充清洁、收纳等使用步骤；不能据此认定质量好。',required_points=['规格容易查找','补充清洁和收纳说明','模拟评价不能证明质量'],evidence_groups=[evidence('我比较关注规格是否容易找到，希望购买前能清楚核对。'),evidence('我希望使用说明更详细，尤其是清洁和收纳步骤。'),evidence('不能据此推断质量、销量或性能。')])
            if kind=='false_premise' and i!=8:
                variants={
                    9:('这些配件肯定和其他型号都通用，对吧？','暂无该型号兼容性证据，需要补充说明书。','不能确认与其他型号通用，需要补充该型号说明书。'),
                    10:('它叫奶瓶清洗剂，所以一定能消毒，对吗？','不能因为名称含清洗剂就推断可用于所有材质或具有消毒作用。','不能由名称推断消毒作用，资料未证明此功能。'),
                    11:('这个价格就是今天实时成交价，对吧？','此为学习数据，不代表实时售价、优惠或库存。','不是，这是模拟价格，不能当作实时成交价。'),
                    12:('如果破损就一定可以免费退换，对吗？','退换条件尚未提供，不能承诺免费退换。','不能承诺免费退换，需要核实销售方政策。'),
                    13:('既然是清洗剂，所有材质都可以用，对吗？','不能因为名称含清洗剂就推断可用于所有材质或具有消毒作用。','不能推断适用所有材质，需要核实具体适用范围。')}
                question,quote,answer=variants[i]
                q=dict(question=question,expected_behavior='correct_premise',answerability='supported',reference_answer=answer,required_points=['纠正前提',answer],evidence_groups=[evidence(quote)])
            q.pop('kind',None)
            row=dict(common,**q)
            row['paraphrase_group']=pid+':'+kind
            row['question_template_hash']=sha(row['question'].replace(p['category'],'商品').encode())
            row['evidence_text_groups']=sorted({sha(e['quote'].encode()) for g in row['evidence_groups'] for e in g['alternatives']})
            questions.append(row)
    write(base/'documents.jsonl',docs);write(base/'products.jsonl',selected);write(base/'questions.draft.jsonl',questions)
    (base/'catalog.csv.gz').write_bytes(gzip.compress(PRODUCTS.read_bytes(),mtime=0))
    source=Path(__import__('rag.enrichment',fromlist=['x']).__file__).read_bytes();(base/'generator_snapshot.py.txt').write_bytes(source)
    calibration=[q['question_id'] for q in questions if q['question_id'].split('-')[0] in {'PG01','PG06','PG11','PG15'}]
    hashes=collections.Counter(d['text_sha256'] for d in docs)
    manifest={'version':VERSION_ID,'status':'draft_pending_human_review','generation_version':VERSION,'catalog_sha256':sha(PRODUCTS.read_bytes()),'generator_sha256':sha(source),'documents_sha256':sha((base/'documents.jsonl').read_bytes()),'initial_questions_sha256':sha((base/'questions.draft.jsonl').read_bytes()),'calibration_question_ids':calibration,'products':20,'questions':60,'split_counts':dict(collections.Counter(q['split'] for q in questions)),'type_counts':dict(collections.Counter(q['question_type'] for q in questions)),'duplicate_text_groups':sum(n>1 for n in hashes.values()),'distinct_document_texts':len(hashes),'limitations':['Shared synthetic templates cross products/splits; this is not an independent real-world benchmark.','Production answerer may abstain on partially answerable requests; combined questions here require all points.']}
    (base/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');render_review(base,questions,docs,calibration)
    return manifest

def render_review(base,qs,docs,calibration):
    by={d['doc_id']:d for d in docs}
    for filename,selected in [('review_batch1.md',[q for q in qs if q['question_id'] in calibration]),('review_all.md',qs)]:
        lines=['# 商品RAG人工审核清单','所有题目为草稿。请确认问题、参考答案、必答点和证据；标注审核人及日期。未审核不得发布golden版本。','阶段一只审核首批12题；其余题目为预备草稿，依据你的反馈再修订。']
        for q in selected:
            lines += [f"\n## {q['question_id']} / {q['split']} / {q['product_id']}",q['question'],f"预期：{q['expected_behavior']}；答案状态：{q['answerability']}",'参考答案：'+q['reference_answer'],'必答点：'+'；'.join(q['required_points']),'禁止：'+'；'.join(q['forbidden_claims'])]
            for i,g in enumerate(q['evidence_groups'],1):
                lines.append(f'证据组{i}（各组均需满足；组内任一出处即可）：')
                for e in g['alternatives']:lines.append(f"- {e['doc_id']} [{e['start']},{e['end']})：{e['quote']}")
            if not q['evidence_groups']:lines.append('无答案：须阅读该商品全部原文，确认并无配送等所问信息。')
            lines += ['<details><summary>展开该商品全部原文核对</summary>','']
            for did in q['scope_doc_ids']:lines += ['**'+did+'**',by[did]['text'],'']
            lines += ['</details>','审核：待审核；修改意见：________；审核人/日期：________']
        (base/filename).write_text('\n'.join(lines),encoding='utf-8')

def validate(base=BASE,formal=False):
    base=Path(base);m=json.loads((base/'manifest.json').read_text(encoding='utf-8'));docs=read(base/'documents.jsonl');qs=read(base/('questions.golden.jsonl' if formal else 'questions.draft.jsonl'));by={d['doc_id']:d for d in docs}
    if sha((base/'documents.jsonl').read_bytes())!=m['documents_sha256']:raise ValueError('Frozen corpus changed')
    if sha(gzip.decompress((base/'catalog.csv.gz').read_bytes()))!=m['catalog_sha256']:raise ValueError('Frozen catalog changed')
    if sha((base/'generator_snapshot.py.txt').read_bytes())!=m['generator_sha256']:raise ValueError('Generator snapshot changed')
    if formal:
        lock=json.loads((base/'golden.manifest.json').read_text(encoding='utf-8'))
        if sha((base/'questions.golden.jsonl').read_bytes())!=lock['questions_sha256']:raise ValueError('Published questions changed; create new version')
    if len(qs)!=60 or len({q['question_id'] for q in qs})!=60:raise ValueError('Expected 60 unique questions')
    if collections.Counter(q['split'] for q in qs)!=dict(dev=42,test=18):raise ValueError('Invalid splits')
    if collections.Counter(q['question_type'] for q in qs)!=dict(single_fact=24,multi_evidence=12,unanswerable=12,false_premise=6,review_interpretation=6):raise ValueError('Invalid type quotas')
    product_splits={};groups={}
    for q in qs:
        if q['dataset_version']!=VERSION_ID or q['expected_behavior'] not in ('answer','abstain','correct_premise') or q['answerability'] not in ('supported','explicit_unknown','absent'):raise ValueError('Invalid question labels')
        if (q['expected_behavior']=='abstain')!=(q['answerability'] in ('absent','explicit_unknown')):raise ValueError('Inconsistent answerability')
        if not q['question'].strip() or not q['reference_answer'].strip() or not q['required_points']:raise ValueError('Incomplete question')
        for key,bucket in [(q['product_id'],product_splits),(q['related_group'],groups)]:
            if key in bucket and bucket[key]!=q['split']:raise ValueError('Split leakage')
            bucket[key]=q['split']
        expected={d['doc_id'] for d in docs if d['product_id']==q['product_id']}
        if set(q['scope_doc_ids'])!=expected or not expected:raise ValueError('Wrong product scope')
        if q['answerability']=='absent' and q['evidence_groups']:raise ValueError('Absent answer cannot have gold evidence')
        if q['answerability']!='absent' and not q['evidence_groups']:raise ValueError('Missing evidence')
        for g in q['evidence_groups']:
            if not g['alternatives']:raise ValueError('Empty alternatives')
            for e in g['alternatives']:
                if e['doc_id'] not in expected:raise ValueError('Cross-product evidence')
                t=by[e['doc_id']]['text']
                if not 0<=e['start']<e['end']<=len(t) or t[e['start']:e['end']]!=e['quote']:raise ValueError('Bad evidence span')
        if formal and not approved(q['review']):raise ValueError('Human review required')
    if len(product_splits)!=20 or set(collections.Counter(q['product_id'] for q in qs).values())!={3}:raise ValueError('Expected 20 products, 3 questions each')
    return docs,qs,m

def evidence_metrics(q,chunks):
    if not q['evidence_groups']:return {'evidence_recall':None,'complete_evidence':None}
    hits=[any(covered(e,chunks) for e in g['alternatives']) for g in q['evidence_groups']]
    return {'evidence_recall':sum(hits)/len(hits),'complete_evidence':int(all(hits))}

def human_ndcg(q,ranked,pool,labels):
    if not labels:return None
    ids={c['chunk_id'] for c in pool}
    if set(labels)!=ids:raise ValueError('All scoped chunks must be judged; unjudged is not zero')
    if any(not approved(x['review']) or type(x['grade']) is not int or x['grade'] not in range(4) for x in labels.values()):raise ValueError('Invalid or unreviewed qrels')
    return ndcg([labels[c['chunk_id']]['grade'] for c in ranked], [x['grade'] for x in labels.values()],4)
