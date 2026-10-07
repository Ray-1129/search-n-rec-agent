# 商品RAG Golden Dataset：审核与调优流程

## 当前审核更新

2026-10-04：60道标准题已人工确认并发布questions.golden.jsonl。按用户后续授权，本轮先采用自动逐项评分，完成无Rerank的五种chunk size端到端对比与一次性18题保留测试；生成答案评分仍待人工复核，候选块人工NDCG未评估。详见 [实验报告与Discussion](product_rag_chunk_e2e_report.md)。自动初选192，开发34/42、测试14/18；selection.freeze.json明确标为自动初选，不是人工验收。以下初始交付状态和原人工冻结流程作为历史/后续规范保留，不代表测试集仍未使用。

## 初始交付状态

已构建60题草稿，来自现有20件商品，每件3题、7份完整知识文档，共140份原文。原文已逐份核对，与现有RAG知识数据库中对应片段拼接一致。冻结完整商品CSV压缩副本、生成器代码副本、选中商品、原文和哈希。没有新增商品知识，没有运行真实模型调优或保留测试集。

首批12题位于 data/evaluation/product_rag_golden/review_batch1.md，覆盖五类题型，供先确认标准；其余48题已准备为预备草稿，不能跳过首批反馈直接视为定稿。机器数据为 questions.draft.jsonl；正式 questions.golden.jsonl 尚未生成，审核人数与已审核题数均为0。

组成：单项事实24、多证据12、应拒答12、错误前提6、评价理解6。按商品划分42道开发题与18道测试题，同一商品及其关联改写不跨集合。优先奶锅、奶瓶、清洗剂，同时包含奶粉、纸尿裤、湿巾。通过品牌及非颜色规格组合去重选择，价格保留原值。

目前140份原文只有80份完全不同文本，存在31组完全重复文本；另有近似模板重复。不同商品ID不等于独立语料。这是模拟项目内的诊断评估，不是行业效果证明。

## 你怎样审核

先打开 review_batch1.md，逐题检查：问题是否合理、参考答案是否正确、必答点是否完整、禁止推断是否合理、原文证据是否足够。可以在聊天中按题号回复修订意见，例如“PG01-1答案正确；PG01-3应补充……”。未发现证据的题必须查看该商品全部七份原文，不能只看检索结果判断无答案。

确认后再审核剩余题目。只有真人实际审核过的题，才在 questions.draft.jsonl 对应 review 中填 status=approved、reviewer、reviewed_at（实际日期）、notes。自动生成脚本从不填写真人身份或通过状态。修改答案、证据时，证据quote必须精确对应冻结原文的[start,end)字符区间；若原文错误，需要新数据版本，不能悄悄修掉冻结原文。

多段证据结构：evidence_groups中每一组都必须满足；每组alternatives任意一个出处完整覆盖即可。多个检索块可联合覆盖一个出处，重复块不重复计分。明确记载“不知道”的题有支持拒答的证据；原文完全没提到的题answerability=absent，没有证据组，不进入证据覆盖平均值。

## 发布和分块实验

所有命令在项目根目录运行。以下工作应在人工审核后执行，目前仅实现工具，没有提前运行。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden validate
.\.venv\Scripts\python.exe -m tools.product_golden publish
.\.venv\Scripts\python.exe -m tools.product_golden retrieve --sizes 128 192 256 384 510 --output data/evaluation/product_rag_golden/dev_sizes.json
```

publish要求60题全部人工确认，正式文件及哈希锁定后不可静默更改。retrieve默认拒绝草稿；显式--allow-draft仅供开发自检，报告会标DRAFT_NOT_GOLDEN，不能用于正式验收，也不能运行测试集。

固定BGE及版本、无重叠，商品内精确向量检索；默认无Rerank，取Top4，另测1024 token正文预算。预算在相同最多20个召回候选中按顺序装完整块，下一块超预算则停止。记录实际候选数，不足20不补齐。输入含特殊token超模型限制时失败，不静默截断。耗时分别记录查询编码及向量召回、重排；建库编码不计入查询耗时。

报告JSON保留各题候选、最终证据、所有可标注块；同名Markdown显示汇总和未找齐证据的题目。按证据组计算Recall@4与完整命中率，有证据的明确拒答题也计入；另报告有效分母。没有人工等级时NDCG为空，绝不标成自动代理NDCG。

## 入围配置、Rerank及人工NDCG

初筛按开发集完整证据命中率、证据Recall、固定预算覆盖依次比较，同分选上下文更短/size更小的两组；这是进入后续评估的候选，不是直接决定生产参数。

对入围的两种大小，分别运行无Rerank和有Rerank。同一大小两次召回候选池相同，Rerank只调整顺序。以下192/256只是命令示例，不预先指定实验赢家。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden retrieve --sizes 192 256 --output data/evaluation/product_rag_golden/dev_shortlist.json
.\.venv\Scripts\python.exe -m tools.product_golden retrieve --sizes 192 256 --rerank --output data/evaluation/product_rag_golden/dev_rerank.json
.\.venv\Scripts\python.exe -m tools.product_golden qrels --report data/evaluation/product_rag_golden/dev_shortlist.json --output data/evaluation/product_rag_golden/qrels.review.jsonl
```

