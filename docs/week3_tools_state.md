# Week 3 Task 1–2：业务工具与共享状态

## 完成内容

2026-10-07 实现七个业务工具、工具注册表、请求级 AgentState 和固定顺序演示。现有 Week 2 API 保留。全项目 180 项测试通过，其中新增 11 项覆盖工具契约、错误分支、状态隔离、序列化和过滤顺序。

本文记录Task 1–2的基础设施。后续Task 3已新增受约束LLM规划、检索方式选择与结果校验，见 [Task 3说明](week3_planning.md)；Task 4已加入有限条件补搜，见 [路由说明](week3_routing.md)；Task 5已实现文件保存的模拟画像与偏好排序，见 [用户记忆说明](week3_memory.md)；尚不自动从对话更新画像。固定流程的理解与改写仍复用 Week 2 函数；工具历史只记录七个业务工具的实际调用。

## 对照培养计划复核

2026-10-07 再次对照 Task 1–2 要求逐项核验，两项任务均已完成。

| 要求 | 实现与本次结果 |
| --- | --- |
| Task 1：七个业务工具 | search_products、vector_search、get_product_detail、filter_products、rerank_products、get_user_profile、search_product_knowledge 均通过统一入口真实执行成功 |
| Task 2：八个必需字段 | query、user_id、intent、user_profile、candidates、results、tool_history、retry_count 全部具备 |
| 状态协作 | 固定流程成功，候选209 → 过滤68 → 重排50 → 返回10；硬条件检查及JSON往返通过 |
| 回归 | 全项目180项测试通过，包含状态隔离、失败保留历史与过滤顺序 |

本地复核原始记录：[week3_task12_review.json](../tmp/week3_task12_review.json)。本次未调用外部LLM。Task 3受约束规划已完成；Task 4条件路由已完成；Task 5模拟画像与综合排序已完成；自动学习和对话长期记忆不在当前范围。

## Agent State 是什么

Agent State 是一次任务的共享工作记录。理解模块写入 intent，召回模块写入 candidates，过滤模块写入 filtered_candidates，重排模块写入 results；tool_history 记录工具做过什么，status 标识任务进行到何种状态。后续模块因此能读取之前的结果，不必重新猜测或重复计算。

例如用户提出“100元以内的无涂层不锈钢奶锅”：query 保存原话，intent 保存预算与属性条件，candidates 保存209个召回候选，filtered_candidates 保存68个合格候选，results 保存最终10个商品。本次画像读取、4次搜索、过滤与重排形成7条工具历史。

状态由程序按工具结果更新，模型不会自动管理它。当前每次请求有独立状态，不跨会话记住用户；保存成JSON只是快照能力，不代表已经实现长期Memory。原固定Task 1–2流程不补搜；计划流程的Task 4已实现最多2轮补搜，retry_count记录实际轮数。文件画像跨请求可读取，AgentState仍按请求隔离。

## 实施步骤与职责

1. 工具封装：`tools/agent_tools.py` 复用现有检索、过滤、重排和知识库模块，无需复制算法。
2. 输入输出校验：Pydantic 输入模型拒绝未知字段与非法参数；输出模型检查数据形状和数量。模型、索引不可用会返回明确失败，不静默降级。
3. 注册表：`REGISTRY.describe()` 列出工具、输入 Schema、统一输出 Schema 和具体 data Schema；`REGISTRY.invoke()` 只执行注册工具。
4. 共享状态：`agent/state.py` 保存查询、意图、改写、画像、各阶段候选、结果和工具历史，支持 JSON 保存与恢复。
5. 状态更新：工具成功后按显式 target 更新状态；失败保留已有阶段数据，写入错误并停止。历史记录参数摘要、耗时、数量和错误代码，商品参数只记录前20个 ID 与总数，不重复写全文。
6. 固定联调：`agent/pipeline.py` 串联理解、画像读取、改写、多查询召回、RRF 融合、过滤与重排。
7. 验证：自动化测试检查边界；演示使用真实本地模型检查工具之间的实际协作。

## 七个工具

