# Search & Recommendation Optimization Agent

电商搜索推荐智能 Agent 实习项目。最终目标是实现需求理解、商品召回、过滤、重排和推荐结果生成。

## 当前进度

更新日期：2026-10-01。以下区分功能实现、实际验证与待验收内容；不代表已通过老师的最终验收。

| 阶段 / 任务 | 已实现内容 | 验证状态 |
| --- | --- | --- |
| Week 1 / Task 1–2 | FastAPI 基础工程、20,000 条模拟商品数据 | 已完成本地基础验证 |
| Week 1 / Task 3–6 | BM25、BGE + FAISS 向量检索、Hybrid 融合、统一 `/search` | 已完成本地检索验证；提供 `/compare` 三列对比页面和保存的演示结果 |
| Week 2 / Task 1：Query Understanding | `/query/analyze`：LLM JSON 输出、JSON Schema 提示约束与 Pydantic 严格校验；保留规则备用模式 | 代码和离线测试通过；真实 LLM 解析待配置与验收 |
| Week 2 / Task 2：Query Rewrite | `/query/rewrite`、`/search/multi`：受控同义查询扩展、多查询召回、去重与 RRF 融合 | 真实本地 BGE / FAISS / 商品库验证通过 |
| Week 2 / Task 3：Attribute Filter | `/search/filtered`：品类、预算、品牌、材质、涂层及排除条件过滤 | 真实商品查询与条件检查通过 |
| Week 2 / Task 4：Rerank | `/search/rerank`：本地 BGE Reranker，最多 50 条候选重排为 Top 10，同时返回前后结果 | 真实模型及 API 验证通过；相关性提升尚未通过人工标注指标证明 |
| Week 2 / Task 5：Product RAG | `/product/ask`：商品知识检索、来源与原文引用校验、证据不足处理 | 真实 CSV 检索和离线测试通过；真实 LLM 回答待验收 |

最近一次自动化回归：**128 项测试通过**。已保存离线查询、属性过滤、真实模型重排及 Product RAG 检索记录，见 `data/search/`。

**Week 2 待完成验收：**

- 配置本地 DeepSeek 服务与新密钥，验证真实需求理解和 Product RAG 有据回答／拒答；不要将密钥上传 GitHub。
- 完整流程已接通，但仍需集中展示 Query → Intent → Rewrite → Recall → Filter → Rerank → Results 的各阶段输出。当前重排响应未完整暴露改写列表及过滤前后数量。
- 使用重排前后结果完成现场对比讲解；若要宣称效果提升，需补充人工相关性标注和 NDCG / MRR 等评测。

此前扩展的双塔召回、1,000 条模拟用户、BM25 策略召回及采样 LLM 召回由 `/recall` 提供；原规则接口 `/query/understand` 和 Week 1 搜索接口保持兼容。

实施与验收文档：[需求理解和改写](docs/week2_query.md)、[属性过滤](docs/week2_filter.md)、[重排对比](docs/week2_rerank.md)、[Product RAG](docs/week2_product_rag.md)。

## 环境要求

- Python 3.12（本机验证版本为 3.12.7）
- Git
- 首次安装依赖需要联网

## Windows PowerShell 快速启动

首次克隆项目时执行；已有本地项目可直接进入项目目录：

```powershell
git clone https://github.com/Ray-1129/search-n-rec-agent.git
cd search-n-rec-agent
```

创建环境、安装依赖并启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

当前开发目录为 `D:\Agent开发`，已经创建 `.venv`，日常开发只需进入该目录并运行最后一条启动命令。

也可激活环境后使用计划中的启动方式：

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload
```

如果 PowerShell 限制执行激活脚本，使用上面的虚拟环境 Python 完整路径即可，无需修改系统执行策略。

## macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

## 启动验收

启动后访问：

- `http://127.0.0.1:8000/`：返回项目名称、版本和文档路径。
- `http://127.0.0.1:8000/health`：返回 `{"status":"ok"}`。
- `http://127.0.0.1:8000/docs`：查看交互式 API 文档。

PowerShell 检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

终端按 `Ctrl+C` 停止服务。当前健康检查仅确认应用能够响应，不代表后续数据库、模型或检索服务已就绪。

## 目录结构

```text
search-n-rec-agent/
├── main.py              # FastAPI 应用及启动入口
├── requirements.txt     # 已安装依赖的固定版本
├── agent/               # 后续 Agent 状态、规划与工作流
├── tools/               # 后续工具封装
├── retrieval/           # 后续 BM25、向量和混合检索
├── ranking/             # 后续重排
├── rag/                 # 后续商品知识库
├── evaluation/          # 后续检索和 Agent 评测
├── backend/             # 后续 API 路由与中间件
├── database/            # 后续数据库与缓存访问
├── data/                # 后续商品、用户和查询数据
├── tests/               # 后续功能测试
├── .gitignore
├── .gitattributes
└── README.md
```

agent/、backend/、retrieval/ 已实现需求理解和基础召回；tools/ 提供数据生成与训练，evaluation/ 提供留出评测，tests/ 包含自动化测试。原始培养计划 Word 文档保留在仓库根目录。

## Git 与依赖约定

