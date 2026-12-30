# 选物 · 母婴电商智能导购 Agent

**[打开在线交互演示 ↗](https://ray-1129.github.io/search-n-rec-agent-demo/)** · 无需登录、安装或 API Key。试试「调整预算」或「更换材质」，观察候选数量和推荐清单的变化。演示使用固定评测回放与模拟商品，不调用实时模型。

用户用一句话说出预算、品类和材质，选物会筛选商品、展示推荐结果，并支持多轮修改需求。选中商品后，可以查阅带来源的回答，也可以把推荐清单导出为 Word。

[界面演示](#界面演示) · [系统架构](#系统架构) · [已完成功能](#已完成功能) · [快速启动](#快速启动) · [优化与评测](#优化与评测) · [测试](#测试) · [待完成事项](#待完成事项)

## 界面演示

> 用户输入「200 元以内的玻璃奶瓶」

系统推荐了 **5 款玻璃奶瓶**，价格从 **45.54 元到 195.94 元**。用户可以直接比较品牌、容量和价格，或点击「下载推荐清单 Word」保存结果。

![选物推荐结果，展示五款预算内的玻璃奶瓶及 Word 下载入口](docs/figures/search-results.png)

### 这些商品是怎么选出来的？

系统先找出 **207** 个候选，按预算和材质等条件筛到 **153** 个，再从通过筛选的候选中取前 50 个重排，最终返回 **5** 个。页面展示每一步的执行状态，方便核对系统有没有理解错需求。

![搜索过程，展示识别出的预算、材质、候选数量和六步执行计划](docs/figures/search-plan.png)

两张截图均由[项目前端](backend/static/agent.html)回放[固定评测用例 AE015](data/evaluation/agent_task3/v2/AE015.events.jsonl)生成，使用模拟商品。截图展示该次评测结果，页面中的 Word 按钮仅展示导出入口。

### 工程成果

| 关注点 | 实验结果 | 验证范围 |
| --- | --- | --- |
| 相关商品能否排得更靠前 | NDCG@10 从 **0.5294** 提升到 **0.7292** | [100 条固定查询](data/evaluation/search_task2/formal_20261018/report.md)，比较 BM25 与混合召回加重排，候选深度也有变化 |
| 检索与重排能否更快 | 平均耗时 **3.91 秒 → 2.66 秒**，降低 **32.06%** | [本地 CPU 优化实验](data/search/rerank_optimization_nospin_20261022/report.md)，预热后串行运行，无结果缓存，不含外部 LLM |
| 多轮修改和异常处理是否符合预期 | 任务通过数 **44/50 → 50/50** | [两版配对评测](docs/agent_task3_evaluation.md)，修复 1 个材质修改案例和 5 个故障回答字段案例 |

当前为**可运行的工程原型**。以上结果来自固定数据集，真实用户效果和生产并发能力仍待验证。详见[功能状态与验收边界](docs/project_status.md)。

## 系统架构

下图展示文字导购主流程。用户修改条件时，系统结合对话上下文重新理解需求。明确的预算和材质优先于历史偏好。

```mermaid
flowchart TD
    UI["浏览器 · 输入需求或补充条件"] --> API["FastAPI · 身份校验与安全检查"]
    API --> A["Agent · 需求理解与受约束规划"]
    A -->|信息不足，追问用户| UI
    A <-->|对话、偏好与任务检查点| DB[("SQLite")]
    A -->|查询改写| B["BM25 关键词召回"]
    A -->|查询改写| V["BGE + FAISS 语义召回"]
    B --> F["RRF 融合去重 · 属性硬过滤"]
    V --> F
    F --> R["BGE 重排 · 可选个性化排序"]
    R --> Q["校验商品来源、条件与证据"]
    Q -.->|证据不足时有限补搜| A
    Q --> P["推荐结果"]
    P -->|选定商品| K["商品知识问答 · 引用原文"]
    P -->|已完成任务| W["导出 Word 推荐清单"]
    classDef main fill:#e5f5ee,stroke:#197455,color:#163d31
    class A,F,P main
```

| 技术问题 | 实现入口 |
| --- | --- |
| 什么时候追问、补搜或停止？ | [需求澄清](agent/clarification.py) · [计划执行](agent/planned_pipeline.py) · [条件路由](agent/routing.py) |
| 如何加速召回和重排？ | [检索实现](retrieval/) · [Redis 可选缓存](docs/task5_redis.md) · [ONNX 可选推理](docs/rerank_inference_optimization.md) |
| 图片、问答和导出如何接入？ | [图片识别与目标确认](backend/image_search.py) · [商品 RAG](backend/product_rag.py) · [清单导出](backend/recommendation_export.py) |

## 已完成功能

| 功能 | 实现与说明 |
| --- | --- |
| 搜索与排序 | BM25、BGE/FAISS 向量检索、RRF 混合召回、多查询去重、属性硬过滤、BGE Reranker；文字主目录为 20,000 条模拟商品。 |
| 需求理解与规划 | LLM 结构化输出与严格校验、规则解析、受控查询改写、七个业务工具、请求级状态、六步计划和有限数量/质量补搜。 |
| 个性化推荐 | 双塔画像召回、偏好与相关性综合排序；当前明确条件优先于历史偏好。模拟画像实验不代表真实用户效果。 |
| 商品知识问答 | 商品范围内检索、证据重排、带引用回答和证据不足处理；支持模拟知识与独立真实商品资料。 |
| 账户与记忆 | 注册登录、用户隔离、SQLite 聊天及任务持久化、偏好确认/删除/暂停、后台动态记忆学习。 |
| 交互与恢复 | 模糊需求追问、模型选择、浏览器语音听写、执行进度查询、检查点与手动断点恢复。 |
| 图片辅助检索 | 图文联合输入、多目标选择、冲突确认、相似候选及规格匹配；真实目录为 10 款奶瓶、10 款炒锅、10 款奶锅。相似候选不证明同款。 |
| API 与安全 | 搜索、推荐、多轮聊天、商品详情及运行指标；Cookie 登录、CSRF、独立安全分类、工具权限和公开字段投影。 |
| 推荐清单导出 | 从已完成任务导出最多 10 件商品的 Word，保留顺序、事实推荐理由、规格及可用图片；缺图明确标记。 |
| 评测与缓存 | 冻结搜索评测、Agent 配对实验、RAG 评测、Redis 召回/重排缓存和可选 ONNX 推理。 |

## 快速启动

使用 Python 3.12；本地验证版本为 3.12.7。下列命令以 Windows PowerShell 为例。

```powershell
git clone https://github.com/Ray-1129/search-n-rec-agent.git
cd search-n-rec-agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

macOS / Linux 使用 `python3.12 -m venv .venv`，后续 Python 路径换成 `.venv/bin/python`。

启动后访问 [API 文档](http://127.0.0.1:8000/docs)与 [健康检查](http://127.0.0.1:8000/health)。健康检查只确认应用可响应，不检查模型或外部服务是否就绪。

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

离线 Python 检索与规则解析可不调用 LLM；Web 安全检查仍依赖已配置模型，因此 `rules` 不是完全离线的 Web 模式。模型不可用时会阻止搜索。云端理解、问答和视觉识别会产生 API 用量。

首页需先注册并登录。自动记忆学习另开终端执行 `python -m tools.memory_worker`。Redis 默认关闭，配置见[缓存说明](docs/task5_redis.md)。环境变量模板见 [.env.example](.env.example)；账户、缓存等配置须按注释设置为进程环境变量。

## 主要接口

| 接口 | 用途 |
| --- | --- |
| `POST /agent/search` | 搜索、澄清及任务执行。 |
| `POST /agent/recommend` | 复用搜索管线进行个性化推荐。 |
| `POST /agent/chat` | 持久化多轮购物对话。 |
| `GET /agent/tasks/{task_id}` | 查询任务与执行进度。 |
| `POST /agent/tasks/{task_id}/resume` | 恢复可继续的任务。 |
| `POST /agent/tasks/{task_id}/recommendations.docx` | 下载当前任务的推荐清单。 |
| `GET /product/{product_id}` | 公开字段的商品详情。 |
| `POST /product/ask`、`POST /rag/ask` | 指定商品的知识检索和问答。 |
| `POST /agent/image/recognize`、`POST /agent/image/resolve` | 图片分析与服务端确认。 |
| `GET /metrics` | 当前进程的 JSON 运行指标。 |
| `GET /health` | 应用存活检查。 |

业务接口要求登录；JSON 写请求需要 `X-CSRF-Token`。完整调用示例见[后端接口说明](docs/task4_backend.md)和[多模态接口](docs/image_multimodal.md)。部分早期实验 HTTP 入口已被安全中间件关闭，复现实验使用对应 Python 工具，不能仅凭 OpenAPI 路由列表判断可访问性。

## 优化与评测

### 搜索效果

2026-10-18，冻结数据集的 100 条查询完成四路共 400 组真实本地检索：

| 方法 | Recall@10 | MRR@10 | NDCG@10 |
| --- | ---: | ---: | ---: |
| BM25 | 0.2434 | 0.5960 | 0.5294 |
| Vector | 0.2967 | 0.7009 | 0.6367 |
| Hybrid | 0.2924 | 0.7305 | 0.6290 |
| Hybrid + Rerank | 0.3562 | 0.7693 | 0.7292 |

数据集为模拟商品、AI 建议后经用户确认的 3,208 个标签；Recall 分母是候选池中的已标注正例。两条 Hybrid 路线候选深度不同，因此差值包含召回深度与重排共同影响。详见[正式报告](data/evaluation/search_task2/formal_20261018/report.md)。

新增中英文混合查询后，扩展草稿共 120 题、3,825 个判断；新增 20 题的 617 个标签仍待审核，状态为 **DRAFT_NOT_GOLDEN**，不能替代已发布版本。见[草稿质量报告](data/evaluation/search_v2/quality_report.json)和[审核清单](data/evaluation/search_v2/review_batch_6.md)。

### 推理性能优化

2026-10-22，同条件原 100 题各跑 3 轮：无结果缓存的平均耗时 **3910.69 → 2656.93 ms（下降 32.06%）**，P95 **4371.77 → 2996.30 ms**，三项总体质量指标相同。采用 ONNX FP32 图融合、CPU 参数优化和关闭 ORT 空闲自旋。

平均低于 3 秒的阶段目标已完成，**平均不超过 2 秒的目标尚未完成**。该结果为本地预热串行检索与重排，不包括完整 Agent 的外部 LLM、冷启动和并发排队。默认后端仍为 Torch，ONNX 需显式准备和启用；INT8 未启用。Redis 命中性能独立报告，不能替代无缓存验收。见[配置与限制](docs/rerank_inference_optimization.md)和[完整报告](data/search/rerank_optimization_nospin_20261022/report.md)。

### Agent 与 RAG 验证

- 固定 50 条 Agent 用例的两版配对运行，任务成功率由 44/50 提升至 50/50，工具调用准确率由 99.65% 提升至 100%。每例每版本仅运行一次，不能据此推断生产稳定性，见[Agent 报告](docs/agent_task3_evaluation.md)。
- RAG 已冻结 20 件商品、140 份知识原文和 60 道标准题。切片实验与重排配对实验已记录，生成答案的自动评分待人工复核；已使用的保留集不能作为新的独立验收集，见[切片实验](docs/product_rag_chunk_e2e_report.md)和[重排评测](docs/product_rag_rerank_evaluation.md)。

## 测试

安装基础依赖后，再安装测试依赖。完整模型分支测试还需前述 `requirements-embedding.txt`（CI 同样安装这些依赖，但不下载模型权重）。Python 回归使用 unittest；页面行为测试使用 Node.js 内置测试运行器。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --test tests/account_ui.test.cjs tests/checkpoint_ui.test.cjs tests/voice.test.cjs tests/image.test.cjs
.\.venv\Scripts\python.exe -m pip check
```

2026-10-22 本地全量回归：**458 项 Python、35 项 JavaScript 全部通过**，`pip check` 通过。详细记录见[项目状态](docs/project_status.md)。自动化回归使用离线替身覆盖外部模型分支，不等于真实云服务验收。真实模型准备、付费 LLM 调用与性能实验须按对应文档单独执行。

## 项目结构

| 路径 | 职责 |
| --- | --- |
| `main.py`、`backend/` | FastAPI 入口、身份/安全中间件、接口和用户页面。 |
| `agent/` | 需求理解、规划执行、账户、记忆、检查点与推荐文档生成。 |
| `retrieval/`、`ranking/` | 检索、过滤、双塔、缓存、Torch/ONNX 重排。 |
| `rag/` | 商品知识处理、检索和引用回答。 |
| `evaluation/`、`tools/` | 数据集、评测、资源准备、验收和性能工具。 |
| `tests/` | Python 回归及 JavaScript 页面行为测试。 |
| `data/` | 可提交的商品数据、冻结评测与实验记录；私有数据库除外。 |
| `docs/` | 功能、配置、实验依据与限制。 |
| `models/` | 已跟踪的双塔产物；大型模型及索引需本地准备。 |

## 待完成事项

1. 审核扩展数据集新增标签，完成后再按发布流程冻结；当前保留草稿状态。
2. 继续优化无缓存推理至平均不超过 2 秒，并验证冷启动、内存及并发负载。
3. 增加独立人工相关性、RAG 答案、真实用户偏好和多模态场景验收。
4. 完善生产部署、集中观测、备份恢复和跨环境验证；目前不是完整生产交付。
5. 自由动态重规划尚未实现；当前为受约束六步规划与有限补搜。

## 文档导航

- 使用与后端：[账户](docs/accounts.md)、[后端 API](docs/task4_backend.md)、[模型配置](docs/agent_models.md)、[安全模块](docs/agent_safety.md)。
- 个性化与交互：[动态记忆](docs/dynamic-memory.md)、[澄清交互](docs/clarification.md)、[任务恢复](docs/checkpoint_resume.md)、[语音输入](docs/voice_input.md)。
- 商品能力：[检索](docs/search.md)、[向量模型](docs/embedding_search.md)、[画像召回](docs/retrieval.md)、[商品知识](docs/enriched_product_rag.md)、[多模态](docs/image_multimodal.md)、[Word 导出](docs/recommendation_word_export.md)。
- 优化与评测：[推理优化](docs/rerank_inference_optimization.md)、[Agent 评测](docs/agent_task3_evaluation.md)、[模型比较](docs/model_comparison.md)、[RAG 标注流程](docs/product_rag_golden.md)。
- 工程维护：[贡献指南](CONTRIBUTING.md)、[安全说明](SECURITY.md)、[变更记录](CHANGELOG.md)。

## 数据与许可

文字主目录、演示画像与业务指标为模拟数据；真实商品资料独立保存并保留来源。不要将演示指标理解为真实交易效果。私有聊天、账户、上传照片、API 密钥和本地缓存不应提交到仓库。

仓库目前未指定开源许可证；第三方模型、图片和商品资料按各自授权使用。公开发布或分发前需由项目所有者确定代码许可及第三方资料使用范围。
