# Week 2 Task 4：Rerank

## 实现

Hybrid Top 50 → BAAI/bge-reranker-base → Top 10。交叉编码器同时编码查询和商品文本；输入包含标题、品类、品牌、价格、属性与描述。最大 512 tokens，较长文本截断；CPU、batch size=4、eval 与 inference_mode。使用原始 logit 降序排序，分数不是概率，也不能与 BM25/RRF 分数直接比较。同分保留召回顺序。

固定模型版本 2cfc18c9415c912f9d8155881c133215df768a70；请求期间仅加载本地模型，不自动下载、不调用收费 API。模型缓存复用。模型来源：https://huggingface.co/BAAI/bge-reranker-base

## 准备与启动

```powershell
cd D:\Agent开发
.\.venv\Scripts\python.exe -m tools.prepare_reranker
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

模型文件较大，保存在 models/reranker，被 Git 忽略。其他机器先安装 requirements-embedding.txt 再下载。缺模型返回 503，不会以原排名冒充重排。

打开 http://127.0.0.1:8010/docs，调用 POST /search/rerank：

```json
{"query":"宝宝辅食奶锅","top_k":10,"filtered":false}
```

默认严格比较同一次 Hybrid Top 50 候选：hybrid_results 为原排名 Top 10，reranked_results 为这 50 条重排后的 Top 10。包含 recall_rank、recall_score、rerank_rank、rerank_score、overlap_count 与 latency_ms。原商品不修改、不新增候选；不足 50 条则用实际候选数，不补齐。

启用 Week 2 Task 1–3 管道：

```json
{"query":"100元以内的无涂层不锈钢奶锅","mode":"rules","filtered":true,"top_k":10}
```

此时比较的是相同的“多查询 Hybrid + Filter”候选；过滤后最多取 50 条，再重排。配置 LLM 后可用 mode=llm。默认 filtered=false 不调用需求理解，mode 无实际作用。

## 对比和验收

```powershell
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -m tools.check_rerank
```

真实验收将三个课上查询及一个硬过滤查询保存到 data/search/rerank_acceptance.json。对比原 Top 10、重排 Top 10、商品排名变化、耗时与重合数量。首次耗时包含模型冷启动，不能直接当成稳定请求时延。

排名改变或重合率低不代表效果更好；正式证明提升需要独立人工相关性标注并计算 NDCG@10/MRR 等指标。本次不虚构质量提升。默认不启用硬过滤时，重排模型不能保证预算或否定条件；应使用 filtered=true。完整搜索已有 [真实 LLM 七阶段记录](../data/search/week2_pipeline_live_acceptance.json)。Task 5 Product RAG 已通过增强路径真实 LLM 验收，见 [Product RAG 说明](week2_product_rag.md)。完整展示步骤见 [验收指南](week2_acceptance.md)。

## 文件

ranking/reranker.py：模型推理与稳定排序。
ranking/service.py：同候选池对比。
backend/rerank.py：接口。
tools/prepare_reranker.py：模型下载。
tools/check_rerank.py：真实验收。
tests/test_rerank.py：排序、候选边界、缺模型、空结果等回归测试。

## 验证记录

Task 4 初次验收时 119 项自动化测试通过；2026-10-07 全项目 169 项通过。已下载固定版本模型并完成 4 个真实本地查询验收，记录位于 data/search/rerank_acceptance.json。三个不带硬过滤的查询均为 50 → 10；启用过滤的第四个查询返回商品也全部满足价格≤100、无涂层、不锈钢。

| 查询 | Top 10 重合数 | 重排耗时（毫秒） |
| --- | ---: | ---: |
| 宝宝辅食奶锅 | 0 | 3841 |
| 100元左右的小奶锅 | 1 | 3266 |
| 不要涂层的不锈钢锅 | 2 | 3440 |

本机 CPU 实测，首次调用含模型加载。重合数仅说明排序变化，不表示质量提升。
