# Agent 检查点与断点恢复

文字搜索的六阶段计划现在支持自动持久保存和手动恢复。任务数据库位于 `data/agent_tasks/tasks.sqlite3`，不提交 GitHub，不含 API Key；任务中包含用户查询、画像及候选，请按本地用户数据管理。

## 实现方式

`agent/checkpoint.py` 使用 SQLite 事务保存任务、状态和执行上下文。计划与成功的意图理解会保存；每个完成阶段保存下一阶段游标、分析结果、各路召回、路由标识和已执行查询集合。恢复先跳过这些完成阶段。

阶段内部的成功工具调用也逐项保存，包括经过校验的参数摘要和返回结果。若搜索、数量补搜或质量补搜中断，恢复从该阶段边界开始，只重建阶段内的控制流程；成功调用读取保存结果，失败或尚未执行的调用才真正执行。这样可以重建 RRF 各路候选，让加深召回替换浅层结果，并保证补搜次数不重复累计。失败工具历史保留。

`AgentState.status` 继续使用原状态。任务的 `execution_status` 单独表示 pending、running、interrupted、failed、blocked、completed、clarify 或 out_of_scope，不改变现有状态 JSON。进程退出后，通过原执行进程是否仍存活判断中断；恢复使用事务独占领取任务，禁止同时恢复同一任务。

恢复前核对检查点版本、执行相关代码、商品目录、用户画像、索引和模型资源，以及 LLM 提供商、模型、地址和请求选项。变化时返回 409 并提示重新开始。密钥不保存、不参与指纹，轮换密钥本身不影响恢复。

## 客户端使用

1. 打开 http://localhost:8000/，输入需求并搜索。页面提交前生成并保存任务 ID。
2. “任务进度与恢复”显示任务编号、保存调用数、停止位置和阶段进度，也支持粘贴任务编号；“读取进度”可以在执行时使用。
3. 网络响应丢失时先读取进度：任务可能仍在服务器执行，不必重新搜索。刷新页面也会读取最后一个任务。
4. 执行失败或服务重启后，任务可恢复时显示“继续执行”；点击后复用检查点继续。
5. 若目录或配置变化，按提示点击“开始新需求”。该按钮清除浏览器的任务绑定，不删除历史数据库。

澄清和范围外是业务结束状态，不是中断。澄清沿用原有内存会话，补充后创建新任务；服务器重启后的追问会话仍需重新开始。本功能不持久保存追问会话，不自动恢复后台任务。

## 接口与命令

- `POST /agent/search`：原字段保留，新增可选 `request_id`（32位小写十六进制 UUID）。同一 ID、同一请求返回原任务；不同请求返回 409。未传时服务端生成任务 ID。
- `GET /agent/tasks/{task_id}`：读取状态和进度，不执行工具。
- `POST /agent/tasks/{task_id}/resume`：按保存的请求及模型恢复，不允许覆盖条件。完成任务直接返回保存结果。
- 搜索、查询与恢复响应包含 `task_id`、`execution_status`、`resumable`、`saved_operations`。

在项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m tools.check_week3 --planned --mode rules --planner-mode rules --query "100元以内的无涂层不锈钢奶锅"
.\.venv\Scripts\python.exe -m tools.check_week3 --task-status TASK_ID
.\.venv\Scripts\python.exe -m tools.check_week3 --resume TASK_ID --output tmp/week3_resumed.json
```

计划模式自动保存。原固定流程与 `--plan-only` 保留原行为。

## 验收

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --test tests/checkpoint_ui.test.cjs tests/voice.test.cjs tests/image.test.cjs
.\.venv\Scripts\python.exe -m tools.check_checkpoint
```

最后一条命令仅结束独立测试工作进程，不关闭当前客户端服务、不改变网络设置。它使用真实本地 BGE 模型，不调用外部 LLM，分别在正常搜索和数量补搜中途退出，再用新进程恢复。断言已保存工具没有重复调用，结果通过校验。实际记录保存到 `tmp/week3_checkpoint_acceptance.json`；测试数据库保存在已忽略的本地目录。

自动测试另外覆盖质量补搜、成功工具去重、失败调用重试、历史保留、配置变化、任务独占、重复提交和客户端恢复按钮。正常测试返回10个商品；5元预算案例用完2轮补搜后返回0个，不放宽预算，也不声称全库没有合格商品。

外部 API 处理后若响应丢失，成功结果未能保存，则该调用可能再次执行并计费；本系统不承诺供应商端恰好调用一次。实际 API 断网路径采用故障注入测试，本次真实进程恢复验收采用规则理解与本地模型。

2026-10-11 验证：全项目 Python 回归282项通过，JavaScript 回归15项通过；localhost:8000 实际页面与任务查询接口检查通过。上述两个真实本地模型进程恢复案例均通过，无外部 LLM 调用。
