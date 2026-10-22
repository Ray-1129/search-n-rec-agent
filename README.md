# Search & Recommendation Optimization Agent

面向母婴电商场景的搜索与推荐项目，将自然语言需求转成结构化条件，通过关键词与语义检索召回商品，再进行属性过滤和相关性重排，并提供可追溯的商品知识问答。

**账户系统更新（2026-10-11）**：客户端已加入注册、登录和退出，聊天记录、偏好与长期记忆按真实 User ID 独立保存。访问首页需登录，搜索请求中的用户编号由服务器确定；旧演示画像保留用于离线评估。运行配置、接口与测试见[账户系统说明](docs/accounts.md)。

**动态记忆更新**：已增加聊天证据提取、独立后台 worker、时间衰减、用户专属记忆向量、正负偏好排序及确认/删除/暂停管理。需同时启动 `python -m tools.memory_worker`；见[动态记忆说明](docs/dynamic-memory.md)。

目前已完成可运行的 **LLM 增强搜索与受约束 Agent 规划原型**：具备完整搜索、商品知识问答、七个业务工具、请求级共享状态和六步计划执行。Week 3 Task 1–5 已完成；另已加入账户隔离、动态偏好学习、持久化聊天与检查点恢复。当前核对见[项目功能状态](docs/project_status.md)。

**Task 4 FastAPI Backend（2026-10-18）**：补齐 `/agent/recommend`、`/agent/chat`、`/product/{product_id}`、`/metrics`，复用已有 `/agent/search` 执行服务；支持持久购物多轮对话、公开商品详情与 JSON 运行指标。接口设计、登录/CSRF 调用示例、测试和部署边界见 [Task 4 后端说明](docs/task4_backend.md)。

## 已完成的内容

状态核对日期：2026-10-11。以下依据当前代码、仓库中的验收记录及本地回归测试整理。

- **基础服务与数据**：FastAPI 服务、交互式 API 文档和健康检查已可用；生成了 20,000 条模拟商品，包含品类、品牌、价格、描述、属性、销量、CTR、CVR 和评分，并保存字段说明与数据校验报告。
- **关键词、语义与混合检索**：实现 BM25、`BAAI/bge-small-zh-v1.5` 文本向量及 FAISS 检索；通过 RRF 按排名融合、去重，统一由 `/search` 提供。已有真实本地模型运行记录，`/compare` 可并列展示三路结果，下载 CSV 和 JSON。
- **需求理解与查询改写**：LLM 输出 JSON，结合提示中的 JSON Schema 与 Pydantic 严格校验，提取品类、预算、品牌、材质、涂层和排除条件；保留规则模式。改写使用经过审核的同义表达，最多生成 5 条查询，避免添加用户没有提出的条件。已保存真实 LLM 对明确需求、模糊购物需求及范围外问题的验证记录。
- **多查询召回与属性过滤**：各改写查询分别召回，按商品 ID 去重并进行 RRF 融合，再执行品类、价格、品牌、材质、涂层及排除条件的硬过滤。已有本地商品库与模型验证；不满足条件时不会补入无关商品。
- **相关性重排与流程展示**：本地 `BAAI/bge-reranker-base` 对最多 50 条候选进行交叉编码器打分，默认返回 Top 10；同次请求保留重排前后结果、候选数量、阶段输出和耗时。完整流程已有真实 LLM 与本地模型运行记录，但尚未通过人工相关性标注证明重排效果提升。
- **用户画像召回**：生成 1,000 条模拟用户与 24,000 条交互，使用 NumPy 实现并训练双塔，支持画像双塔、BM25 策略、采样 LLM 及混合召回。训练权重与留出评测已保存；双塔召回仍与文本搜索分开。Agent 最终排序另已接入模拟画像及真实账户偏好，并支持持久化聊天和动态记忆。
- **商品知识问答（Product RAG）**：保留基础BM25入口；新增 `/rag/ask`，为20,000件模拟商品提供六类扩展知识和独立价格说明，共160,000块。SQLite持久化BGE向量，按商品ID限定FAISS召回，再用BGE Reranker重排证据，交给LLM生成带引用的回答。三条真实模型及LLM端到端验收通过（本地记录 `data/rag/live_acceptance.json`）。资料、评价均明确标为模拟；详见[作业2说明](docs/enriched_product_rag.md)。
- **Agent 工具、状态与规划**：七个业务工具统一注册并校验输入输出；AgentState 保存候选、结果及调用历史。CLI 支持规则或真实 LLM 先生成六步计划，再执行并对照当前商品目录校验结果。真实 LLM 计划生成和完整执行已验收通过；已支持数量及质量不足时的有限补搜、画像综合排序、账户记忆和按任务ID恢复。
- **自动化验证**：2026-10-11 本地回归 **322 项 Python 测试、23 项 JavaScript 测试通过**，覆盖接口、需求校验、过滤、融合、重排、RAG 和模型不可用等分支。真实模型及外部 LLM 验证另由验收脚本和记录提供，单元测试通过不代表所有外部服务已经就绪。

