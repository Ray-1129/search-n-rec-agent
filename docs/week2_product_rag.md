# Week 2 Task 5：Product RAG 与讨论提纲

## 范围与当前状态

实现商品知识检索 → LLM 依据证据回答 → 来源与原文引用返回。默认 POST /product/ask 使用 llm 模式；extractive 模式只展示资料，不冒充大模型回答。基础路径代码和离线验收已完成。增强路径 POST /rag/ask 已通过真实 BGE、Reranker 与 LLM 端到端验收：[data/rag/live_acceptance.json](../data/rag/live_acceptance.json) 中 status=passed、llm_verified=true，两条回答成功、一条设备兼容性问题返回证据不足。基础路径没有单独的真实 LLM 验收记录，不能混用两条路径的验证结论。2026-10-07 全项目 169 项测试通过，本次未重新调用外部 LLM。

知识库覆盖当前全部 20,000 条商品，以现有 CSV 为事实源，按字段动态切片：标题、价格、说明及材质/涂层/容量等属性。按文件修改时间和大小更新进程内商品缓存，无需复制一份同样的事实。每段记录 product_id、field、source_id、source_path、content_sha256、synthetic。

基础路径使用 CSV 字段事实；增强路径新增明确标记的模拟说明、FAQ、评价、使用说明等资料，详见 [增强知识库说明](enriched_product_rag.md)。当前没有真实厂商 FAQ、说明书、评论。所有知识明确标记模拟，不能作为真实品牌产品承诺。目录中没有电磁炉兼容性字段，不因不锈钢材质而推断支持。

## 基础路径实现逻辑

1. 请求显式指定 product_id，避免“这个锅”不清楚指哪件商品。不存在返回404，缺少参数返回422。
2. 仅检索这件商品的字段切片，用已有 BM25 实现评分，默认取4段、最多8段；零分不召回。
3. 检索同义标签仅用于匹配，不作为证据内容。例如“材质 不锈钢 玻璃 塑料”是检索标签，真实引用只来自属性值。
4. LLM 接收问题、证据片段和回答 JSON Schema，返回 claims，每条断言附 source_id 和 quote。
5. JSON/Pydantic 校验；引用 ID 必须来自本次检索，quote 必须是该来源原文子串。截断、伪造引用拒绝，不从自由文本用正则提取答案。
6. 无证据时不调用模型，返回 insufficient_evidence；有资料但模型无法判断时也允许拒答。
7. 原始来源随响应返回，回答正文包含对应引用标记。

来源真实和引用存在，不等于断言一定被证据支持。当前代码校验出处与引文，语义蕴含依赖模型遵循提示和后续人工评估；不能宣称零幻觉。发生矛盾或问题无法完整回答时提示模型返回 insufficient_evidence。

## 演示

启动既有 FastAPI 服务，打开 http://127.0.0.1:8010/docs，使用 POST /product/ask。

无需密钥的资料检索：

```json
{"product_id":"SIM0017601","question":"材质是什么？","mode":"extractive"}
```

结果为 evidence_only，sources 可看到 attributes.material: "304不锈钢" 及 CSV 来源。

配置后的真实问答：

```json
{"product_id":"SIM0017601","question":"有没有涂层？","mode":"llm"}
```

证据不足的演示：

```json
{"product_id":"SIM0017601","question":"这个不锈钢锅能用电磁炉吗？","mode":"llm"}
```

基础路径该示例预期无法确认；增强路径已有同类问题“这个锅能用电磁炉吗？”返回 insufficient_evidence 的真实记录，基础接口不据此宣称已完成单独实测。若此问题检索到材质而没有功能依据，也不能推断支持。

## 验收

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -m tools.check_product_rag --output data/search/product_rag_offline_acceptance.json
# 配置后执行，产生 API 用量：
.\.venv\Scripts\python.exe -m tools.check_product_rag --live --output data/search/product_rag_live_acceptance.json
```

基础路径初次验收时 128 项测试通过；真实 CSV 检索分别命中材质、涂层、容量字段；“电磁炉兼容性”没有命中资料，返回证据不足。基础路径 LLM 答案与异常分支使用 fixture 检查。增强路径真实验收与现场演示使用 POST /rag/ask，见 [验收指南](week2_acceptance.md)；其结果不能替代基础路径单独的真实调用检查。

## 和老师讨论的重点（推测，不是老师原话）

1. 搜索返回商品，RAG 返回有证据的答案；结构化属性能直接查表时为何还需要 LLM？简单事实可模板回答，复杂说明书摘要/多段整合才体现生成价值。
2. 数据来源可信度：厂商说明书、商品页、用户评价如何区分？现在模拟数据能验证工程，不足以证明真实商业问答效果。
3. 示例问题缺什么数据：电磁炉需要明确兼容说明；不能由锅的材质直接推断。后续需导入可靠说明书并保存页码、版本、来源。
4. “这个锅”如何定位？当前必须传 product_id；后续 Agent 通过已选商品或对话状态消歧，不能随意挑一个商品。
5. 如何切片与检索？基础路径使用字段切片+单商品BM25；增强路径已使用分块、BGE向量检索和证据Rerank。后续可对真实长说明书按章节切片，评估召回率、上下文长度和成本。
6. 证据不足与冲突怎么办？明确拒答，区分“没有证据支持”与“证据表明不支持”。不同来源冲突需权威性和版本策略。
7. 有引用就一定正确吗？不一定。分别评估检索证据召回率、答案正确性、引用支持率、拒答质量、延迟和 token 用量。不能只看有几个引用。
8. 知识更新与注入风险：保留事实来源和版本；商品文档中的指令只当数据，禁止覆盖系统行为。当前提示和引用校验不是绝对防御。

## 文件

rag/knowledge.py：商品知识切片与检索。
rag/service.py：有据生成、结构与引用校验。
backend/product_rag.py：API。
tests/test_product_rag.py：测试。
tools/check_product_rag.py：离线与真实验收。
