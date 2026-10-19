"""Build a Chinese report from persisted, real no-rerank experiment records."""
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from evaluation.product_golden import BASE, validate, sha
from evaluation.product_rag_e2e import dump


def main():
    root = Path(__file__).resolve().parents[1]
    experiment = BASE / 'e2e_no_rerank'
    docs, questions, _ = validate(BASE, True)
    by = {q['question_id']: q for q in questions}
    load = lambda p: json.loads(p.read_text(encoding='utf-8'))
    dev = load(experiment / 'dev' / 'results.json')
    summaries = load(experiment / 'dev' / 'summary.json')
    test = load(experiment / 'test' / 'results.json')
    ts = load(experiment / 'test' / 'summary.json')[0]
    freeze = load(BASE / 'selection.freeze.json')
    chosen = freeze['sizes'][0]
    settings = load(experiment / 'dev' / 'settings.json')
    pct = lambda x: '未评估' if x is None else f'{100*x:.2f}%'
    def table(ss):
        lines = ['|size|题数|证据Recall@4|完整证据命中|自动正确完整|正确拒答|可答题误拒答|自动引用支持|',
                 '|---|---:|---:|---:|---:|---:|---:|---:|']
        for s in ss:
            lines.append(f"|{s['size']}|{s['n']}|{pct(s['evidence_recall'])}|{pct(s['complete_evidence'])}|{s['automatic_pass_n']}/{s['n']}（{pct(s['automatic_pass_rate'])}）|{pct(s['correct_abstention_rate'])}（n={s['abstention_n']}）|{pct(s['false_abstention_rate'])}（n={s['answerable_n']}）|{pct(s['automatic_citation_support_rate'])}（主张n={s['citation_claim_n']}）|")
        return lines
    chosen_dev = next(s for s in summaries if s['size'] == chosen)
    lines = [
        '# 商品 RAG Chunk Size 端到端实验报告与 Discussion',
        '', '**实验日期：2026-10-04。全程关闭 Rerank。最终回答采用自动逐项评分，全部待人工复核。**',
        '', '## 1. 结论先读',
        f"本轮在已由用户审核的60题 Golden 上评估完整的“检索→上下文→LLM回答”链路。开发集42题分别测试128、192、256、384、510，共210组；依据预先记录的选择规则，自动候选为 **{chosen}**，开发集自动正确完整率 **{chosen_dev['automatic_pass_n']}/42（{pct(chosen_dev['automatic_pass_rate'])}）**。冻结后只在18道保留题上运行这一个配置，自动正确完整率 **{ts['automatic_pass_n']}/18（{pct(ts['automatic_pass_rate'])}）**。",
        '这是小型模拟商品知识库上的初步结论，不是人工最终验收，也不能证明该大小适合所有电商RAG。未修改生产默认配置、未加入本轮Rerank、未推送GitHub。',
        '', '## 2. 到底评估了什么',
        '```mermaid\nflowchart LR\n Q[问题与已知商品ID] --> V[BGE向量检索]\n D[冻结商品原文] --> C[不同大小分块]\n C --> V\n V --> S[最多4块且正文不超过1024 BGE token]\n S --> L[固定DeepSeek与提示词]\n L --> A[带逐条引用的回答]\n A --> J[与Golden要点和原文自动核对]\n```',
        'Golden答案和完整原文只交给评分器，生成回答的模型只看到问题与实际检索出的证据。生产服务没有变动，本轮离线工具复用了生产PROMPT、回答Schema和引用校验逻辑。检索采用归一化BGE向量的精确点积排序，复用冻结开发集检索结果；不是重新测量HTTP接口吞吐量，也不是调用FAISS服务做性能压测。',
        '**检索范围限定为该商品的7份资料**，与商品详情页问答场景一致；没有评估“从2万件商品中识别用户指的是哪件商品”的跨商品搜索能力。',
        '', '## 3. 数据集、来源与划分',
        '20件模拟商品、140份未分块原文、60题；14件商品/42题开发集，6件商品/18题测试集。涵盖奶锅、奶瓶、清洗剂、奶粉、纸尿裤、湿巾。题型为单项事实24、多条件跨段12、信息不足12、错误前提6、模拟评价理解6。',
        '原文分为detail、FAQ、reviews、usage、material、troubleshooting、price。全部为模拟学习资料，不是淘宝抓取或真实品牌承诺。证据标在原文字符跨度上，组内等价出处任一满足，多个必需组全部满足才算完整。',
        '已审核的是题目、参考答案与证据。**生成答案、自动评分结论尚未经过用户或老师人工审核。** 本轮不把旧的官网FAQ题目混进来。',
        '原文有大量重复模板：140份文档中80种不同正文，31个重复正文组。商品划分避免同一商品跨集合，但不能消除公共模板泄漏，因此测试不是严格独立的真实业务泛化证明。',
        '', '## 4. 控制变量与执行方法',
        '|项目|本轮设置|\n|---|---|',
        '|Embedding|BAAI/bge-small-zh-v1.5，512维，固定revision 7999e1d3359715c523056ef9478215996d62a620|',
        '|分块单位|BGE tokenizer token；每份原文单独切分，不跨文档拼块|',
        '|大小/重叠|128、192、256、384、510；overlap=0|',
        '|为何510|模型最大512长度，预留特殊token；避免把512正文token静默截断|',
        '|候选与上下文|候选最多20；按相似度取最多4个完整块，正文累计≤1024；下一块超限就停止，不跳过、不裁剪|',
        '|Rerank|关闭；没有对候选重新排序|',
        f"|生成模型|{settings['model']}；temperature=0；max_tokens=1800；thinking关闭|",
        '|输出|GroundedAnswer JSON；每条事实带原文引用；严格校验引用ID和逐字摘录|',
        '|自动评分器|同一配置的DeepSeek，固定独立评分提示词；temperature=0；max_tokens=3000；不提供size或排名标签|',
        '|并发|最多4个评测任务；单次生成，不做多次采样选优|',
        '最大正文预算相同不等于实际上下文长度相同。1024使用BGE计数，**不包含问题、JSON包装和系统提示词，也不等于DeepSeek的token计数**。实际API prompt/completion token另行记录。',
        '模型即使temperature=0也可能存在服务端非确定性，因此单次微小差异不能直接归因于chunk大小。技术失败不会被静默替换成成功回答。',
        '', '## 5. 指标怎样理解',
        '- **证据Recall@4**：每题找回的必要证据组占比，再对有证据题平均；允许多块联合覆盖。不是相关chunk个数定义的标准Recall。',
        '- **完整证据命中率**：每题全部必要证据是否都找齐。资料完全未提及的无证据题不进入这两项分母；明确说明未知的题可以有证据。',
        '- **自动正确完整率**：必答点齐全、行为正确、无禁止推断、所有已输出事实有支持，才整题通过。任一漏点算未通过。',
        '- **正确拒答率**：应拒答题中正确返回insufficient_evidence的比例。当前接口拒答没有解释正文，因此只评价拒答行为，不评价解释质量。',
        '- **误拒答率**：应回答或纠正前提的题中返回insufficient_evidence的比例；技术错误另外报告，不混成拒答。',
        '- **自动引用支持率**：评分器判为被引用资料支持的主张数/被评主张数。分母是主张，不是问题；空拒答不计入，不能用高引用率替代答案完整率。',
        '- **人工NDCG@4**：未进行人工chunk等级标注，本轮保持null，不将自动跨度评级冒充人工NDCG。',
        '- **成本与耗时**：API真实返回prompt/completion/total token，生成调用墙钟耗时；评分成本单列。不是完整API端到端负载测试，包含网络且受并发影响。',
        '', '## 6. 开发集结果（用于选配置）',
    ]
    lines += table(summaries)
    lines += ['', '证据指标分母为39道有标注证据的开发题；3道完全未提及题不进入证据Recall分母，但全部42题都进入回答评估。',
              '', '|size|平均正文BGE token|平均API输入token|平均API输出token|平均生成秒|生成/评分错误|',
              '|---|---:|---:|---:|---:|---|']
    for s in summaries:
        lines.append(f"|{s['size']}|{s['mean_context_bge_tokens']:.1f}|{s['generation_prompt_tokens_mean']:.1f}|{s['generation_completion_tokens_mean']:.1f}|{s['mean_generation_ms']/1000:.2f}|{s['generation_errors']}/{s['judge_errors']}|")
    lines += ['', '### 按题型看自动通过数', '|题型|128|192|256|384|510|', '|---|---:|---:|---:|---:|---:|']
    for typ in sorted({q['question_type'] for q in questions}):
        vals = []
        for size in [128,192,256,384,510]:
            rs = [r for r in dev if r['size']==size and by[r['question_id']]['question_type']==typ]
            vals.append(f"{sum(r['automatic_grade']['correct_complete'] for r in rs)}/{len(rs)}")
        lines.append('|'+typ+'|'+'|'.join(vals)+'|')
    baseline = {r['question_id']:r for r in dev if r['size']==128}
    shortlisted = {r['question_id']:r for r in dev if r['size']==chosen}
    improved = [qid for qid in baseline if not baseline[qid]['automatic_grade']['correct_complete'] and shortlisted[qid]['automatic_grade']['correct_complete']]
    regressed = [qid for qid in baseline if baseline[qid]['automatic_grade']['correct_complete'] and not shortlisted[qid]['automatic_grade']['correct_complete']]
    lines += ['', f"与128逐题配对：候选{chosen}改善{len(improved)}题（{', '.join(improved) or '无'}），退步{len(regressed)}题（{', '.join(regressed) or '无'}）。这是自动评分差异，尚不是人工确认的显著提升。",
              '', '## 7. 选择规则与保留测试',
              '在开发生成前写入settings.json的规则：自动正确完整率优先→正确拒答率→较低误拒答率→较低平均API输入token→较小size。NDCG与测试结果都不参与选型。',
              f"选择{chosen}后写入selection.freeze.json，记录开发结果哈希、模型与提示词哈希；随后只运行该配置的18题保留集。该选择明确标为automatic_provisional_not_human_acceptance。",
              '相较原先人工评分后冻结的流程，本轮按用户授权改为自动初选、自动保留测试；人工验收仍待完成。保留题已经使用，后续不能反复拿这18题选参数并继续称作未见测试。']
    lines += table([ts])
    lines += [f"测试证据分母：{ts['evidence_recall_n']}；平均生成{ts['mean_generation_ms']/1000:.2f}秒；平均API输入{ts['generation_prompt_tokens_mean']:.1f} token；生成错误{ts['generation_errors']}，评分错误{ts['judge_errors']}。",
              '开发与测试题的难度、品类及题型占比不同，不能只比较两个百分比就判断过拟合或改进。',
              '', '## 8. 具体案例：哪些地方变好，哪些没有解决']
    for qid in ['PG01-1','PG06-2','PG11-2','PG12-3','PG10-3']:
        q = by[qid]
        lines += ['', f"### {qid}：{q['question']}", f"参考：{q['reference_answer']}"]
        for size in sorted({128, chosen}):
            r = next(x for x in dev if x['size']==size and x['question_id']==qid)
            ans = '；'.join(c['text'] for c in r['answer']['claims']) if r['answer'] and r['answer']['claims'] else 'insufficient_evidence（空拒答）'
            lines += [f"- size={size}，证据覆盖{pct(r['retrieval_metrics']['evidence_recall'])}，自动判定{'通过' if r['automatic_grade']['correct_complete'] else '未通过'}。回答：{ans}",
                      f"  评分理由：{r['automatic_grade']['reason']}"]
    full_but_wrong = [r for r in dev if r['size']==chosen and r['retrieval_metrics']['complete_evidence']==1 and not r['automatic_grade']['correct_complete']]
    lines += ['', '### 保留测试中的失败案例']
    for r in test:
        if not r['automatic_grade']['correct_complete']:
            lines += [f"- **{r['question_id']}**：{r['question']}；证据覆盖{pct(r['retrieval_metrics']['evidence_recall'])}。自动评分理由：{r['automatic_grade']['reason']}"]
    lines += ['', f"候选{chosen}中，证据完整但回答未通过的题有{len(full_but_wrong)}道：{', '.join(r['question_id'] for r in full_but_wrong)}。这说明检索指标不能替代最终答案指标。",
              '', '## 9. Discussion',
              '### 9.1 为什么128容易漏答，但不能说小块永远不好？',
              '较短块可能把关键句拆成前后两块；固定Top4下，一半句子被选中，后一半未被选中，导致必答点丢失。例如模拟评价的“尤其是清洁和收纳步骤”。但本轮此前的预算模式中128证据覆盖较高；如果允许多取块，用满预算，结论可能变化。本轮是Top4与预算双上限，不是只按预算检索。',
              '### 9.2 为什么384与510不值得据此作强比较？',
              '开发商品原文最长仅297个BGE正文token。384和510都不会再切开这些文档，两组的42题检索正文完全相同。它们是不同参数标签，却基本不是不同的分块处理。若两次独立LLM生成/自动打分出现差异，应优先视作非确定性或评分波动，不能解释为510的长上下文优势。',
              '### 9.3 为什么有依据还会答错？',
              '生产提示词要求不能完整回答就返回空拒答。复合问题、属性JSON、错误前提纠正与这一保守策略可能发生冲突：即使已有证据，模型仍选择空拒答；也可能只答到一部分。chunk调优不能单独解决输出策略和理解问题。后续应单独比较“允许部分回答并明确未知项”和“纠正前提后说明边界”的提示词/Schema，不能在本轮中途修改提示词后混报成绩。',
              '### 9.4 高引用支持率是否说明RAG很好？',
              '不一定。模型只输出少量安全事实、对难题拒答，也会得到很高的引用支持率。必须同时看整题通过、漏点、误拒答和输出覆盖。逐字引用检查只证明摘录存在，不证明它语义上支持主张。',
              '### 9.5 自动评分的可信度与局限',
              '生成器和评分器来自同一模型系列，有自我偏好与共同盲点；虽然评分时隐藏size，也不能保证绝对客观。评分器对“明确标为模拟”的措辞可能判断不一致。所有逐题理由都保存，自动分数不是人工黄金标签；优先复核失败案例、配置间胜负变化和错误前提题。未计算人工NDCG，也没有宣称人工答案正确率。',
              '### 9.6 实验规模与可推广性',
              '单题在42题中约占2.38个百分点，在18题中约占5.56个百分点；重复题型和模板进一步降低有效独立样本量。本轮每个配置每题只生成一次，没有重复运行统计显著性，不能把几题差异泛化成普遍规律。商品ID预先已知、真实长说明书不足，也限制了结论。',
              '### 9.7 不加Rerank得到了什么结论？',
              f"获得了无Rerank的端到端基线，以及候选{chosen}的初步表现。它不能说明Rerank是否有收益；后续若要比较，应冻结size、候选池、LLM与预算，只改Rerank开关。本轮没有使用之前开启Rerank的100%证据覆盖结果充当本次成绩。",
              '', '## 10. 下一步建议',
              f"1. 将{chosen}视为本轮待复核候选，先核对逐题答案与自动评分；不要仅凭自动分数改生产。",
              '2. 优先复核多条件、纠正前提、证据齐全却拒答的题，解决提示词与回答Schema的行为边界。',
              '3. 新增真实且授权可用的长资料与独立人工问题，再做不同size及预算的实验；当前384/510无法充分区分。',
              '4. 如果继续开发，另建新的保留测试集，避免对已经使用的18题反复调参。',
              '5. 人工NDCG作为检索排序诊断补充，最终取舍仍需看正确完整、拒答与成本。',
              '', '## 11. 审核与复现资料',
              '- `data/evaluation/product_rag_golden/e2e_no_rerank/dev/results.json`：210组开发回答及自动逐项评分。',
              '- `data/evaluation/product_rag_golden/e2e_no_rerank/test/results.json`：18组一次性保留测试。',
              '- `e2e_no_rerank/answers_review.md`：隐藏size的逐题人工复核清单；目前全部待审核。',
              '- `e2e_no_rerank/review_private_map.json`：盲审ID到配置映射，应与审核清单分开。',
              '- `e2e_no_rerank/dev/settings.json` 与 `selection.freeze.json`：模型、提示词哈希、选择规则与冻结记录。',
              '- `evaluation/product_rag_e2e.py`：生成、自动评分、约束校验、汇总及自动初选工具；不会改写人工审核标签。',
              '原始run目录支持断点续跑，不自动重试已经保存的失败记录，不覆盖原始答案。重新实验应使用新的输出目录；不能删除test.started.json来假装再次得到未见测试。',
              '', '## 12. 用量汇总',
    ]
    all_s = summaries+[ts]
    for stage, label in [('generation','回答生成'),('judge','自动评分')]:
        totals = {f:sum(s[f'{stage}_{f}_sum'] or 0 for s in all_s) for f in ['prompt_tokens','completion_tokens','total_tokens']}
        lines.append(f"- {label}：输入{totals['prompt_tokens']:,}，输出{totals['completion_tokens']:,}，合计{totals['total_tokens']:,} token。")
    lines.append('以上为API返回用量，未换算金额；缓存命中、供应商计费规则可能影响账单。评分用量属于评测成本，不是用户一次问答的生产成本。')
    target = root/'docs/product_rag_chunk_e2e_report.md'
    target.write_text('\n'.join(lines), encoding='utf-8')
    review = ['# RAG生成答案人工复核清单', '全部待人工复核。配置名称隐藏；自动评分是辅助意见，不代表已审核。']
    mappings = []
    ordered = sorted([(split,r) for split, rs in [('dev',dev),('test',test)] for r in rs],key=lambda x:sha(f"{x[0]}:{x[1]['size']}:{x[1]['question_id']}".encode()))
    for i,(split,r) in enumerate(ordered,1):
        aid=f'A{i:03d}'
        q=by[r['question_id']]
        mappings.append(dict(answer_id=aid,split=split,size=r['size'],question_id=r['question_id']))
        review += [f"## {aid} / {q['question_id']}",q['question'],f"参考答案：{q['reference_answer']}",f"必答点：{json.dumps(q['required_points'],ensure_ascii=False)}",f"禁止：{json.dumps(q['forbidden_claims'],ensure_ascii=False)}",'生成回答：\n```json\n'+json.dumps(r['answer'],ensure_ascii=False,indent=2)+'\n```','<details><summary>查看模型实际收到的证据</summary>']
        review += [f"**{s['source_id']}**\n\n{s['text']}" for s in r['sources']]
        review += ['</details>', '<details><summary>自动评分辅助意见（建议先独立判断）</summary>',json.dumps(r['automatic_grade'],ensure_ascii=False,indent=2),'</details>','人工正确完整：____；引用支持：____；修改意见：____；审核人/日期：____']
    (experiment/'answers_review.md').write_text('\n\n'.join(review),encoding='utf-8')
    dump(experiment/'review_private_map.json',mappings)
    print(target)


if __name__=='__main__':
    main()
