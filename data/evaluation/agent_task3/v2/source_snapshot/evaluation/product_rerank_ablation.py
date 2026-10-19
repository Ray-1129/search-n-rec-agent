"""Paired rerank ablation at frozen size192; old test is diagnostic, not new holdout."""
import json,math,time,copy
from pathlib import Path
from statistics import mean
from evaluation.product_golden import BASE,validate,sha,evidence_metrics
from evaluation.product_rag_e2e import execute,dump,choose_sources
from evaluation.chunk_experiment import ndcg
from ranking.reranker import get_reranker,MODEL_ID,REVISION

OUT=BASE/'e2e_rerank_192'
def load(p):return json.loads(p.read_text(encoding='utf-8'))

def rank_record(r,scorer):
 c=r['candidates'];start=time.perf_counter()
 scores=scorer.score_texts(r['question'],[x['text'] for x in c],strict=True)
 if len(scores)!=len(c) or any(not math.isfinite(float(x)) for x in scores):raise ValueError('Invalid scores')
 result=copy.deepcopy(r)
 result['rerank_ms']=(time.perf_counter()-start)*1000
 result['ranked_candidates']=[dict(c[i],rerank_score=float(scores[i])) for i in sorted(range(len(c)),key=lambda i:(-float(scores[i]),i))]
 result['sources']=choose_sources(result)
 return result

def build():
 _,qs,m=validate(BASE,True);by={q['question_id']:q for q in qs}
 OUT.mkdir(exist_ok=True)
 baseline=BASE/'e2e_no_rerank'
 source_paths={'dev':BASE/'dev_sizes.json','test':baseline/'test_retrieval.json'}
 config={'size':192,'rerank':True,'model':MODEL_ID,'revision':REVISION,'test_status':'previously_used_paired_diagnostic','questions_sha256':sha((BASE/'questions.golden.jsonl').read_bytes()),'source_reports':{s:sha(p.read_bytes()) for s,p in source_paths.items()},'selection_unchanged':True}
 if (OUT/'protocol.json').exists():assert load(OUT/'protocol.json')==config
 else:dump(OUT/'protocol.json',config)
 scorer=None
 for split,p in source_paths.items():
  dest=OUT/f'{split}_retrieval.json'
  if dest.exists():continue
  report=load(p);assert not report['rerank'] and report['questions_sha256']==config['questions_sha256'] and report['corpus_sha256']==m['documents_sha256']
  if scorer is None:
   start=time.perf_counter();scorer=get_reranker();dump(OUT/'model_load.json',{'cold_load_ms':(time.perf_counter()-start)*1000})
  rs=[]
  for r in report['records']:
   if r['size']!=192:continue
   rr=rank_record(r,scorer);rr['metrics']=evidence_metrics(by[r['question_id']],rr['sources']);rs.append(rr)
  report.update(rerank=True,reranker_revision=REVISION,records=rs,summaries=[],evaluation_purpose='paired_rerank_diagnostic')
  dump(dest,report)
  print('reranked',split,len(rs),flush=True)
 for split in ['dev','test']:
  previous=load(baseline/split/'settings.json')
  from retrieval.llm import LLMRecall
  from evaluation.product_rag_e2e import PROMPT,JUDGE_PROMPT
  assert previous['model']==LLMRecall().model and previous['prompt_sha256']==sha(PROMPT.encode()) and previous['judge_prompt_sha256']==sha(JUDGE_PROMPT.encode())
  execute(BASE,OUT/f'{split}_retrieval.json',OUT/split,stage='judge',allow_rerank=True)
 report_results()