### 当前验证依据

- [基础搜索验收](data/search/acceptance.json)、[文本向量验收](data/embedding/acceptance.json)、[三路对比示例](data/search/compare_demo.json)。
- [真实 LLM 需求理解](data/search/week2_live_acceptance.json)、[属性过滤](data/search/week2_filter_acceptance.json)、[重排对比](data/search/rerank_acceptance.json)。
- [完整搜索流程实测](data/search/week2_pipeline_live_acceptance.json)：查询“100元以内给宝宝做辅食的锅，不要涂层”，生成 4 条查询，召回 251 个去重候选，过滤后 59 个，取 50 个重排并返回 10 个。
- [Product RAG 离线验收](data/search/product_rag_offline_acceptance.json)：验证材质、涂层、容量证据检索及证据不足处理；`llm_verified=false`。
- [双塔训练与评测](data/retrieval/training_report.json)：16,000 / 4,000 / 4,000 条训练、验证、测试交互；模拟留出集 Recall@500 为 0.55525，热度基线为 0.03125。该结果只反映模拟数据上的实验，不代表真实用户推荐效果。

## Week 2 验收准备

五项任务已有实现与验证证据，可进入完整 Pipeline 展示验收。详见 [Week 2 验收指南](docs/week2_acceptance.md)，包含七阶段展示、重排前后对比、Product RAG 演示及讲解提纲。

2026-10-07 使用真实本地 BGE/FAISS 与 Reranker 复跑规则模式：查询“100元以内的无涂层不锈钢奶锅”，生成 4 条查询，209 个去重候选过滤为 68 个，取 50 个重排并返回 10 个；七阶段均完成，返回商品预算与涂层约束检查通过。原口语示例在规则模式会要求澄清，现场主展示使用 `mode=llm`。本次未重新调用外部 LLM；已有真实记录不能保证现场服务始终可用。商品排序的相关性提升仍需独立人工标注评测。

## Week 3 Task 1–2

**完成状态：Task 1 已完成，Task 2 已完成。** 2026-10-07 对照培养计划复核：七个工具均真实执行成功，八个必需状态字段全部具备，全项目180项回归通过。详见 [逐项复核与状态说明](docs/week3_tools_state.md)。

已完成七个业务工具、统一注册与调用、Pydantic 输入输出校验、请求级 AgentState 和固定顺序演示。真实本地模型联调得到 209 → 68 → 50 → 10，返回条件检查通过；该 Task 1–2 原固定演示画像只读取、不参与排序；当前计划驱动的 Agent 已支持画像排序。详见 [工具与共享状态说明](docs/week3_tools_state.md)。Task 3 已加入受约束规划；条件补搜、画像排序、账户持久化记忆和检查点恢复均已实现。

```powershell
.\.venv\Scripts\python.exe -m tools.check_week3 --user-id U0001 --output tmp/week3_state_demo.json
```

## Week 3 Task 3

**完成状态：已完成。** 新增先生成并校验六步计划、再按计划执行的CLI入口，支持LLM规划与显式规则备用，并记录步骤状态及最终商品校验。全项目190项回归通过；真实LLM只生成计划验收与完整执行均通过，完整案例270 → 83 → 50 → 10。详见 [规划实施与展示说明](docs/week3_planning.md)。

```powershell
.\.venv\Scripts\python.exe -m tools.check_week3 --planned --user-id U0001 --output tmp/week3_planning_rules.json
```