人工对每题所属商品在入围size下的所有块打分：3=直接且充分支持所问核心信息；2=有用但仅部分支持；1=相关背景，无法直接作答；0=无关。对多段题不要求单块包含完整答案才有用，不能机械地按字符覆盖评分。grade默认为null，同时填写review身份和日期。所有块均须判断，未判断不等于0。相同size的等级可复用于Rerank开关对比。全0导致理想DCG为0时NDCG为空，不伪造为1。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden score-qrels --report data/evaluation/product_rag_golden/dev_rerank.json --qrels data/evaluation/product_rag_golden/qrels.review.jsonl --output data/evaluation/product_rag_golden/dev_rerank_graded.json
```

此命令只重算已有结果的指标，不重新检索；测试集标注后也用它，不需要重跑保留测试集。

## LLM答案盲审

仅对最多两种入围size生成答案，保持当前LLM模型、温度0、提示词和输出上限1800相同。以下命令会调用已配置API并产生费用。分别对无Rerank/有Rerank报告执行，使用不同输出目录，不覆盖已有记录。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden answers --report data/evaluation/product_rag_golden/dev_shortlist.json --output-dir data/evaluation/product_rag_golden/answers_baseline
.\.venv\Scripts\python.exe -m tools.product_golden answers --report data/evaluation/product_rag_golden/dev_rerank.json --output-dir data/evaluation/product_rag_golden/answers_rerank
```

answers.blind.jsonl隐藏size、排序分数和模型配置，引用改为E1等中性编号；private_map.jsonl仅供评估程序配回配置，不给盲审者看。逐题结合参考答案标correct_complete（所有必答点正确完整且无禁止推断）、citations_supported（回答全部事实性陈述是否被所引证据支持）；注明review。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden judge-summary --directory data/evaluation/product_rag_golden/answers_rerank
```

输出答案通过率、回答级引用支持率、应拒答题正确拒答率、可回答题误拒答率、API/校验错误数和延迟。错误不得因为无有效答案而从分母消失。此处引用支持率是“含引用回答中，所有陈述都获支持的比例”，不是逐条引用平均。接口自带JSON/引用子串校验不等于语义正确，仍需人工。

## 冻结配置和保留测试

最终优先比较人工答案正确完整率和拒答表现，再看证据覆盖、上下文token与延迟；若提升不明确就记录持平或退步，不为完成作业宣布提升。小样本不宣称统计显著。选定一套配置后冻结，要求全开发集有人工qrels和42份人工答案审核。

```powershell
.\.venv\Scripts\python.exe -m tools.product_golden freeze --size 256 --rerank --dev-report data/evaluation/product_rag_golden/dev_rerank_graded.json --answer-reviews data/evaluation/product_rag_golden/answers_rerank
.\.venv\Scripts\python.exe -m tools.product_golden retrieve --split test --sizes 256 --rerank --output data/evaluation/product_rag_golden/test_once.json
```

测试配置必须与freeze一致，启动时创建一次性审计标记，不允许反复用测试结果改参数。若运行故障，保留审计文件与原因，不通过删除标记假装第一次运行；需要明确记录新的评估版本后再重试。测试输出可继续导出qrels、人工评分和生成答案，不能重新检索刷分。

本轮没有发布正式golden文件、没有调用LLM批量评测、没有修改生产参数或API、没有推送GitHub。下一步是先完成12题审核。
