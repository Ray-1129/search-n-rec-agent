# 模块 2：DeepSeek 配置与验收

代码已包含：1000 个模拟用户、双塔训练权重、BM25 策略召回、采样 DeepSeek 召回和 RRF 融合。真实 DeepSeek 调用必须使用你本地的新密钥。

## 1. 本地配置一次

在 PowerShell 执行：

```powershell
cd D:\Agent开发
.\.venv\Scripts\python.exe -m tools.configure_deepseek
```

提示时粘贴新密钥并回车，输入不会显示。不要把密钥作为命令行参数、粘贴进聊天或写到源码中。该命令不会发送 API 请求。

配置写入项目根目录的 .env.local，已被 Git 忽略。它是本地明文配置文件，并非加密保险库；不要共享或截图其中的内容。重新运行命令会覆盖该文件中的召回配置。

自动配置：

- RECALL_LLM_PROVIDER=deepseek
- RECALL_LLM_URL=https://api.deepseek.com/chat/completions
- RECALL_LLM_MODEL=deepseek-flash
- RECALL_LLM_API_KEY=你在本地输入的密钥

加载顺序：进程环境变量优先于 .env.local。仅自动读取 .env.local，不读取普通 .env，不执行变量展开或其中的代码。保留原有环境变量方式；如果旧终端设置过 URL/MODEL/KEY，应关闭旧终端再开新终端，或移除冲突变量。

## 2. 不花 API 费用的验收

```powershell
.\.venv\Scripts\python.exe -m tools.check_retrieval
```

检查双塔 2000→500、策略召回 500 和融合召回 500，同时展示本地 LLM 配置是否齐全。不会连接 DeepSeek。

passed=true 仅代表这次执行的检查通过；live_llm=not_run 明确表示尚未验证真实 LLM 服务。configured=true 也不代表密钥有效或账户有余额。

## 3. 真实调用验收（输入新密钥后再执行）

```powershell
.\.venv\Scripts\python.exe -m tools.check_retrieval --live
```

会执行两个小样本任务：独立 LLM 路与包含 LLM 的融合路，每个任务 10 个候选、最多返回 5 条。会产生 DeepSeek API 用量。通过需要两次 LLM 路均成功且返回合法候选；不把融合降级当作 LLM 成功。

如果要保存不含密钥的验收结果：

```powershell
.\.venv\Scripts\python.exe -m tools.check_retrieval --live --output module2-live-result.json
```

## 4. 启动接口

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

- http://127.0.0.1:8000/docs ：交互式接口文档。
- GET /recall/status：仅检查本地模型、用户数和配置，绝不返回密钥或发起外部调用。
- POST /recall：执行召回。修改配置后重启服务。

三路融合示例：

```json
{
  "query": "贝亲奶瓶，预算100到200元，不要玻璃",
  "user_id": "U0001",
  "method": "hybrid",
  "include_llm": true,
  "sample_size": 80,
  "top_k": 500
}
```

只有满足全部约束的商品才参与召回。符合条件不足 500 条时返回实际数量；LLM 单路只能返回采样范围内的商品。

## DeepSeek 接入细节

按 [DeepSeek 官方思考模式说明](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/) 在原始 HTTP 请求体加入 thinking={"type":"disabled"}，把输出预算用于商品选择的 JSON。兼容模式的其他服务不默认发送该扩展参数；官方 api.deepseek.com 地址会自动识别。

每批最多 40 条候选，输出限制 4096 tokens，要求简短原因。默认 80 个样本分为两批，最大 200 样本分为五批。各批结果合并后按模型分数选前 top_k；跨批分数只有提示约定，不保证严格校准。相比只给模型一小批商品，扩大样本会增加调用数和耗时。

每批 30 秒超时；HTTP 429、500、502、503、504 最多重试一次，间隔 1 秒。单次 200 候选请求最坏可能需要数分钟。超时和非法 JSON 不自动重试，避免不明确地重复产生用量。任何一批失败，整条 LLM 路失败；hybrid 保留其他路，并明确标记降级，不返回半批结果。

响应仍检查：JSON、候选 ID 白名单、去重、分数范围和有限性、是否截断。原始上游响应、密钥和推理内容不进入错误提示。

## 错误处理

| 提示 | 处理 |
| --- | --- |
| 配置缺失 / 本地 HTTP 503 | 运行 configure_deepseek，重启服务 |
| 上游 401 | 检查新密钥是否有效；重新运行配置 |
| 上游 402 | 在 DeepSeek 控制台检查余额 |
| 上游 403 | 检查账号、模型访问权限 |
| 上游 404 | 检查模型名和完整接口 URL |
| 上游 429 | 等待后重试，避免高并发 |
| 网络超时 | 检查本机联网；可先使用更小 sample_size |
| JSON 为空、截断或不合法 | 减小 sample_size/top_k 后显式重试 |

独立 LLM 路的上游调用错误通过本地 HTTP 502 返回；错误提示中保留上游状态数字以便定位。模型权重或商品目录过期时按提示重新训练。

## 本次完成状态

- 61 项自动化测试通过，包含原需求解析与召回回归测试。
- 离线验收：双塔、策略、融合各返回 500 条，通过。
- DeepSeek HTTP 流程、非思考参数、分批、失败降级由本地模拟服务/响应验证。
- 按用户要求，尚未配置真实密钥，未发送付费 API 请求；真实调用验收待执行上面的 --live。
