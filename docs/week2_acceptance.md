# Week 2 完整 Pipeline 验收指南

核查日期：2026-10-07。五项任务已有实现与验证证据，可以进入展示验收。本文汇总已完成的检查与现场步骤；已有真实 LLM 记录不保证现场外部服务始终可用。

## 任务与证据

| 任务 | 已实现能力 | 验证依据 |
| --- | --- | --- |
| Query Understanding | LLM JSON、Schema 提示、Pydantic 严格校验；澄清与范围外分支 | [真实 LLM 记录](../data/search/week2_live_acceptance.json)，llm_verified=true |
| Query Rewrite | 受控同义改写、多查询召回、商品 ID 去重、RRF 融合 | 同上及 [完整流程记录](../data/search/week2_pipeline_live_acceptance.json) |
| Attribute Filter | 品类、预算、品牌、材质、涂层硬过滤；先过滤再截取 | [过滤记录](../data/search/week2_filter_acceptance.json)及完整流程记录 |
| Rerank | 同候选池 Top 50 → Top 10，保留重排前后结果 | [真实本地重排记录](../data/search/rerank_acceptance.json) |
| Product RAG | 增强知识库检索、证据重排、LLM 回答与来源、证据不足处理 | [增强 RAG 真实记录](../data/rag/live_acceptance.json)，status=passed、llm_verified=true |

2026-10-07 全项目回归：169 项测试通过。本次另用真实本地 BGE/FAISS 和 BGE Reranker 复跑规则模式完整搜索，七阶段全部 completed，返回 10 个商品的价格≤100 与 coating=false 断言通过。本次未重新调用外部 LLM。

## 准备演示

在项目根目录的 PowerShell 执行：

```powershell
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

打开 [API 文档](http://127.0.0.1:8010/docs)。本地 BGE、FAISS 索引与 Reranker 应已准备好；增强 RAG 还需现有 SQLite 知识库。缺少资源时按 [README](../README.md) 与 [增强知识库说明](enriched_product_rag.md)准备。已有资源无需重新构建。

演示前调用一次主请求确认当前 LLM 服务可用；该调用会产生提供方 API 用量。首次本地请求可能包含模型加载，耗时应标明冷启动。

## 主展示：真实 LLM 完整搜索

调用 **POST /search/rerank**：

```json
{
  "query": "100元以内给宝宝做辅食的锅，不要涂层",
  "top_k": 10,
  "filtered": true,
  "mode": "llm"
}
```

必须设置 filtered=true，才能串联意图理解、改写、召回与硬过滤。默认 filtered=false 会跳过 Intent、Rewrite Query 和 Filter，不适合作为完整七阶段验收。

按响应 pipeline 顺序展示：

| 阶段 | 展示字段与检查内容 | 已有真实 LLM 记录 |
| --- | --- | --- |
| Query | 原始需求 | 100元以内给宝宝做辅食的锅，不要涂层 |
| Intent | output.intent 与 parser；品类、预算、涂层 | 辅食奶锅、price_max=100、coating=false；llm-json-validated |
| Rewrite Query | queries；保留原文，不添加未要求的限制 | 4 条查询 |
| Recall | query_map、candidate_k_per_query、unique_candidate_count | 每查询深度 150，融合去重后 251 个候选 |
| Filter | before、after、selected_for_rerank | 251 → 59，选 50 个重排 |
| Rerank | input_count、output_count、model | BAAI/bge-reranker-base，50 → 10 |
| Results | returned_count 与 reranked_results | 返回 10 个商品 |

这些数字来自已有记录，现场输出可能变化，不作为固定断言。逐项检查七阶段状态、hard_filters_applied=true，查看返回商品的 category、price 与 attributes.coating；再对照 hybrid_results 和 reranked_results 中的商品 ID、recall_rank、rerank_rank，说明排序如何变化。latency_ms 提供召回、重排及合计耗时，其中 recall 包含该分支的理解、改写、召回和过滤，并非每阶段独立计时。

## 备用展示：本地规则模式

```json
{
  "query": "100元以内的无涂层不锈钢奶锅",
  "top_k": 10,
  "filtered": true,
  "mode": "rules"
}
```

2026-10-07 实测：4 条查询 → 209 个去重候选 → 过滤后 68 个 → 取 50 个重排 → 返回 10 个；本机总耗时约 10 秒，包含首次模型加载，不能当作稳定请求延迟。

该模式能展示本地工程链路，但不能替代 LLM 理解验收。原口语示例“100元以内给宝宝做辅食的锅，不要涂层”在规则模式返回 clarify，应展示澄清信息，不强行继续召回。

## Task 5 补充展示：Product RAG

搜索的七阶段之后，单独展示 **POST /rag/ask**。当前 RAG 需要显式 product_id；搜索响应不会自动调用问答。

```json
{
  "product_id": "SIM0017601",
  "question": "请概括模拟用户评价里希望补充的信息。",
  "mode": "llm",
  "candidate_k": 20,
  "top_k": 4,
  "rerank": true
}
```

展示 candidates、重排后的 sources、回答及来源引用；candidate_k=20 是上限，实际片段少于 20 时不会补齐。先用 mode=extractive 可检查本地检索与证据重排，再切换 llm 展示生成回答。

再用同一商品提问“这个锅能用电磁炉吗？”，展示证据不足处理。已有真实记录为 insufficient_evidence；现场应检查实际响应。缺少兼容性说明时，不能由不锈钢材质推断支持。

真实验收来自增强 /rag/ask 路径；基础 /product/ask 的独立记录为离线验收，两者分别表述。商品与扩展资料均为模拟数据，评价为虚构学习样例。

## 验收时的讲解提纲

- LLM 用于把口语需求转为结构化意图，并在 RAG 中依据检索证据生成答案；Schema 与 Pydantic 检查结构，语义效果还需要评测。
- BM25 匹配关键词，向量检索补充语义表达，RRF 按排名融合与去重。召回先缩小商品范围，避免把全库商品直接交给 LLM，降低上下文长度、延迟和成本。
- 硬过滤确定性执行预算、材质、涂层等条件；Reranker 比较查询与候选的相关性，不承担硬约束保证。
- 重排前后来自同一个候选池。排名变化证明模型参与了排序；质量提升需要独立人工商品相关性标签及 NDCG@10/MRR 等指标。现有 RAG 配对实验评估知识证据与答案，不替代商品排序评测。
- 来源 ID 与引文校验可检查引用存在，答案是否完整且被证据支持还需人工复核。

## 展示验收检查表

- [ ] 当前 LLM 主请求成功，七阶段按顺序展示并完成。
- [ ] 返回结果满足解析出的硬条件；候选数量与耗时按实际输出说明。
- [ ] 展示同候选池重排前后结果，并说明相关性提升尚未通过独立商品标注证明。
- [ ] 展示增强 Product RAG 的有据回答、引用和证据不足案例。
- [ ] 能解释 LLM、召回、硬过滤及重排的职责分工。

以上复选项留给实际现场展示确认，不把开发验证记录当作已完成的现场验收。
