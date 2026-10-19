# Task 4：FastAPI Backend

本阶段补齐五个指定接口。已有搜索页面保持原有行为；持续聊天能力通过 API 提供，没有新增聊天页面。

## 启动与接口

在项目根目录执行：

```powershell
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

访问 `http://127.0.0.1:8000/docs` 查看请求与响应 Schema。默认模式为 `llm`，需要现有 `.env.local` 模型配置及检索资源。`rules` 仅替换需求理解/规划，安全检查仍使用真实模型；它不是完全离线运行模式。动态记忆提取沿用独立的 `python -m tools.memory_worker`。

| 接口 | 请求 | 返回与行为 |
|---|---|---|
| POST `/agent/search` | 原有 `query`、模式、模型、`top_k`、请求及会话标识 | 原有搜索、澄清、任务状态、商品与记忆解释；增加公开响应 Schema，保留扩展字段 |
| POST `/agent/recommend` | 必填 `query`，可选 `mode`、`llm_model`、`planner_mode`、`top_k`、`request_id`、`conversation_id`、`session_id` | 与搜索共享执行服务和个性化排序，支持澄清和幂等重放 |
| POST `/agent/chat` | 必填 `message`；可选 `chat_id`、`product_id`、`mode`、`llm_model`、`top_k` | `chat_id`、`turn`、`action`、`status`、答案、商品/证据及关联任务 |
| GET `/product/{product_id}` | 商品 ID | 公开商品详情；`synthetic` 区分模拟/真实目录，缺失字段为 null |
| GET `/metrics` | 无 | 当前进程请求、HTTP 错误、耗时与业务状态统计 |

所有五个接口都要求 Cookie 登录。POST 同时要求 `X-CSRF-Token` 和 `Content-Type: application/json`。新增接口不接受 `user_id`；原搜索兼容旧参数，但始终由服务器登录态覆盖身份。

## 设计

### 共享执行服务与推荐

`backend.agent_search.execute_search` 从路由函数中提取，搜索、推荐、聊天直接调用它，不通过内部 HTTP，也不复制检索管线。Task 3 的持久化任务、恢复、硬条件过滤、有限补搜、画像/动态记忆和安全检查都沿用现有实现。

推荐必须带需求，当前条件先做硬过滤，然后按既有相关性、偏好和业务特征排序。没有画像时仍能推荐。公开结果保留实际匹配的 `preference_reasons` 和有依据的 `answer`；内部评分特征由投影层移除。推荐是明确的业务入口，不是新增一套推荐算法。

### 持久多轮聊天

`agent.chat_store.ChatStore` 在账户数据库中增量创建 `shopping_chats` 表，不改动已有表。JSON 状态保存所有者、完整消息、当前有效需求、最近结果、选中商品、执行配置、购物 session 和成功关联任务。数据库在首次聊天时自动建表。

- `chat_id` 独立于搜索的临时 `conversation_id`、记忆的 `session_id`；搜索结束后聊天仍能继续，重启后未过期聊天可继续。
- 首轮默认 `llm/default/top_k=10`；后续省略配置时沿用原值，显式更改返回 409。
- 短句先补齐已有品类供规则解析，再替换预算/材质等冲突条件；切换品类重新开始需求，避免残留旧尺寸或材质。
- 聊天路由采用确定性的购物词/问答词识别。明确 `product_id` 优先，其次句中 ID、最近列表“第几款”、已选商品或唯一结果；歧义时追问。复杂指代可通过显式 `product_id` 消歧。
- 单进程使用固定 64 个锁分桶，避免无界创建锁。同一分桶并发返回 409，客户端可稍后重试；不同聊天偶尔也可能因分桶碰撞返回忙。
- 闲置 30 分钟返回 410；最多 20 个成功交流轮次，连续需求澄清最多 5 次。失败或拒绝不会提交新需求或增加轮次。
- 只在输出检查通过后保存聊天状态。失败响应如带 `task_id`，仍可调用已有任务查询/恢复接口；恢复任务不会自动覆盖聊天当前需求，后续聊天仍从最后成功状态继续。
- 最新 6 条消息用于上下文安全检查；完整消息保存在数据库。当前版本不提供聊天列表/删除的新 API。

### 商品问答与详情

模拟商品使用现有基础 Product RAG；`REAL_` 商品通过工具注册表从真实商品知识索引检索。两者复用 `rag.service.answer_from_sources` 的结构化生成和引用校验：引用必须来自返回证据，quote 必须是原文子串。真实商品不带模拟资料声明。

`llm` 模式生成带引用的回答；`rules` 模式仅返回证据，状态为 `evidence_only`，不把摘录当作已经验证的答案。证据不足返回 `insufficient_evidence`。引用验证可防止引用不存在的内容，但不等同于语义正确性的完全证明。

详情按 ID 前缀选择目录，统一公开 ID、名称、品类、品牌、价格、属性、来源名称/链接及 `synthetic`。真实目录的 `specs` 映射到公开 `attributes`。不臆造缺失字段，不输出成本、销量或内部排序数据；未知商品返回 404。

### 指标与安全边界

最外层 ASGI 指标中间件记录包括认证失败在内的请求。按方法和路由模板聚合，例如 `/product/{product_id}`，不使用真实 ID、查询文本、用户身份或任意 URL 作为标签。

