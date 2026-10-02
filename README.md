# Search & Recommendation Optimization Agent

面向母婴电商场景的搜索与推荐项目，将自然语言需求转成结构化条件，通过关键词与语义检索召回商品，再进行属性过滤和相关性重排，并提供可追溯的商品知识问答。

目前已完成可运行的 **LLM 增强搜索原型**，具备完整搜索流程、检索对比页面和独立的用户画像召回。后续将围绕这些能力构建具备规划、工具调用、条件路由和记忆的 Agent。

## 已完成的内容

状态核对日期：2026-10-02。以下依据当前代码、仓库中的验收记录及本地回归测试整理。

- **基础服务与数据**：FastAPI 服务、交互式 API 文档和健康检查已可用；生成了 20,000 条模拟商品，包含品类、品牌、价格、描述、属性、销量、CTR、CVR 和评分，并保存字段说明与数据校验报告。
- **关键词、语义与混合检索**：实现 BM25、`BAAI/bge-small-zh-v1.5` 文本向量及 FAISS 检索；通过 RRF 按排名融合、去重，统一由 `/search` 提供。已有真实本地模型运行记录，`/compare` 可并列展示三路结果，下载 CSV 和 JSON。
- **需求理解与查询改写**：LLM 输出 JSON，结合提示中的 JSON Schema 与 Pydantic 严格校验，提取品类、预算、品牌、材质、涂层和排除条件；保留规则模式。改写使用经过审核的同义表达，最多生成 5 条查询，避免添加用户没有提出的条件。已保存真实 LLM 对明确需求、模糊购物需求及范围外问题的验证记录。
- **多查询召回与属性过滤**：各改写查询分别召回，按商品 ID 去重并进行 RRF 融合，再执行品类、价格、品牌、材质、涂层及排除条件的硬过滤。已有本地商品库与模型验证；不满足条件时不会补入无关商品。
- **相关性重排与流程展示**：本地 `BAAI/bge-reranker-base` 对最多 50 条候选进行交叉编码器打分，默认返回 Top 10；同次请求保留重排前后结果、候选数量、阶段输出和耗时。完整流程已有真实 LLM 与本地模型运行记录，但尚未通过人工相关性标注证明重排效果提升。
- **用户画像召回**：生成 1,000 条模拟用户与 24,000 条交互，使用 NumPy 实现并训练双塔，支持画像双塔、BM25 策略、采样 LLM 及混合召回。训练权重与留出评测已保存；目前与文本搜索流程分开，尚未接入最终重排和持久化对话记忆。
- **商品知识问答（Product RAG）**：按商品 ID 将 CSV 事实拆成带来源的字段片段，使用 BM25 检索，再由 LLM 生成带引用的回答；校验来源 ID 与原文引文，支持证据不足时拒答。商品检索和离线回答分支已验证，仓库尚无真实 LLM 问答验收记录。
- **自动化验证**：当前 **129 项测试通过**，覆盖接口、需求校验、过滤、融合、重排、RAG 和模型不可用等分支。真实模型及外部 LLM 验证另由验收脚本和记录提供，单元测试通过不代表所有外部服务已经就绪。

### 当前验证依据

- [基础搜索验收](data/search/acceptance.json)、[文本向量验收](data/embedding/acceptance.json)、[三路对比示例](data/search/compare_demo.json)。
- [真实 LLM 需求理解](data/search/week2_live_acceptance.json)、[属性过滤](data/search/week2_filter_acceptance.json)、[重排对比](data/search/rerank_acceptance.json)。
- [完整搜索流程实测](data/search/week2_pipeline_live_acceptance.json)：查询“100元以内给宝宝做辅食的锅，不要涂层”，生成 4 条查询，召回 251 个去重候选，过滤后 59 个，取 50 个重排并返回 10 个。
- [Product RAG 离线验收](data/search/product_rag_offline_acceptance.json)：验证材质、涂层、容量证据检索及证据不足处理；`llm_verified=false`。
- [双塔训练与评测](data/retrieval/training_report.json)：16,000 / 4,000 / 4,000 条训练、验证、测试交互；模拟留出集 Recall@500 为 0.55525，热度基线为 0.03125。该结果只反映模拟数据上的实验，不代表真实用户推荐效果。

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

另外两条独立路径：`/recall` 使用用户画像和结构化特征进行推荐召回；`/product/ask` 在指定商品的知识片段中检索证据并生成回答。目前主搜索路径按固定流程执行，尚未实现 Agent 自主规划或动态工具选择。

## 模块与目录