## Week 3 Task 4

**已完成（2026-10-09）。** 合格候选不足5个时最多补搜2轮：新受控表达召回150个，再加深到300个；每轮最多5条查询，不改变硬条件。同一路加深替换原结果，避免重复计分。详见 [条件路由说明](docs/week3_routing.md)。

## Week 3 进度

| 任务 | 状态 | 验证依据 |
| --- | --- | --- |
| Task 1 工具封装 | 已完成 | 七个注册工具逐项执行通过 |
| Task 2 Agent State | 已完成 | 请求隔离、JSON往返与工具历史测试通过 |
| Task 3 Agent Planning | 已完成 | 计划校验、六步执行、结果校验及真实LLM验收通过 |
| Task 4 Conditional Routing | 已完成 | 合格候选不足5个时最多2轮受控补搜，记录路径与停止原因 |
| Task 5 User Memory | 已完成 | 画像综合排序、账户隔离、聊天持久化与动态偏好学习；自动学习需运行 worker |

## 系统如何工作

启用过滤的搜索流程：

```text
自然语言 Query
  → 需求理解（LLM JSON / 规则）
  → 同义查询改写
  → 多查询 BM25 + BGE / FAISS 召回
  → RRF 融合与去重
  → 属性硬过滤
  → BGE Reranker
  → Top K 商品、阶段输出和重排前后对比
```

BM25 擅长匹配具体词汇，向量检索补充语义相近的表达；RRF 融合排名，避免直接相加不同尺度的分数。预算、材质和否定条件由明确的过滤规则处理，重排负责候选之间的相关性排序。

另外两条独立路径：`/recall` 使用用户画像和结构化特征进行推荐召回；`/product/ask`保留基础知识检索；`/rag/ask`串联扩展知识向量召回、证据Rerank和LLM带引用回答。现有HTTP主搜索路径按固定流程执行；新增CLI计划入口支持受约束LLM规划与检索方式选择，尚无动态重规划。

## 模块与目录

| 模块 | 当前作用与主要文件 |
| --- | --- |
| `main.py` | FastAPI 入口，注册路由，提供根路径与健康检查。 |
| `backend/` | API 请求校验、响应和错误处理；按 query、search、recall、rerank、product_rag 分拆路由。`compare.py` 与 `static/compare.html` 提供三路检索对比页面。 |
| `agent/` | `query_understanding.py` 做规则解析；`query_enhancement.py` 做 LLM 结构化解析、状态判断与同义改写。`state.py` 保存请求级状态；`planner.py` 生成并校验六步计划；`planned_pipeline.py` 按计划执行并检查最终结果。`pipeline.py` 保留原固定工具流程；另由 `checkpoint.py` 保存任务检查点，账户模块保存聊天与记忆；尚无自由动态重规划。 |
| `retrieval/` | `catalog.py` 读取商品与检查候选；`keyword_search.py`、`vector_search.py`、`hybrid_search.py` 提供文本检索；`multi_query.py` 融合多查询；`attribute_filter.py` 执行硬过滤；`features.py`、`two_tower.py`、`strategy.py`、`service.py` 提供画像召回；`llm.py`、`config.py` 管理 LLM 调用与本地配置。 |
| `ranking/` | `reranker.py` 加载本地交叉编码器并排序；`service.py` 串联候选召回、可选过滤、重排与阶段展示。 |
| `rag/` | `knowledge.py` 将商品事实切片并检索；`service.py` 生成回答、验证结构与引用、处理证据不足。 |
| `tools/` | 数据与模型准备、DeepSeek 配置、检索和问答验收脚本。保留开发与验证脚本；agent_tools.py 新增七个业务工具、Schema 和统一调用入口。 |
| `evaluation/` | `evaluate_retrieval.py` 对双塔做模拟交互留出评测；新增 `model_comparison.py` 等模块用于100题双模型配对评估，保存结果、耗时、费用和报告；真实用户泛化仍待评估。 |
| `database/` | 预留目录，目前没有 MySQL 或 Redis 实现。商品与用户来自本地文件。 |
| `data/` | `week1_task2/` 保存商品 CSV、生成脚本及字段校验；`retrieval/` 保存用户、交互和训练报告；`embedding/`、`search/` 保存模型与流程验收记录。 |
| `models/` | `retrieval/` 保存双塔权重与元数据；`embedding/`、`reranker/` 是被 Git 忽略的本地模型及索引目录。 |
| `tests/` | unittest 回归测试，检查核心功能、API 和异常边界。 |
| `docs/` | 各功能的设计、配置、使用与验证说明。部分文件名保留早期阶段编号，README 按当前能力组织。 |
| `requirements*.txt` | 基础依赖与可选的向量检索、重排模型依赖。 |

