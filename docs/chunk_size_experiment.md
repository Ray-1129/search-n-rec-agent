# Chunk size 调优：第一轮基线

本实验尚未完成最终选型。资料来自飞利浦公开中文 PDF 说明书，原文保存在本地 data/chunk_experiment，未挂接模拟商品，未修改生产 RAG。原始 PDF 与含原文的报告不纳入 Git。

## 数据与设置

- 消毒器 SCF287/286/285/284：3886 个 BGE tokenizer token。
- 温奶器 SCF356：6373 token。
- 手动吸乳器 SCF330：4962 token。
- 18 道机器草拟题：12 道开发集、6 道保留测试集；开发集有 10 道可回答题、2 道无答案题。
- 消毒器与温奶器共同作为开发集检索库，吸乳器独立作为测试集。没有运行测试集。
- 分块按 BGE tokenizer 固定窗口，128/256/512 token，overlap=0；检索使用项目现有 BM25。这里只使用 tokenizer，没有运行 BGE 向量模型。
- 不按句子边界切分，当前用于隔离 size 的影响；之后可以单独比较按段落/句子切分及 overlap。

## 开发集初步结果（未经人工复核）

|size|证据 Recall@3|NDCG@3 自动跨度代理|Top3平均token|1024 token预算证据覆盖|
|---|---|---|---|---|
|128|1.00|0.9193|384|1.00|
|256|1.00|0.9693|768|1.00|
|512|1.00|0.9693|1536|0.90|

这里的 Recall 是原文标注证据的完整覆盖比例，可合并相邻块；不是传统“相关 chunk 数/全部相关 chunk 数”。不同 size 的 chunk 集合不同，原文跨度提供共同参照。

NDCG 自动代理使用跨度交集评分：全部证据完整覆盖=3、部分证据完整覆盖=2、仅部分交集=1、无交集=0。这不是人工相关性 NDCG，完整人工等级尚未提供，因此 ndcg_human=null。它可能偏好大块，不可单独用于选型。

固定预算按排名依次装入完整块，下一个块超预算则停止；不截断。无答案题不计入 Recall/NDCG 平均值，检索返回内容不代表能够正确回答。

## 当前结论与限制

简单短证据题的 Top3 指标已经饱和，不能据此宣布 256 或 512 最优。128 在当前预算下更节省上下文，但还需跨段、多条件、同义表述等题验证。资料只有一个品牌的三份说明书，代表性有限。原文相似或重复段落可能同样回答问题，人工应检查并补全有效证据；当前标注并非穷尽。

## 下一步

1. 打开 data/chunk_experiment/human_review.md 核对问题、证据充分性、是否存在其他正确段落。只在真实审核后填写 reviewer 和 human_verified。
2. 补充开发集困难题和多段证据题，并扩大不同型号/文档数量。保留测试集不参与 size 选择。
3. 为候选块人工标注0–3相关性，填入问题的 chunk_grades（size字符串 -> chunk_id -> 等级），工具要求覆盖该题检索库的所有块。
4. 保持 embedding 模型和其他配置不变，再增设向量检索实验。若使用 max_length=512 的 BGE，正文512 token还需考虑特殊token，不能默默截断；向量实验可用126/254/510，或显式限定有效正文长度。
5. 开发集比较后冻结配置，用独立测试集一次性评估，再决定是否更新生产 RAG；必要时另测最终回答准确性与引用支持率。

## 复现

在项目根目录运行：

```powershell
.\.venv\Scripts\python.exe -m evaluation.chunk_experiment --documents data/chunk_experiment/documents.jsonl --questions data/chunk_experiment/questions.draft.jsonl --sizes 128 256 512 --ks 1 3 5 --budget 1024 --split dev --output data/chunk_experiment/dev_bm25_draft.json
```

大小可自定义，例如64、128、256。原始资料来源、下载日期、PDF哈希及页码偏移保存在 documents.jsonl；报告保存语料哈希、模型tokenizer版本、检索结果和逐题指标。运行时超512长度提示来自整篇分词计数，本轮未将整篇文本送入 BGE 模型。
