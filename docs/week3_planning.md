# Week 3 Task 3：Agent Planning

## 完成状态

2026-10-07 完成受约束的六步规划、规则备用、计划执行、步骤记录及最终结果校验。全项目190项测试通过，其中Task 3新增10项。现有Week 2 API、Task 1–2工具与原固定流程入口保持兼容。

这是受约束的规划：LLM选择允许的检索方式，并填写六步任务计划；程序决定允许的动作和依赖顺序。后续Task 4已加入有限条件补搜，见 [条件路由说明](week3_routing.md)；Task 5已加入文件模拟画像与综合排序，见 [用户记忆说明](week3_memory.md)；自由重规划和自动对话记忆不在当前范围。六步模板不会自由增删。

## 实施步骤与解释

1. `agent/planner.py` 定义 PlanStep、PlanBody、TaskPlan：计划描述“要做什么”，不包含商品ID、价格限制等凭空生成的执行参数。
2. generate_plan先接收原始Query与是否有用户ID；rules生成标准Hybrid计划，llm调用现有配置生成JSON计划。Pydantic和依赖校验拦截缺步骤、乱序、未知动作、非法跳过和错误画像条件，不通过则不搜索。
3. AgentState增加plan、step_history、validation_report。旧状态JSON无需新增字段也可加载；各请求的步骤记录互不共享。
4. `agent/planned_pipeline.py` 根据动作执行意图理解、画像读取、改写召回、硬过滤、重排与校验；调用现有工具注册表并保留tool_history。
5. validate_results检查结果数量、唯一ID、过滤候选与重排池成员关系，再用当前目录检查硬条件和事实字段一致性。校验失败清空最终results，诊断放在validation_report.rejected_results；不能把这些诊断商品当作可推荐结果。目录不可用时也停止返回。
6. CLI先打印计划并立即刷新输出，再运行步骤和打印最终状态；也可只生成计划。

## 与共享状态的关系

Task 3使用并扩展Task 2的同一个AgentState：plan保存要执行的任务，step_history保存各步骤进度，tool_history保存实际调用，validation_report保存最终校验结论。results中的单个商品记录只是状态的一部分，完整状态还包含用户需求、意图、画像、候选和计划。

Task 4已完成：搜索与过滤步骤可能重复执行，新增路由与轮次记录。Task 5已完成文件模拟画像与偏好综合排序，不自动从对话学习。

## 六步任务

| 名称 | action | 执行内容 |
| --- | --- | --- |
| Understand user intent | understand | 复用结构化理解，确认品类与硬条件 |
| Load user preference | load_profile | 有用户ID时读取画像；无ID时跳过 |
| Search candidates | search | 受控改写，每查询150个候选，再RRF融合去重 |
| Filter products | filter | 对全部融合候选执行硬过滤 |
| Rerank | rerank | 最多50个合格候选重排，返回Top K |
| Validate result | validate | 对照候选来源与当前目录进行最终检查 |

计划中的检索method为bm25/hybrid/vector，只在search步骤填写；其它步骤为null。llm可以选择检索方式，rules固定hybrid。执行器将vector映射到vector_search，其余映射到search_products；不会执行任意函数名。

计划source为rules或llm-json-validated。LLM解析失败不会自动退回rules。规划模式与理解模式独立：规划用LLM也可以让理解用规则，完整LLM演示应同时设置两者为llm。

## 本地展示

在项目根目录PowerShell运行：

```powershell
$env:OMP_NUM_THREADS = "4"
$env:PYTHONIOENCODING = "utf-8"
# 只展示规则计划，不搜索，不加载用户画像
.\.venv\Scripts\python.exe -m tools.check_week3 --plan-only --user-id U0001
# 先展示计划，再执行真实本地模型流程
.\.venv\Scripts\python.exe -m tools.check_week3 --planned --user-id U0001 --output tmp/week3_planning_rules.json
```

省略--user-id时第二步标为跳过。默认是规则规划＋规则理解，示例查询为“100元以内的无涂层不锈钢奶锅”。原有不带--planned的命令仍运行Task 1–2固定流程。

真实LLM演示会产生提供方API用量：

```powershell
.\.venv\Scripts\python.exe -m tools.check_week3 --plan-only --planner-mode llm --user-id U0001 --query "帮我找一个100元以内给宝宝做辅食用的锅" --output tmp/week3_planning_llm_plan_only.json
.\.venv\Scripts\python.exe -m tools.check_week3 --planned --planner-mode llm --mode llm --user-id U0001 --query "帮我找一个100元以内给宝宝做辅食用的锅" --output tmp/week3_planning_llm_pipeline.json
```

plan-only的status为initialized：计划已生成，尚未执行；步骤仍为pending，tool_history为空，不应说成搜索已经完成。完整执行中每步为pending/running/completed/skipped/failed。澄清、范围外或失败时，后续步骤标记skipped；零合格候选只跳过重排，校验空结果并正常结束。

## 程序入口与状态

```python
from agent.planned_pipeline import run_planned_pipeline
state = run_planned_pipeline(
    "100元以内的无涂层不锈钢奶锅",
    user_id="U0001",
    planner_mode="rules",
    mode="rules",
    on_plan=lambda plan: print(plan.model_dump_json(indent=2), flush=True),
)
print(state.status)
print(state.validation_report)
```

step_history记录任务步骤，tool_history记录实际工具调用；一次search步骤可以包含多次搜索调用。理解和改写仍是内部函数，不冒充已注册业务工具。retry_count仍为0。

## 验收证据

- 规则规划＋真实本地模型：209个候选 → 68个合格候选 → 重排50个 → 返回10个；六步全部completed，最终校验及状态JSON往返通过。[状态记录](../tmp/week3_planning_rules.json)
- 真实LLM plan-only：source=llm-json-validated、选择hybrid、工具调用0次。[只生成计划记录](../tmp/week3_planning_llm_plan_only.json)
- 真实LLM规划＋理解＋本地检索重排：270个候选 → 83个合格候选 → 重排50个 → 返回10个；六步全部completed，validation_report.passed=true。[完整真实记录](../tmp/week3_planning_llm_pipeline.json)

以上数量是本次实测，后续模型输出及数据变更可能改变候选数。原始记录在本地tmp目录，不含配置密钥，不自动提交。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_week3_planning.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

测试覆盖计划依赖、画像条件、非法JSON/动作/跳过、模型不可用、三种检索方式、澄清/范围外/空结果/工具失败、候选外及重复结果、旧价格与涂层违规、重排池边界、校验资源不可用、旧状态兼容和状态隔离。结果校验能检查程序可表达的事实与硬条件，不证明商品相关性、宝宝适用性或RAG语义正确性。
