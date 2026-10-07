# 作业2：丰富商品知识库与证据Rerank

## 实际完成

全部20,000条模拟商品均生成六类资料：商品详细说明、FAQ、用户评价、使用说明、材质说明、常见问题与排查；另设独立的模拟价格资料。使用确定性模板生成，未调用LLM批量造数据；可重复构建。奶锅、奶瓶、奶瓶清洗剂有专门场景模板，其余品类使用通用模拟流程。

数据明确标记 synthetic=true、source_type=deterministic_synthetic、generation_version。评价是虚构评论，没有真实买家或订单。结构化材质、规格、涂层、价格来自既有CSV；没有正式依据的耐温、认证、医疗适用、设备兼容、用量、保修等不随意补成事实。官网FAQ实验库未混入具体商品，避免把通用问答误绑定到某个模拟型号。

本地SQLite知识库含160,000个分块，19,805份不同文本的512维BGE向量。相同文本只编码存储一次，但每个商品的chunk保留独立source_id；检索必须先按商品ID过滤。数据库覆盖检查确认全部商品有7类资料，向量无空缺。

## 完整链路

```text
商品CSV → 模拟资料生成 → 每类资料独立按256 token分块（不重叠）
        → BGE向量 → SQLite持久化文本、来源、偏移及向量
问题 + product_id → 限定该商品的知识片段
        → FAISS IndexFlatIP精确向量召回（默认最多20）
        → BGE Reranker交叉编码器对“问题+段落”评分
        → 最相关4块 → LLM生成带引用的回答
        → JSON结构、来源ID、引文子串校验 → 回答或证据不足
```

SQLite是持久化存储，FAISS在请求时对该商品的向量建立小型精确索引。没有部署独立向量数据库服务，也没有在全量商品上先检索再事后过滤。当前平均每商品8块，所以默认20是上限，实际返回8块；不得把它描述为实际召回20块或50块。

Rerank复用本地BAAI/bge-reranker-base，但新增直接对知识段落的评分接口，不把商品排序结果当作RAG证据排序。响应同时保留candidates（重排前）和sources（重排后），可对比retrieval_rank、retrieval_score、rerank_rank、rerank_score。两类分数尺度不同，不能直接相加或比较大小。真实模型运行通过不代表重排效果在所有问题上都更好，需要人工golden dataset再验证质量提升。

256是先前小型开发实验的优先候选，不是已经证明适用于新模拟知识库的最优值。文档较短时不会硬凑到256；详细说明可能跨两块。更改模板或分块大小后需重新构建；构建原子替换数据库，相同文本在模型版本一致时复用缓存向量。

## 如何现场演示

在D:\Agent开发的PowerShell中运行：

```powershell
.\.venv\Scripts\python.exe -m tools.prepare_product_knowledge
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

打开 http://127.0.0.1:8010/docs ，选择 **POST /rag/ask**，点击Try it out，输入：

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

先用 mode=extractive 可在不调用LLM的情况下查看候选、重排和来源。保持同一问题，改 rerank=false 可以对比纯向量Top4。默认true使用真实本地重排模型。无论是否重排，都只把最终sources交给LLM，candidates仅用于调试展示。

建议再问：
- SIM0004001：没有操作说明应该怎么办？
- SIM0017601：这个锅能用电磁炉吗？（应当证据不足，不能由不锈钢推断）
- SIM0017601：模拟价格是多少？

旧POST /product/ask默认basic/BM25仍保留；也可以显式传retrieval=enhanced。新POST /rag/ask默认并限定enhanced。长问题如超模型token上限会返回模型不可用提示，需要缩短；不会静默截断检索或证据重排输入。索引缺失或与商品文件/生成版本不一致时需重建，不能静默回退basic。

## 验证与边界

- 真实BGE、真实Reranker及当前已配置LLM的三条端到端验收通过：两条有依据的回答，一条设备兼容性问题拒答。
- 验收记录：本地data/rag/live_acceptance.json，llm_verified=true。
- 代码测试覆盖商品范围隔离、候选重排顺序、非法重排分数、只向LLM传最终证据、引用校验、接口校验与模型缺失等。
- JSON和引文校验只能确认结构和引用位置，不能数学证明整句话被证据支持；完整答案正确率仍需人工评估。
- 无真实客户评价，无真实品牌背书；当前是单商品学习问答，不是跨商品推荐或医疗建议系统。
- 大型可重建知识库和验收全文位于.gitignore排除的data/rag/；代码和本文可正常提交。此次没有自动推送GitHub。

```powershell
.\.venv\Scripts\python.exe -m tools.check_enriched_rag --live
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

离线本地模型需要现有requirements-embedding.txt及重排依赖；缺少模型时先运行既有tools.prepare_embeddings与tools.prepare_reranker。LLM沿用本地配置，不需要在聊天或源码中填写密钥。