仓库根目录保留原始培养计划，作为后续能力路线的参考。

## 用户端页面

启动服务后打开 [localhost:8000](http://localhost:8000)，输入自然语言Query查看Agent输出。页面显示意图条件、六步计划、阶段状态、候选数量和商品卡片。默认“智能理解”调用配置的真实LLM进行规划和理解，会产生API用量；可选“本地规则”无需LLM。

```powershell
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

新增 `POST /agent/search`，请求支持query、mode（llm/rules，默认llm）、可选user_id、top_k（默认10）。范围外问题与模糊需求返回说明；模型或LLM失败显示错误，未通过校验的商品不返回。当前仍是母婴商品搜索；Task 4已加入不足5候选时的有限补搜，页面显示每轮数量与路径。

根路径 `/` 现在返回用户页面，原服务信息JSON移至 `/api/info`；`/docs`、`/compare`与既有业务API保留。页面可查看详细响应，实际HTTP已验证规则与智能模式。

## 快速启动

使用 Python 3.12；本地验证版本为 3.12.7。

```powershell
git clone https://github.com/Ray-1129/search-n-rec-agent.git
cd search-n-rec-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

macOS / Linux 使用 `python3.12 -m venv .venv`，后续 Python 路径换成 `.venv/bin/python`。

启动后访问 [API 文档](http://127.0.0.1:8000/docs)、[检索对比页面](http://127.0.0.1:8000/compare) 与 [健康检查](http://127.0.0.1:8000/health)。健康检查只确认应用可响应，不检查模型或外部服务是否就绪。

### 准备向量检索和重排模型

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-embedding.txt
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m tools.prepare_embeddings
.\.venv\Scripts\python.exe -m tools.prepare_reranker
```

首次安装和下载需要联网。模型与向量索引不提交 Git，新机器需准备一次；在线请求使用本地模型。缺少模型时相关接口返回 503；BM25 可独立使用。

### 配置 LLM

```powershell
.\.venv\Scripts\python.exe -m tools.configure_deepseek
```

配置脚本隐藏输入密钥并写入 Git 忽略的 `.env.local`；支持通过 `RECALL_LLM_PROVIDER`、`RECALL_LLM_URL`、`RECALL_LLM_MODEL`、`RECALL_LLM_API_KEY` 环境变量覆盖配置。配置方式见 [LLM 配置说明](docs/module2_setup.md)。

基础搜索、规则解析和 `extractive` 资料检索无需密钥；`mode=llm` 的需求理解和商品回答会调用配置的服务并产生 API 用量。默认混合画像召回不调用 LLM。

## 主要接口

| 接口 | 用途 |
| --- | --- |
| `POST /query/understand` | 规则需求解析与澄清。 |
| `POST /query/analyze` | 严格校验的结构化需求理解，支持 `llm`、`rules`、`auto`。 |
| `POST /query/rewrite` | 基于已解析意图生成受控同义查询。 |
| `POST /search` | 单查询文本搜索，支持 `bm25`、`vector`、`hybrid`，默认混合检索。 |
| `POST /search/vector` | 独立文本向量检索。 |
| `POST /search/multi` | 多查询召回、去重与排名融合。 |
| `POST /search/filtered` | 多查询召回后执行属性硬过滤。 |
| `POST /search/rerank` | 候选重排、阶段展示和前后对比；`filtered=true` 才启用完整需求解析与过滤。 |
| `POST /recall` | 基于用户画像或查询进行双塔、策略、采样 LLM 或混合召回。 |
| `GET /recall/status` | 查看画像召回与本地 LLM 配置状态。 |
| `POST /product/ask` | 指定商品的证据问答；`extractive` 只展示检索资料。 |

在 `/docs` 中可直接使用以下请求。

基础搜索：

```json
{"query":"适合宝宝做辅食的奶锅","top_k":10,"method":"hybrid"}
```

完整搜索流程（已配置 LLM 与本地模型）：

```json
{"query":"100元以内给宝宝做辅食的锅，不要涂层","top_k":10,"filtered":true,"mode":"llm"}
```

调用 `/search/rerank`，响应包含 `pipeline`、`hybrid_results`、`reranked_results` 和 `latency_ms`。无需 LLM 时可改用 `mode=rules`。单独的 `/search` 不执行预算或否定属性硬过滤。

用户画像召回：

```json
{"user_id":"U0001","method":"two_tower","top_k":500}
```

商品资料检索：

```json
{"product_id":"SIM0017601","question":"有没有涂层？","mode":"extractive"}
```

调用 `/product/ask`；配置 LLM 后可改用 `mode=llm` 获取生成回答。

## 验证与复现

```powershell
# 自动化回归，不需要真实 LLM 调用
.\.venv\Scripts\python.exe -m unittest discover -s tests -q

# 本地模型与商品库验收
.\.venv\Scripts\python.exe -m tools.check_search --output data/search/acceptance.json
.\.venv\Scripts\python.exe -m tools.check_rerank
.\.venv\Scripts\python.exe -m tools.check_product_rag --output data/search/product_rag_offline_acceptance.json

# 配置后的真实 LLM 验收，会产生 API 用量
.\.venv\Scripts\python.exe -m tools.check_week2 --live --method hybrid --output data/search/week2_live_acceptance.json
.\.venv\Scripts\python.exe -m tools.check_product_rag --live --output data/search/product_rag_live_acceptance.json

# 重建模拟用户、交互与双塔权重；仅重跑评测可执行最后一条
.\.venv\Scripts\python.exe -m tools.prepare_retrieval
.\.venv\Scripts\python.exe -m evaluation.evaluate_retrieval
```

## 下一步

1. **完善商品问答质量评估**：已有三条真实 LLM 端到端验收；继续人工复核答案正确性、证据不足拒答和引用支持关系，并逐步接入可靠商品说明书、FAQ 等真实知识来源。
2. **继续构建 Agent 决策流程**：七个业务工具、请求级共享状态与工具历史已完成；受约束六步规划、检索方式选择和最终校验已完成；条件路由、受控补搜及有限重试已完成；画像排序、动态记忆和断点恢复已实现；后续评估路由及恢复在更多实际场景中的表现。
3. **融合偏好与记忆**：现有账户偏好与动态记忆已接入排序；下一步增加真实用户案例，评估偏好提取准确率、时间衰减及纠正效果。
4. **建立效果评测**：构造至少 100 条人工标注搜索查询，对比 BM25、Vector、Hybrid、Hybrid + Rerank 的 Recall@10、MRR、NDCG@10；增加 50～100 条 Agent 用例，记录任务成功率、工具调用准确率、重试率、延迟和 token 用量。
5. **完善工程与演示**：增加统一 Agent 搜索、推荐和对话接口；已有 SQLite 账户、记忆和任务持久化；后续考虑 Redis 缓存、集中日志与 Docker 部署，并扩展页面展示执行路径、商品结果和推荐理由。

## 当前边界

- 原文字搜索的商品、演示画像及CTR/CVR为模拟数据；注册账户与其私有聊天、偏好独立存储；图片功能使用独立的10款真实奶瓶目录与知识索引，支持外观文字候选检索、用户选择及身份规格精确匹配。
- 目前支持 10 个母婴品类；歧义、冲突或无法可靠表示的需求需要澄清。
- 已实现受约束六步规划、注册工具执行、结果校验、有限条件补搜与画像排序；检索方式可由LLM选择，步骤顺序固定。持久化聊天与动态记忆已实现，自动提取依赖独立 worker；自由动态重规划仍待开发。
- 重排改变顺序不等于相关性提升；现有双塔模拟指标也不能替代真实搜索标注评测。
- RAG 引用检查能验证来源和原文存在，不能单独保证答案语义正确；现有知识不覆盖真实厂商说明书、FAQ、评论或电磁炉兼容性证明。
- `.venv`、模型缓存、日志及 `.env*` 本地配置不提交；勿上传 API 密钥。

## 详细文档

[规则需求理解](docs/query_understanding.md) · [关键词与混合搜索](docs/search.md) · [向量检索](docs/embedding_search.md) · [检索演示](docs/search_demo.md) · [画像召回与双塔](docs/retrieval.md) · [结构化理解与查询改写](docs/week2_query.md) · [属性过滤](docs/week2_filter.md) · [重排](docs/week2_rerank.md) · [商品 RAG](docs/week2_product_rag.md) · [Week 3 工具与状态](docs/week3_tools_state.md) · [Week 3 规划与展示](docs/week3_planning.md)

## 商品RAG Golden Dataset

已冻结20件商品、140份知识原文及60道人工确认的标准题（42开发/18保留测试）。2026-10-04完成无Rerank的完整RAG实验：五种chunk size共210组开发回答，自动初选192后运行18道保留测试。开发自动正确完整率34/42（80.95%），测试14/18（77.78%）；**生成答案评分待人工复核，人工NDCG未评估**。详见 [实验报告与Discussion](docs/product_rag_chunk_e2e_report.md)、[答案复核清单](data/evaluation/product_rag_golden/e2e_no_rerank/answers_review.md) 与 [标注和评测流程](docs/product_rag_golden.md)。保留测试已使用，不重复用于选参；未改变生产默认配置。


### RAG Rerank配对实验

固定192、复用同一候选池和相关性标签，开启Rerank后开发集自动正确完整率34/42→38/42，原18题配对诊断14/18→16/18；自动评分待人工复核，原测试集已见，不构成新的独立验收。详见[评估报告](docs/product_rag_rerank_evaluation.md)。生产默认值未调整。

Task 4 补充：重排结果支持显式功能词证据检查及有限质量补搜，和数量补搜共用最多2轮额度；API、CLI及页面返回quality_history与事实模板answer。规则范围与验收见 [Task 4说明](docs/week3_routing.md)。

Task 5 已实现模拟用户画像与综合排序，默认权重为相关性0.50、偏好0.20、CTR0.15、CVR0.15。用户端填写user_001或user_002即可演示，当前明确条件优先于历史偏好。实施、限制及验收见 [Task 5说明](docs/week3_memory.md)。

用户端已支持多轮clarify追问：需求不明确时显示补充输入框与品类选项，保留原条件，补充后重新理解，ready才搜索。会话内存保存30分钟，最多5轮，不修改长期画像。见 [澄清交互说明](docs/clarification.md)。

用户端已新增Agent模型选择，保留默认DeepSeek配置并预留千问Plus模块。千问无API Key时标记未配置并阻止智能调用，不自动回退；补充独立配置后可启用。配置方法与待验收范围见 [模型选择说明](docs/agent_models.md)。

用户端需求与澄清输入框新增浏览器语音听写，识别后检查文字再提交。浏览器兼容性和语音联网服务需实际验证，不支持时保留文字输入。见 [语音输入说明](docs/voice_input.md)。

用户端“用图片找商品”已支持图片转文字与外观描述 → 用户确认 → 真实文字库检索最多5个相似候选 → 用户选择 → 商品资料及来源；原品牌/型号/规格精确匹配保留。10款奶瓶目录及本地BGE知识索引已建立，真实照片和资料截图分别验收，成功与失败按实际记录，不把外观相关性当作同款证明。操作及验收见 [图片识别说明](docs/image_recognition.md)。

多模态升级：图片区域现支持可选文字需求、多目标选择、图文冲突确认和服务端确认状态；真实目录扩展为10款奶瓶、10款炒锅和10款奶锅。接口、运行命令、固定24案例及人工复核边界见 [多模态图片输入说明](docs/image_multimodal.md)。


六阶段 Agent 已新增 SQLite 检查点与手动断点恢复：完成阶段自动保存，补搜中的成功子调用也保存；按任务 ID 查询和恢复，跳过已完成阶段并复用成功调用。客户端显示“读取进度／继续执行”，目录、索引、画像或关键配置变化时提示重新开始。追问会话仍为内存保存。接口、CLI、限制及真实进程恢复验收见 [检查点与恢复说明](docs/checkpoint_resume.md)。


## Week 4 Task 1：商品搜索评测数据集

已实现独立的 `python -m tools.search_dataset` 工具（prepare / pool / export-review / validate / publish）。冻结20,000条模拟商品，100条查询覆盖七类查询和十个品类，共3,208个相关性标签。2026-10-18全部AI建议等级获用户分两批确认，321个抽查项按用户指示登记通过（不声称执行过独立复核），已完成本地 **PUBLISHED** 版本冻结。见 [质量报告](data/evaluation/search_v1/quality_report.json)、[实施说明](docs/week4_search_dataset.md) 和 [标注汇总](data/evaluation/search_v1/ai_review_summary.md)。

## Week 4 Task 2：Search Evaluation

**Hybrid + Rerank性能优化（2026-10-22）：** 已增加阶段计时、个性化之前的Redis ID/分数缓存及可显式切换的Torch/ONNX后端。最新原100题×3轮无缓存比较：平均3910.69→2656.93ms，P50 3892.46→2645.74ms，P95 4371.77→2996.30ms，三项总体质量指标相同；平均下降32.06%，3秒阶段目标完成，2秒最终目标未完成。优化包括同模型FP32图融合、CPU参数及关闭ORT空闲自旋以避免Embedding线程竞争；INT8存在未标注商品，未启用。相关70项回归通过；未重启现有演示服务。详见[修改范围、配置与复现](docs/rerank_inference_optimization.md)、[最终完整报告](data/search/rerank_optimization_nospin_20261022/report.md)。Redis场景单独报告，缓存命中的毫秒级成绩不替代无缓存验收。

**已完成（2026-10-18）。** 基于冻结search_v1完成100题×4路共400组真实本地检索，全部Top10有标签，排序与Task 1历史记录全部一致。已实现Recall@10、MRR@10、NDCG@10、总体及分组汇总、逐题记录和离线复算；46项相关测试通过，离线复算一致，冻结发布哈希校验通过。

|方法|Recall@10|MRR@10|NDCG@10|
|---|---:|---:|---:|
|BM25|0.2434|0.5960|0.5294|
|Vector|0.2967|0.7009|0.6367|
|Hybrid|0.2924|0.7305|0.6290|
|Hybrid + Rerank|0.3562|0.7693|0.7292|

Recall分母为已标注候选池正例，不是全库穷尽相关商品；商品为模拟数据，标签为AI建议后用户确认。Hybrid与重排路线召回深度不同，差值包含候选深度与重排共同影响。报告保留41题提升、45题持平、14题退步及价格类MRR下降，不以总体提升替代独立泛化验收。详见 [真实运行报告](data/evaluation/search_task2/formal_20261018/report.md) 和 [评测配置、复现及边界](docs/week4_search_evaluation.md)。

## Week 4 Task 3：Agent Evaluation

已完成固定 50 条文本 Agent 用例的 V1/V2 各一次真实运行，共 100 次正式任务。按冻结标准，任务成功率从 **44/50（88%）** 提高到 **50/50（100%）**，工具调用准确率从 **99.65%** 提高到 **100%**，未观察到成功状态退化；两版本平均工具调用均为 5.78 次，重试率均为 18%。改善集中于一次材质修改的冗余排除条件及五次故障任务的离线 answer 补全，不代表工具恢复能力或商品推荐质量普遍提高。完整原始轨迹、代码快照和用量均已归档。见 [评估报告](docs/agent_task3_evaluation.md) 和 [运行与复现说明](docs/agent_task3_runner.md)。每例每版本仅一次运行，不能据此声称稳定性或泛化提升。

## Agent 安全模块（2026-10-12）

已接入独立安全分类、工具权限和公开字段投影，覆盖追问、恢复、RAG、图片识别及历史结果。正常投诉不会仅因语气被拒绝；默认模型不可用时暂停搜索，包括规则模式。主搜索结果最多50条，销量与内部排序指标不再返回；部分早期实验HTTP接口仅保留离线Python入口。详见 [设计、接口变化与验证说明](docs/agent_safety.md)。

## Redis 商品召回缓存

Task 5 已接入共用 BM25、向量和混合检索层，默认关闭。
启动配置、故障降级及验收见 [Redis 使用说明](docs/task5_redis.md)。
