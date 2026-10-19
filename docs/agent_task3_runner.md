# Task 3 Agent Evaluation 运行说明

本评估使用 50 条固定文本用例，每版本各一次。正式执行使用本地配置的真实 LLM（规划、理解）、真实混合检索及 BGE 重排。受控补搜和异常场景将搜索响应替换成当前真实目录中的固定商品，故不代表所有 50 条都是自然流量端到端测试。

## 命令

在项目根目录执行，使用已有 `.env.local`；不要复制密钥到报告。

```powershell
.\.venv\Scripts\python.exe -m evaluation.agent_task3 prepare
.\.venv\Scripts\python.exe -m evaluation.agent_task3 run --version v1
# 分析 v1 后优化业务代码，再运行 v2。
.\.venv\Scripts\python.exe -m evaluation.agent_task3 run --version v2
.\.venv\Scripts\python.exe -m evaluation.agent_task3 rescore --version v1
.\.venv\Scripts\python.exe -m evaluation.agent_task3 rescore --version v2
.\.venv\Scripts\python.exe -m evaluation.agent_task3 report
```

`prepare` 不覆盖已冻结数据；`run` 不覆盖已有版本。中断后显式加 `--resume`；如某例已经留下未完成轨迹，先审查并将该轨迹移入独立归档，再续跑。已落盘的成功和失败均不会再次执行。`--ids AE001,AE002` 仅选择指定用例，适合独立目录内的诊断；正式报告要求完整配对的 50+50 条。`--directory` 指定独立实验目录；`--timeout` 默认 300 秒，同版本续跑不得改变超时。

## 数据与判定

`data/evaluation/agent_task3/cases.json` 为冻结用例，`dataset_manifest.json` 保存其 SHA256、配置和商品、索引、模型资源哈希。每条包含分类、输入轮次、初始空记忆、固定画像、独立预期条件、目录匹配数、注入商品 ID、必要工具与禁止行为。分类数量为 12/12/8/8/6/4。

每个版本目录保存代码快照、清单、50 条汇总结果及每例的事件 JSONL。工具事件保存完整已构造参数、输入依赖、执行结果；模型观察钩子保存实际模型响应、用量、重试和延迟，不保存请求头或密钥。日志可能含大量商品数据，应按评估资料管理。

`rescore` 用同一评分器重算两版本，保留原始 `results.jsonl`，输出 `scored_results.json`、`rescored_summary.json` 和 `scoring_manifest.json`。清单绑定评分器、原始结果、用例与每条轨迹的哈希。此次发现早期评分器错误地用最终材质／预算评价前一轮合法调用，已修正为只对最后一轮使用最终 oracle；前一轮仍检查 Schema、执行状态和依赖关系。正式报告统一读取重算结果，不混用不同评分器。

`summary.json` 是执行时的原始统计；本次最终结果以 `rescored_summary.json` 和 `comparison.json` 为准。人工编写的报告解读保存在最终报告顶部，重新运行 `report` 会重新生成机器指标与逐例表；完整解读还保存在 `changes.md` 与 `review.json` 中。复现历史 V1 时，在独立项目副本恢复对应 `source_snapshot`，使用相同数据和模型资源，并选择全新的实验输出目录，避免覆盖正式记录。

成功须同时通过最终状态、独立条件、商品事实完整性、数量、功能证据和必要工具检查。预期异常任务还须有用户可读错误解释且无推荐结果。故障注入的工具执行失败不等于调用语义错误。调用评分检查工具、Schema、ready 状态、候选依赖以及过滤条件与独立 oracle 的一致性；未全面评价每条检索改写的语义质量。

正常调用步骤不算重试。重试率合并至少发生一次 LLM HTTP 重试或检索补搜的任务，并分别报告两类数量。超时会终止执行子进程，保留已落盘调用与用量；正在进行且未返回的模型请求可能已计费但没有用量，报告不估算它。

## 隔离与可复现性

父进程串行提交用例，子进程预热真实检索与重排资源后开始计时。每条新建 Agent 状态、LLM 客户端、工具注册和会话历史；画像从用例读取，不读写持久化账户记忆。同一版本续跑会检查代码和资产，避免混入不同实现。

本轮执行器不走 HTTP 路由，因此不覆盖登录、安全网关、动态记忆、图片和语音。支持范围内的澄清及能力范围外状态由文本意图模块处理。多轮用例按预设回复即时推进，不含人工输入等待。

每版本每例只有一次运行，结果存在 API 和本机负载波动。V2 使用 V1 失败记录进行改进，测试集不是独立留出集，不应据此声称泛化或统计显著提升。先前检查发现不可满足的“防漏”目录证据场景，已改用目录确有正负样本的“便携婴儿湿巾”；早期试运行保存在 `data/evaluation/agent_task3_preflight_invalid`，不计入正式报告。