| 名称 | 主要参数 | data 内容 |
| --- | --- | --- |
| search_products | query、method=bm25/hybrid、top_k（1–1000，默认50） | results、returned_count、method |
| vector_search | query、top_k（1–1000，默认50） | results、returned_count、method |
| get_product_detail | product_id | product |
| filter_products | products、ready 状态的 intent | results、before、after、returned_count |
| rerank_products | query、最多50个唯一 products、top_k（1–50，默认10） | results、input_count、returned_count |
| get_user_profile | user_id | user_profile |
| search_product_knowledge | product_id、question、candidate_k、top_k、rerank | sources、candidates、pipeline、index |

知识工具默认增强检索，candidate_k=20、top_k=4、rerank=true，仅返回证据和来源，不调用生成 LLM。用户画像从现有 users.csv 独立读取，不初始化双塔，也不改变最终排序。商品与画像返回副本，避免修改缓存数据。

统一响应为 status=success/failed、data、warnings、error。空检索为成功；失败代码包括 unknown_tool、invalid_arguments、not_found、model_unavailable、data_unavailable、invalid_data、execution_failed。错误不包含内部异常全文或认证信息。输出格式错误也会失败，不更新目标状态。

## 本地运行

在项目根目录 PowerShell 执行：

```powershell
$env:OMP_NUM_THREADS = "4"
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m tools.check_week3 --list-tools
.\.venv\Scripts\python.exe -m tools.check_week3 --user-id U0001 --output tmp/week3_state_demo.json
```

默认查询“100元以内的无涂层不锈钢奶锅”，mode=rules，不调用外部 LLM。不需要画像时省略 --user-id。输出为状态、意图、改写查询、数量、调用历史和最终商品；--output 保存完整 AgentState。失败退出码为1，澄清与范围外正常返回对应状态。

如需真实 LLM 意图解析，显式执行以下命令，会产生提供方 API 用量：

```powershell
.\.venv\Scripts\python.exe -m tools.check_week3 --mode llm --query "100元以内给宝宝做辅食的锅，不要涂层" --output tmp/week3_llm_state.json
```

不启用 auto 模式，LLM 失败不会自动退回规则。原口语查询在规则模式可能返回 clarify，应改用默认明确查询。

## 程序调用

```python
from agent.state import AgentState
from tools.agent_tools import REGISTRY

state = AgentState(query="宝宝辅食奶锅", status="running")
result = REGISTRY.invoke(
    "search_products",
    {"query": state.query, "method": "bm25", "top_k": 10},
    state=state,
    target="candidates",
)
print(result.model_dump())
print(state.model_dump_json(indent=2))
restored = AgentState.model_validate_json(state.model_dump_json())
```

state 与 target 可省略，独立工具调用不需要 AgentState。支持的 target 为 candidates、filtered_candidates、results、user_profile；调用方必须选择匹配的目标。终态 completed/clarify/out_of_scope/failed 不再接受工具调用，下一请求创建新状态。

## 状态与执行顺序

AgentState 包含 query、user_id、intent、rewritten_queries、user_profile、candidates、filtered_candidates、results、tool_history、retry_count、status、warnings、error。各实例有独立容器，retry_count 初始0，不持久化到数据库。

固定演示顺序：

```text
初始化 → 理解意图 → 可选读取画像 → 查询改写
       → 每条查询Hybrid召回150个 → RRF融合全部已召回候选并去重
       → 属性硬过滤 → 取最多50个合格候选重排 → Top K
```

候选数可随目录与解析变化。意图为 clarify/out_of_scope 时不调用搜索；零合格候选返回 completed 与空结果，不放宽条件。后续工具失败会保留此前意图、候选、画像和历史。模型仍遵循现有本地资源加载规则。

## 验证结果

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_week3_tools.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

真实本地规则流程实测：209 个去重候选 → 68 个合格候选 → 50 个重排 → 10 个结果；7 次调用（1次画像、4次搜索、1次过滤、1次重排）。逐条检查最终商品的品类、预算、材质和涂层条件，状态 JSON 往返恢复通过。独立向量工具和增强知识工具另做真实本地检查。

完整状态见 `tmp/week3_state_demo.json`，验收摘要见 `tmp/week3_acceptance.json`。这些是本地运行产物，不作为自动提交内容。本次验收不调用外部 LLM；LLM 语义效果继续参考 Week 2 真实记录，不将本地规则运行描述为真实 LLM 验收。

测试还验证：合格商品位于60个不合格商品之后仍可入选；70个合格候选只取50个重排；工具失败保留部分召回证据；画像加载不改变结果排序；无效工具输出不覆盖原状态。