每条记录包含 `requests`、`errors`、`average_ms`、`max_ms`、HTTP `statuses` 和 `agent_statuses`。业务 `failed` 可以出现在 HTTP 200 中，因此单独统计。排除 `/metrics` 本身；内存计数加锁，标明 `scope=process`、启动时间和运行时长，重启清零。

新商品路由接入现有 Auth/Safety 中间件；推荐和聊天接入 JSON 大小、内容类型、输入审核、输出审核和字段投影。所有者不匹配返回 404。指标只输出固定聚合字段，登录后可访问，不读取用户数据或调用模型。

## 调用示例（PowerShell）

```powershell
$base = 'http://127.0.0.1:8000'
$csrf = Invoke-RestMethod "$base/auth/csrf" -SessionVariable session
$headers = @{ 'X-CSRF-Token' = $csrf.csrf_token }
# 使用已经注册的测试账户；不要把真实密码提交到仓库。
$credentials = @{ username = 'your-test-user'; password = 'your-test-password' } | ConvertTo-Json
$login = Invoke-RestMethod "$base/auth/login" -Method Post -WebSession $session -Headers $headers -ContentType 'application/json' -Body $credentials
$headers['X-CSRF-Token'] = $login.csrf_token

function Post-Json($path, $payload) {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($payload | ConvertTo-Json -Depth 10))
    Invoke-RestMethod "$base$path" -Method Post -WebSession $session -Headers $headers -ContentType 'application/json' -Body $bytes
}

$search = Post-Json '/agent/search' @{ query = '200元以内的不锈钢奶锅' }
$recommend = Post-Json '/agent/recommend' @{ query = '200元以内的不锈钢奶锅'; top_k = 5 }
$chat = Post-Json '/agent/chat' @{ message = '200元以内的不锈钢奶锅'; top_k = 5 }
$chat = Post-Json '/agent/chat' @{ chat_id = $chat.chat_id; message = '预算改成150元' }
# 有结果时，可使用最近结果序号；也可显式传 product_id。
$answer = Post-Json '/agent/chat' @{ chat_id = $chat.chat_id; message = '第一款的材质是什么' }
$detail = Invoke-RestMethod "$base/product/SIM0017601" -WebSession $session
$metrics = Invoke-RestMethod "$base/metrics" -WebSession $session
```

典型聊天响应（省略执行元数据）：

```json
{
  "chat_id": "32位十六进制标识",
  "turn": 2,
  "action": "search",
  "status": "completed",
  "results": [],
  "answer": "有依据的结果说明",
  "task_id": "关联任务标识"
}
```

状态与错误：401 未登录；403 CSRF/权限/输出审核失败；404 商品或所属会话不存在；409 配置、并发或轮数冲突；410 会话过期；413 超过 64 KiB；415 非 JSON；422 参数无效；502 模型输出/引用校验失败；503 模型、安全服务、存储或索引不可用。输入安全拒绝也可能按原 Agent 契约返回 HTTP 200 + `status=blocked`，应同时检查 HTTP 与业务状态。

## 验证

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p test_task4_backend.py
.venv\Scripts\python.exe -m tools.task4_smoke --output tmp/task4-live.json
```

自动测试使用临时 SQLite、模拟安全/模型及小型检索夹具，覆盖契约、认证、CSRF、字段过滤、参数、幂等、真实执行服务接入、跨轮预算、品类切换、重启续聊、指代、跨用户隔离、失败保留状态、过期/上限、真实/模拟商品问答与指标并发。

联调脚本使用临时账户和任务数据库，真实调用本地配置的模型、检索与安全服务，产生模型用量；报告只保存路径、状态、耗时和错误摘要，不保存密钥或用户聊天。报告位于忽略的 `tmp/` 目录，不包含在版本控制中。

### 2026-10-18 验收记录

自动测试：新增接口 15 项，加现有账户 10 项、安全 23 项、检查点 API 4 项、Product RAG 9 项、Agent UI 4 项、澄清 6 项、支持对话 3 项，共 74 项。

真实模型联调使用临时账户，未模拟安全分类、LLM 或检索模型，8 次请求均为 HTTP 200：

| 场景 | 业务状态 | 结果数 | 实测耗时 |
|---|---|---|---|
| 搜索模糊需求 | clarify | 0 | 8.84 秒 |
| 需求推荐 | completed | 5 | 19.11 秒 |
| 聊天首次澄清 | clarify | 0 | 9.17 秒 |
| 聊天补全需求 | completed | 5 | 16.42 秒 |
| 聊天修改预算 | completed | 5 | 17.25 秒 |
| 商品详情 | 成功返回详情 | — | 1.69 秒 |
| 商品材质问答 | answered | — | 8.63 秒 |
| 运行指标 | 成功返回聚合数据 | — | 0.01 秒 |

耗时仅是该次本地观测，不是性能保证。真实商品问答的索引分支和引用生成由隔离夹具测试覆盖；此次在线问答使用模拟商品目录，不能据此声称真实商品索引已做在线联调。

部署边界：目前仅支持单进程验收。多 worker/多实例需要共享会话并发控制和跨进程指标聚合；本次没有引入 Redis、Prometheus、流式响应或新的前端交互。