def report_results():
 _,qs,_=validate(BASE,True);by={q['question_id']:q for q in qs};base=BASE/'e2e_no_rerank'
 labels=[json.loads(s) for s in (base/'ndcg_auto/qrels.auto.jsonl').read_text(encoding='utf-8').splitlines()]
 labels={(x['split'],x['question_id'],x['chunk_id']):x for x in labels if x['size']==192}
 summary=[];pairs=[]
 lines=['# 开启Rerank后的商品RAG配对评估','','固定chunk size=192；同一60题、同一候选池、同一BGE与LLM、同一提示词；最多4块且正文≤1024 BGE token。Reranker为BAAI/bge-reranker-base。自动评分待人工复核。',
 '原来的18道测试题已经使用，本轮称为原测试题配对诊断，不是新的独立测试。没有改动冻结选型和生产默认值。','','## 结果对比','|集合|Rerank|证据Recall@4|完整证据命中率|自动NDCG@4|回答通过|正确拒答|误拒答|平均生成秒|平均重排秒|平均API输入token|','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 pct=lambda x:'未评分' if x is None else f'{x*100:.2f}%'
 all_changed=[]
 for split in ['dev','test']:
  original_report=load(BASE/'dev_sizes.json' if split=='dev' else base/'test_retrieval.json')
  reranked_report=load(OUT/f'{split}_retrieval.json')
  orig={r['question_id']:r for r in original_report['records'] if r['size']==192}
  newer={r['question_id']:r for r in reranked_report['records']}
  old_answers={r['question_id']:r for r in load(base/split/'results.json') if r['size']==192}
  new_answers={r['question_id']:r for r in load(OUT/split/'results.json')}
  for qid,r in newer.items():
   assert r['candidates']==orig[qid]['candidates'] and r['pool']==orig[qid]['pool']
   assert set(c['chunk_id'] for c in r['ranked_candidates'])==set(c['chunk_id'] for c in r['candidates'])
  for flag,report,answers,directory in [(False,orig,old_answers,base/split),(True,newer,new_answers,OUT/split)]:
   s=next(x for x in load(directory/'summary.json') if x['size']==192)
   scores=[]
   for qid,r in report.items():
    pool={c['chunk_id']:labels[(split,qid,c['chunk_id'])]['automatic_grade'] for c in r['pool']}
    assert all(labels[(split,qid,c['chunk_id'])]['text']==c['text'] for c in r['pool'])
    score=None if by[qid]['answerability']=='absent' else ndcg([pool[c['chunk_id']] for c in choose_sources(r)],list(pool.values()),4)
    if score is not None:scores.append(score)
    pairs.append(dict(split=split,question_id=qid,rerank=flag,ndcg_auto=score,answer=answers[qid]['answer'],automatic_grade=answers[qid].get('automatic_grade'),sources=answers[qid]['sources'],retrieval_metrics=answers[qid]['retrieval_metrics']))
   s=dict(s,split=split,rerank=flag,ndcg_auto=mean(scores),ndcg_n=len(scores),mean_rerank_ms=mean(r.get('rerank_ms',0) for r in report.values()) if flag else 0)
   summary.append(s)
   lines.append(f"|{split}|{flag}|{pct(s['evidence_recall'])}|{pct(s['complete_evidence'])}|{s['ndcg_auto']:.4f}|{s['automatic_pass_n']}/{s['n']}（{pct(s['automatic_pass_rate'])}）|{pct(s['correct_abstention_rate'])}|{pct(s['false_abstention_rate'])}|{s['mean_generation_ms']/1000:.2f}|{s['mean_rerank_ms']/1000:.3f}|{s['generation_prompt_tokens_mean']:.1f}|")
  for qid,a in new_answers.items():
   old=old_answers[qid]
   if old.get('automatic_grade',{}).get('correct_complete')!=a.get('automatic_grade',{}).get('correct_complete'):
    all_changed.append((split,qid,old,a))
 dump(OUT/'comparison.json',summary);dump(OUT/'paired_results.json',pairs)
 lines+=['','## 逐题胜负变化']
 for split,qid,old,new in all_changed:
  lines += [f"### {split} / {qid}：{by[qid]['question']}",f"参考答案：{by[qid]['reference_answer']}"]
  for name,r in [('关闭',old),('开启',new)]:
   answer='；'.join(c['text'] for c in r['answer']['claims']) if r['answer'] and r['answer']['claims'] else '空拒答或技术错误'
   lines += [f"- {name}：自动判定{r.get('automatic_grade',{}).get('correct_complete')}；{answer}",f"  理由：{r.get('automatic_grade',{}).get('reason',r.get('judge_error'))}"]
 lines += ['','## 方法与Discussion','NDCG复用上一轮同一问题、同一chunk的自动相关性标签；没有因为新排序重新评分，避免把评分变化当成重排收益。所有候选完整保留，只改变排序和进入上下文的块。',
 '证据Recall衡量前4块是否覆盖Golden原文证据，Rerank可以提高截断到Top4后的覆盖，却不会增加候选池本来不存在的证据。无原文证据题不计证据指标和NDCG均值，仍计入回答/拒答指标。',
 '评价依据是自动评分，不是人工验收。生成器与答案评分器使用同一模型，存在共同偏差；单次生成与服务端非确定性意味着逐题变化不能全部归因于Rerank。',
 '原基线回答复用历史运行，rerank回答本轮新生成；因此这不是同时随机化A/B实验。温度、提示词、模型名保持一致，但不能排除服务端变化；耗时也受机器/网络影响。',
 '重排耗时单列，不包含模型冷加载；生成耗时包含API网络开销。这里是离线组件耗时，不是线上接口P95。cold_load_ms保存在model_load.json。',
 '原测试题已见，本轮只做配对诊断；不能拿它继续调参后声称独立泛化提升。生产默认值未改、没有推送GitHub。',
 '逐题数据在paired_results.json，原始回答与评分在dev/records和test/records；所有human_review_status保持pending。']
 (OUT/'report.md').write_text('\n\n'.join(lines).replace('|\n\n|','|\n|'),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':build()
