# Week 1：BM25、文本 Hybrid Search 与统一 Search API

## 完成范围

- Task 3：独立 search_by_keyword(query, top_k)，复用现有 BM25 索引。
- Task 5：hybrid_search(query, top_k)，合并 BM25 和 BGE 文本向量结果，去重后 RRF 融合。
- Task 6：POST /search，默认 hybrid，可选择 bm25 或 vector。
- 现有 /recall 保留原来的画像双塔、策略和可选 LLM；新文本 Hybrid 不使用双塔或 LLM。
- 本轮完成接口和实现验证，尚不等于培养计划的完整三查询现场 Demo 与原理问答验收。

## 使用

已安装 requirements-embedding.txt 并构建模型索引的本机，直接启动：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

在 http://127.0.0.1:8000/docs 中调用 POST /search：

```json
{"query": "适合宝宝做辅食的奶锅", "top_k": 10}
```

method 默认 hybrid。比较单路时：

```json
{"query": "宝宝辅食奶锅", "top_k": 10, "method": "bm25"}
```

```json
{"query": "宝宝辅食奶锅", "top_k": 10, "method": "vector"}
```

Python 入口：

```python
from retrieval.keyword_search import search_by_keyword
from retrieval.hybrid_search import hybrid_search

keyword_results = search_by_keyword("宝宝辅食奶锅", 10)
hybrid_results = hybrid_search("宝宝辅食奶锅", 10)
```

新电脑仅使用 BM25 时安装基础 requirements.txt 即可；vector/hybrid 还需安装 requirements-embedding.txt 并运行 python -m tools.prepare_embeddings。没有索引或模型时 hybrid 返回 503，不会静默退化成 BM25 却仍宣称是融合检索。

## BM25 实现

商品索引文本为品类重复 3 次、品牌重复 2 次，再加标题，复用 retrieval/strategy.py。

- Tokenization：英文转小写；英文和数字使用正则分词；连续中文切成相邻二字片段，单字片段保留；移除模拟型号文本。
- TF：某个词在商品索引文本中出现的次数。
- DF：包含某个词的商品数。
- IDF：log(1 + (N - DF + 0.5) / (DF + 0.5))，较少出现的词权重更大。
- 单个查询词贡献：IDF × TF × 2.2 / (TF + 1.2 × (0.25 + 0.75 × 商品词数 / 平均词数))。
- 查询词去重，各词贡献相加；按分数降序、商品 ID 升序返回 Top K。
- 无匹配词返回空列表，不用零分商品补齐。

score_text(query) 支持直接原始查询；原来的 scores(parsed) 仍使用解析器的正向 keywords，再调用同一打分实现。因此新接口不依赖意图解析，原 /recall 排除词不会因此被重新当作正向词。

当前 BM25 未把完整 description 和 attributes 纳入索引；现有标题包含部分规格。中文二字片段不等价于成熟语言分词器，是可解释的基础版本。

## BM25+BGE 融合

两路各召回 candidate_k=min(1000,max(50,3*top_k))，再做候选合并。比最终 K 多取一些候选，能让在两路排名中等的商品也有机会因共同命中获得更高融合排名。

RRF：score(product)=各路 1/(60+rank) 之和，rank 从 1 开始。同一商品按 product_id 去重，同一路重复项不重复加分。

不直接相加 BM25 分数和余弦相似度。融合响应保留 sources、route_scores 和 route_ranks，说明该商品来自哪里；最终 score 的类型为 rrf，不能解释为相关概率。并列按商品 ID 排序。

加载时核对 BM25 和 Vector 商品数据指纹，防止拼接两个不同目录快照。查询进程缓存索引，数据或模型变化后仍需重建 BGE 索引并重启服务。

## 返回结构与边界

- query、method、requested_k、returned_count、score_type、results、warnings。
- results 含商品字段、score、sources、route_scores、route_ranks。
- hybrid 额外返回 fusion，说明 RRF 常量及每路候选深度。
- vector/hybrid 返回模型名；bm25 不加载 BGE。
- query：1–2000 字符，拒绝全空白；top_k：1–1000 的整数，拒绝布尔值和字符串数字。
- 参数错误返回 422；模型、索引或目录不可用返回 503。
- 候选不足只返回实际数量，不制造结果。

这是基础文本检索，不进行预算或否定条件硬过滤，也不会因为没有识别到商品就拒绝查询。对“不要涂层”等表达，BM25 可能仍匹配“涂层”，向量也只提供语义相似结果；需要硬约束时使用现有 /recall，其 hybrid 仍是另一条流程。后续可以设计统一过滤与多路文本召回，但本次不修改已完成的规则解析器。

## 验证

```powershell
$env:OMP_NUM_THREADS = "4"
$env:OPENBLAS_NUM_THREADS = "1"
$env:HF_HUB_OFFLINE = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_search --output data/search/acceptance.json
```

91 项自动化测试覆盖原模块，以及 BM25 公式、独立检索、并列排序、RRF 去重与原始分数、不同商品快照拒绝合并、API 分派、缺失模型和参数边界。

check_search 使用完整本地商品库和真实 BGE 模型，通过 ASGI 调用统一 /search，检查一个商品查询下三种模式的 HTTP 状态、Top 10、去重、分数及首条品类。它不联网、不调用 DeepSeek；耗时包含各路首次懒加载，不能直接用来比较稳态性能。该报告不代替完整 Week 1 三查询比较与相关性评测。