| 模块 | 当前作用与主要文件 |
| --- | --- |
| `main.py` | FastAPI 入口，注册路由，提供根路径与健康检查。 |
| `backend/` | API 请求校验、响应和错误处理；按 query、search、recall、rerank、product_rag 分拆路由。`compare.py` 与 `static/compare.html` 提供三路检索对比页面。 |
| `agent/` | `query_understanding.py` 做规则解析；`query_enhancement.py` 做 LLM 结构化解析、状态判断与同义改写。尚无 Planner、Agent State 或 Memory。 |
| `retrieval/` | `catalog.py` 读取商品与检查候选；`keyword_search.py`、`vector_search.py`、`hybrid_search.py` 提供文本检索；`multi_query.py` 融合多查询；`attribute_filter.py` 执行硬过滤；`features.py`、`two_tower.py`、`strategy.py`、`service.py` 提供画像召回；`llm.py`、`config.py` 管理 LLM 调用与本地配置。 |
| `ranking/` | `reranker.py` 加载本地交叉编码器并排序；`service.py` 串联候选召回、可选过滤、重排与阶段展示。 |
| `rag/` | `knowledge.py` 将商品事实切片并检索；`service.py` 生成回答、验证结构与引用、处理证据不足。 |
| `tools/` | 数据与模型准备、DeepSeek 配置、检索和问答验收脚本。目前是开发与验证工具，尚未形成 Agent 可调用的统一工具接口。 |
| `evaluation/` | `evaluate_retrieval.py` 对双塔做模拟交互留出评测；尚未覆盖完整搜索相关性和 Agent 任务评测。 |
| `database/` | 预留目录，目前没有 MySQL 或 Redis 实现。商品与用户来自本地文件。 |
| `data/` | `week1_task2/` 保存商品 CSV、生成脚本及字段校验；`retrieval/` 保存用户、交互和训练报告；`embedding/`、`search/` 保存模型与流程验收记录。 |
| `models/` | `retrieval/` 保存双塔权重与元数据；`embedding/`、`reranker/` 是被 Git 忽略的本地模型及索引目录。 |
| `tests/` | unittest 回归测试，检查核心功能、API 和异常边界。 |
| `docs/` | 各功能的设计、配置、使用与验证说明。部分文件名保留早期阶段编号，README 按当前能力组织。 |
| `requirements*.txt` | 基础依赖与可选的向量检索、重排模型依赖。 |

仓库根目录保留原始培养计划，作为后续能力路线的参考。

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

1. **补齐商品问答的真实 LLM 验证**：验证有据回答、证据不足拒答和引用支持关系；逐步接入可靠商品说明书、FAQ 等真实知识来源。
2. **将现有能力组织成 Agent**：封装搜索、商品详情、过滤、重排、画像与知识检索工具；建立共享状态、执行计划和工具历史，加入候选不足时的改写重搜及有限重试。
3. **融合偏好与记忆**：把现有模拟用户画像接入搜索后的最终排序，区分显式硬约束与软偏好，支持同一查询在不同用户下产生可解释的排序差异，再完善对话记忆。
4. **建立效果评测**：构造至少 100 条人工标注搜索查询，对比 BM25、Vector、Hybrid、Hybrid + Rerank 的 Recall@10、MRR、NDCG@10；增加 50～100 条 Agent 用例，记录任务成功率、工具调用准确率、重试率、延迟和 token 用量。
5. **完善工程与演示**：增加统一 Agent 搜索、推荐和对话接口；接入 Redis 缓存、持久化存储、日志与指标，准备 Docker 部署，并扩展页面展示执行路径、商品结果和推荐理由。

## 当前边界

- 商品、用户与交互均为模拟数据；真实品牌名不代表真实在售型号或品牌承诺。
- 目前支持 10 个母婴品类；歧义、冲突或无法可靠表示的需求需要澄清。
- 当前已实现搜索阶段的功能与流程，Agent 规划、动态工具调用、条件重试和持久化记忆仍待开发。
- 重排改变顺序不等于相关性提升；现有双塔模拟指标也不能替代真实搜索标注评测。
- RAG 引用检查能验证来源和原文存在，不能单独保证答案语义正确；现有知识不覆盖真实厂商说明书、FAQ、评论或电磁炉兼容性证明。
- `.venv`、模型缓存、日志及 `.env*` 本地配置不提交；勿上传 API 密钥。

## 详细文档

[规则需求理解](docs/query_understanding.md) · [关键词与混合搜索](docs/search.md) · [向量检索](docs/embedding_search.md) · [检索演示](docs/search_demo.md) · [画像召回与双塔](docs/retrieval.md) · [结构化理解与查询改写](docs/week2_query.md) · [属性过滤](docs/week2_filter.md) · [重排](docs/week2_rerank.md) · [商品 RAG](docs/week2_product_rag.md)