`.venv`、Python 缓存、日志及 `.env` 等本地敏感配置不提交。每台机器根据 `requirements.txt` 重建环境，不要上传虚拟环境或 API 密钥。当前基础应用无需 API 密钥、数据库或外部模型。

Task 1 完成标准：成功安装依赖，通过 `uvicorn main:app` 启动，根路径、健康检查及 API 文档均可访问。

## 需求理解与 Query 改写

使用 `POST /query/understand`，请求体为 `{"query": "贝亲奶瓶，预算100到200元，不要玻璃"}`。当前为无需 API Key 的规则解析版本，支持结构化条件与澄清引导。

实施细节、接口示例和边界见 [需求理解说明](docs/query_understanding.md)。

运行测试：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`。

## 基础召回

已提供 1000 条模拟用户、24000 条模拟交互与训练后的双塔权重。安装依赖后可以直接使用，无需首次启动时训练。

`POST /recall` 示例：

```json
{"user_id":"U0001","method":"two_tower","product_limit":2000,"top_k":500}
```

默认候选库为全部 20000 商品；可选择 2000 条固定样本。支持 two_tower、strategy、llm、hybrid，默认 hybrid 不调用 LLM。条件不足或过滤结果不足时不会补齐无关商品。

详细结构、训练/评测、LLM 环境变量、请求示例和局限见 [基础召回说明](docs/retrieval.md)。

重新生成数据和训练：`python -m tools.prepare_retrieval`。仅重跑评测：`python -m evaluation.evaluate_retrieval`。

## DeepSeek 本地接入

第一次配置（隐藏输入新密钥，保存在 Git 忽略的 .env.local）：

```powershell
.\.venv\Scripts\python.exe -m tools.configure_deepseek
```

离线验收：`python -m tools.check_retrieval`。配置后真实调用验收：`python -m tools.check_retrieval --live`（产生 API 用量）。本地状态接口：`GET /recall/status`。

详见 [模块 2 配置与验收](docs/module2_setup.md)。DeepSeek 默认 deepseek-flash 非思考模式；普通 hybrid 默认不发起 LLM 调用，需 include_llm=true。

## 文本 Embedding Search（Week 1 / Task 4）

新增独立的文本语义召回，使用商品标题、品类、品牌、属性和描述生成向量；与现有基于结构化特征的双塔召回区分。

安装可选依赖并构建本地索引：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-embedding.txt
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m tools.prepare_embeddings
```

使用 `POST /search/vector`，请求示例：`{"query": "宝宝喝奶用的瓶子", "top_k": 10}`。也可直接调用 `retrieval.vector_search.vector_search(query, top_k)`。

本接口只做语义相似度检索；预算和否定属性等硬约束仍通过现有 /recall 执行。模型缓存和索引不提交 Git，其他机器需构建一次；在线查询只读本地模型。详见 [文本向量检索说明](docs/embedding_search.md)。

## 统一文本搜索（Week 1 / Task 3、5、6）

`POST /search` 默认使用 BM25+BGE 融合：

```json
{"query":"适合宝宝做辅食的奶锅","top_k":10}
```

可添加 `"method":"bm25"` 或 `"method":"vector"` 切换单路；默认 `"hybrid"` 采用 RRF 合并去重，不调用 LLM。Python 入口为 `retrieval.keyword_search.search_by_keyword` 和 `retrieval.hybrid_search.hybrid_search`。

本接口不执行预算或否定属性硬过滤，与现有 /recall 的画像召回流程独立。缺失 BGE 模型时 hybrid/vector 返回 503，bm25 可独立使用。

真实本地模型接口检查：`python -m tools.check_search --output data/search/acceptance.json`。

实现细节和使用方式见 [基础文本搜索说明](docs/search.md)。

## 三列检索对比页面

启动后打开 http://127.0.0.1:8000/compare ，输入查询，分三列比较 BM25、Vector、Hybrid。支持下载本次 CSV 对比表及 JSON 原始结果，保留 /docs 现场调用能力。详见 [演示步骤](docs/search_demo.md)。

## Week 2 / Task 1–2

已实现 LLM JSON 需求理解与严格结构校验、同义查询扩展及 Multi Query Recall。新增 `POST /query/analyze`、`POST /query/rewrite`、`POST /search/multi`，不影响原 Week 1 接口。代码与离线测试通过，真实 LLM 验收需先配置本地服务与密钥。说明和演示步骤见 [Week 2 需求理解与改写](docs/week2_query.md)。

## Week 2 / Task 3

已实现属性硬过滤与 `POST /search/filtered`，在多查询候选融合后执行过滤，再截取 Top K。真实本地检索验收与 112 项测试通过；LLM 真实验收仍需配置。见 [属性过滤说明](docs/week2_filter.md)。

## Week 2 / Task 4

新增 `POST /search/rerank`：Hybrid Top 50 经本地 BGE 交叉编码器重排得到 Top 10，同次请求返回重排前后对比。支持接入属性过滤。安装与验收见 [重排说明](docs/week2_rerank.md)。

## Week 2 / Task 5

新增 `POST /product/ask`：按商品 ID 检索知识片段，LLM 生成带来源引用的回答。无依据时拒答，支持无密钥的 extractive 资料展示。128 项测试通过，真实 LLM 尚待配置验收。见 [Product RAG 和讨论提纲](docs/week2_product_rag.md)。
