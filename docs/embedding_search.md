# Week 1 / Task 4：文本 Embedding Search

本任务提供独立的文本语义检索：`vector_search(query, top_k)` 与 `POST /search/vector`。现有双塔使用品类、品牌和价格特征；这里使用中文预训练文本模型编码商品文档与自然语言查询。两者是不同的召回方式。

## 安装与构建

基础项目继续使用 requirements.txt；本任务额外安装：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-embedding.txt
$env:OMP_NUM_THREADS = "4"
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m tools.prepare_embeddings --batch-size 32
```

首次构建会从 Hugging Face 下载模型到 models/embedding/cache，并编码 CSV 全部 20,000 条商品。此过程在 CPU 本地运行，无需 API Key。模型缓存和索引已加入 Git 忽略，其他机器需自行执行构建；构建用时取决于网络和 CPU。

模型为 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)，固定 revision 为 `7999e1d3359715c523056ef9478215996d62a620`，输出 512 维向量。采用 [Sentence Transformers](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html) 加载，禁止远程代码执行。

文档按固定顺序包含标题、品类、品牌、属性 JSON、描述。属性键排序，以便重建一致。模型具有输入长度上限，超长文本由 tokenizer 截断，不能据此认为任意长描述被完整编码。查询加模型卡推荐的中文检索前缀，商品文档不加该前缀。

## 索引与一致性

商品和查询向量均做 L2 归一化，使用 [FAISS IndexFlatIP](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances) 内积检索，因此 score 为余弦相似度，分数不是概率，也不能与 BM25、双塔或 RRF 分数直接相加。

当前 20,000 条数据使用精确检索，无需近似索引训练。查询时检索整个索引，再按分数降序、商品 ID 升序取 Top K，使相同分数的边界排序可复现。大规模数据需要另行评估 ANN 和延迟。

models/embedding/products.npz 包含 FAISS 序列化字节与 JSON 元数据；使用 NumPy 容器是为了将索引和元数据一次原子替换，实际检索由 FAISS 执行。加载禁用 pickle，检查模型版本、文档格式版本、目录指纹、ID 顺序、维数和数量。

构建失败不会覆盖已有索引。修改 CSV 后需重建并重启服务；进程会缓存商品、模型和索引，不自动监控磁盘变更。API 加载只使用本地模型文件，不自动下载或构建；缺失依赖、模型、索引或目录版本不一致时返回 503 与操作提示。

## 使用

```python
from retrieval.vector_search import vector_search

results = vector_search("宝宝喝奶用的瓶子", top_k=10)
```

启动服务：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

在 /docs 使用 POST /search/vector：

```json
{"query": "给宝宝煮辅食的小锅", "top_k": 10}
```

输出包括 query、requested_k、returned_count、score_type=cosine、model、results 和 warnings。每条结果为商品字段及 score。top_k 必须为 1–1000 的整数，空白查询、过长查询和非法参数返回 422；候选少于 top_k 时只返回实际数量。

本接口是 Week 1 的纯语义召回，不经过现有规则意图解析器，也不强制预算或否定属性条件。这样可以检索规则解析器不认识的语义表达，但无关查询仍可能返回最近邻商品，分数不代表全部条件满足。需要现有硬过滤时继续使用 /recall；BM25 + 文本向量融合及统一 /search 已实现，详见 [基础文本搜索](search.md)。

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:HF_HUB_OFFLINE = "1"
.\.venv\Scripts\python.exe -m tools.check_embeddings --output data/embedding/acceptance.json
```

自动化测试验证 FAISS 实际排序、归一化、ID 映射、确定性并列、过期/损坏索引、发布失败保留原索引、模型版本、查询前缀、参数与 ASGI 接口。测试使用小型固定向量，无需下载模型；未安装可选依赖时相关测试会明确跳过。

check_embeddings 使用本地真实 BGE 模型和全量商品库，对四条固定查询检查 Top 1 品类、返回数量、去重、分数范围及顺序，记录实际结果和耗时。四条冒烟用例不是人工标注检索评测集，不用于宣称 Recall、MRR 或 NDCG 提升。

## 本次验收记录

- 全部 76 项自动化测试通过，包含原有 61 项回归测试和新增 15 项测试。
- 全量 20,000 条商品已生成 512 维向量，FAISS 索引构建成功。
- 设置 HF_HUB_OFFLINE=1 后，四条真实模型查询验收通过；完整 Top 10 结果见 [验收报告](../data/embedding/acceptance.json)。
- 真实 ASGI 请求 POST /search/vector 返回 HTTP 200 和 10 条结果，“给宝宝煮辅食的小锅”的首条品类为“辅食奶锅”。
- 本机本次模型与索引加载约 4.07 秒，四次检索分别约 28.75、15.79、16.02、15.85 毫秒（4 个 OpenMP 线程）。这些是单次本地观察，不是吞吐量或线上延迟承诺。
- 本路已接入 BM25+BGE 文本 Hybrid Search（POST /search）；现有 /recall 的 hybrid 仍为原双塔、BM25 和可选 LLM 组合。
