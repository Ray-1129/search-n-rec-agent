# Week 2 Task 1–2：需求理解与多查询改写

## 完成状态

截至 2026-10-07，代码、离线回归与真实 LLM 解析验收已完成。记录 [week2_live_acceptance.json](../data/search/week2_live_acceptance.json) 中 llm_verified=true，覆盖明确需求、范围外问题和缺少品类的澄清；[完整流程记录](../data/search/week2_pipeline_live_acceptance.json) 使用 llm-json-validated 解析。2026-10-07 全项目 169 项测试通过；本次未重跑外部 LLM。离线 fixture 只验证协议与逻辑，少量真实例子也不代表所有查询的语义效果。

Task 1：LLM JSON Output + JSON Schema 提示约束 + Pydantic 严格校验。Task 2：审核过的同义词模板生成多条查询，并逐条执行 BM25/Vector/Hybrid，按商品 ID 去重和 RRF 融合。

原 /query/understand、/search、/recall、/compare 保留。新的 Week 2 流程入口为 /query/analyze、/query/rewrite、/search/multi。

## 接口与演示

进入 D:\Agent开发，在 PowerShell 执行（若已有 8010 服务，请先 Ctrl+C 停止旧进程再启动）：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

打开 http://127.0.0.1:8010/docs，找到「Week 2 需求理解与改写」。

POST /query/analyze：

```json
{"query":"100元以内给宝宝做辅食的锅，不要涂层","mode":"llm"}
```

已有真实验收记录显示 intent.category=辅食奶锅、price_max=100、coating=false、scenario=给宝宝做辅食。场景文本和改写表达可能随模型输出变化，现场应检查条件含义及结构校验。

POST /query/rewrite：

```json
{"query":"宝宝辅食锅","mode":"llm"}
```

返回 analysis 和 queries。默认保留原文，然后生成宝宝奶锅、辅食奶锅、婴儿辅食锅等表达。最多五条，去重。若用户没有要求涂层、材质或品牌，不在模板中新增这些限制。

POST /search/multi：

```json
{"query":"宝宝辅食锅","mode":"llm","method":"hybrid","top_k":10}
```

无需密钥的本地演示使用 mode=rules；同一接口可将 method 改成 bm25（无需 BGE）或 vector。rules 只能理解已收录表达，不能代替 LLM 验收。完整流程备用示例使用“100元以内的无涂层不锈钢奶锅”；“100元以内给宝宝做辅食的锅，不要涂层”在当前规则模式返回 clarify。完整展示见 [验收指南](week2_acceptance.md)。

## 模式与异常

- llm（默认）：必须调用模型；配置缺失返回 503，调用失败或 JSON 校验失败返回 502，不暗中退回规则。
- rules：不联网，用原规则解析；有限词典可能识别不了口语表达。
- auto：尝试模型，失败后返回 rules-v1，并在 warnings 说明降级。
- clarify / out_of_scope 不执行改写与召回，返回空 queries/results，前端展示 intent.message。
- Schema 限定品类、字段类型、长度、非负有限预算、价格区间及正负条件冲突；未知字段拒绝。
- 当前 Week 2 schema 覆盖培养计划中的品类、预算、材质、涂层、场景与品牌排除项。精确容量、年龄、尺码等超出这个 schema 的硬条件要求澄清；不会假装这些条件已被支持。

## Structured Output 的准确含义

使用 DeepSeek 的 response_format={"type":"json_object"}，把 Intent.model_json_schema() 作为明确契约提供给模型，返回内容直接交给 Intent.model_validate_json()。不使用正则从模型自由文本或 Markdown 中捞字段，代码块、截断、类型不匹配或冲突输出均拒绝。

JSON mode 只约束 JSON 格式，不等于服务端严格约束每个 Schema 字段。字段约束由本地 Pydantic 验证；语义正确性仍需真实查询验收与人工标注。官方说明：https://api-docs.deepseek.com/guides/json_mode/

## 多查询融合实现

1. 一次需求理解，得到共享 intent。
2. 原文 + 审核过的品类别名生成查询；预算与排除条件保存在 intent 中。
3. 每条 query 调用同一检索方式，候选深度 max(50, 3*top_k)，最多 300。
4. method=hybrid 时，先在每条 query 内融合 BM25 和 Vector。
5. 再在 query 之间按 RRF 融合，分数为各查询中 1/(60+rank) 的累加，商品 ID 去重。
6. 输出 query_map、matched_queries、route_ranks，便于讲解来源。

这是两层排名融合，不把 BM25 原始分数与向量相似度直接相加。更多近义查询可能强化相似结果，需要后续用标注集评估；当前不宣称相对单查询效果提升。

/search/multi 返回的是候选召回，hard_filters_applied=false。Task 3 的硬过滤现已通过独立 /search/filtered 接口实现（见 week2_filter.md）；本 /search/multi 接口仍不执行过滤，Task 4 重排已通过 /search/rerank 实现（见 week2_rerank.md），返回商品不保证满足价格/材质等全部约束。既有 /recall 的过滤功能保持独立。

## 配置与验证

复用已有 RECALL_LLM_PROVIDER、RECALL_LLM_URL、RECALL_LLM_MODEL、RECALL_LLM_API_KEY。环境变量优先于 .env.local。不读取对话中的旧密钥。

配置新密钥（隐藏输入，写入被 Git 忽略的本地文件）：

```powershell
.\.venv\Scripts\python.exe -m tools.configure_deepseek
```

自动化回归与真实本地检索验证：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_week2 --method hybrid --output data/search/week2_offline_acceptance.json
```

配置后运行真实调用验收（会产生 API 用量）：

```powershell
.\.venv\Scripts\python.exe -m tools.check_week2 --live --method hybrid --output data/search/week2_live_acceptance.json
```

--live 检查老师给的预算/涂层例子、无关问题和缺少品类的澄清。成功时 llm_verified=true；失败退出码非零，不能用离线通过替代它。

## 文件

- agent/query_enhancement.py：Schema、LLM 解析、规则备用、多查询生成。
- retrieval/multi_query.py：逐条检索与融合。
- backend/query_enhancement.py：FastAPI 路由。
- tests/test_week2_query.py：结构校验、失效、约束、去重与路由测试。
- tools/check_week2.py：离线/真实调用验收。
