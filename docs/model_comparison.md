# DeepSeek Flash 与千问 Plus：配对评估

本工具复用现有Agent，主实验固定规则规划，仅切换智能意图理解；规划诊断独立运行，不执行检索。100题覆盖基础20、组合20、否定边界15、口语场景15、追问20、范围外10。另有独立10道调试题。目录是2万条合成商品，不宣称真实用户泛化效果。

## 准备与真实冒烟

从项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m evaluation.model_comparison prepare
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_model_comparison.py
.\.venv\Scripts\python.exe -m evaluation.model_comparison smoke --output data/evaluation/model_comparison/smoke_20261010
```

`smoke` 默认两模型各10题，主实验与仅规划各跑一次，共40次逻辑调用。HTTP重试另计；不自动切换模型或降级。模型必须与配置的`deepseek-flash`和`qwen-plus`一致，配置检查和本地模型预热先于付费请求。

## 人工标注复核与冻结

打开`data/evaluation/model_comparison/review.html`或`review.md`。页面支持逐题查看标准意图和全量2万商品的相关性等级，50条一页，可按ID/品牌筛选，关闭“只看相关商品”可核验负例。商品快照在`products.jsonl`，全量标签在`qrels.jsonl`，未列出商品默认等级0。

必须实际核对100道问题的`expected`、`check_fields`、`acceptable_values`以及70道ready题的全量商品标签。可以编辑JSONL；等级2完整满足，1满足硬条件但软需求较弱，0不满足。初始草稿只要求可验证的硬条件，因此标签为2或0；不要为了填满等级而编造软需求。

`scenario`隐含描述和`keywords`没有稳定字符串金标准，初始不做精确匹配；它们仍保留在模型输出中供案例分析。被评分的空值和空列表必须匹配，防止擅自添加硬约束。矛盾/不支持要求只评分已锁定的状态与品类；`message`不做精确匹配。品牌和列表忽略大小写及排列顺序，表达变体通过每题`acceptable_values`显式列出。

修改草稿后运行：

```powershell
.\.venv\Scripts\python.exe -m evaluation.model_comparison prepare --refresh-review
```

实际人工复核完成后，填写`review.json`：`confirmed=true`、真实`reviewer`、ISO时间`confirmed_at`、全部`reviewed_question_ids`和所有ready题的`reviewed_qrels_ids`；`dataset_hashes`须更新为`draft.manifest.json`中的当前值。未完成复核不得填确认。工具不会以自动生成/自动核验代替人工确认。

```powershell
.\.venv\Scripts\python.exe -m evaluation.model_comparison prepare --freeze
.\.venv\Scripts\python.exe -m evaluation.model_comparison run --output data/evaluation/model_comparison/formal_20261010
```

冻结保存题集、复核记录、代码（含本地未提交代码）、提示词、目录、向量索引、实际权重/Tokenizer及依赖版本的哈希。正式运行验证这些记录；发生变化时拒绝继续。修订题集或代码需要新建实验目录，禁止覆盖旧实验。

## 日志、续跑与评分

- `events.jsonl`：落盘的逐题开始事件、每次HTTP请求、重试、返回模型、Token和校验结果；只保存白名单字段，不保存密钥、授权头或服务地址。
- `results.jsonl`：意图、计划、改写查询、候选/过滤/最终ID、执行状态与耗时，包含失败题。
- `run.json`：冻结输入、运行配置、价格与厂商参数；`completion.json`：完整执行证明。
- `source_snapshot/`：本批实际使用的Python源码和UI文件，含尚未提交的工作区改动，不含`.env.local`或密钥。
- `report.md`、`report.html`、`summary.json`、`paired.csv`、`paired_differences.csv`：中文比较报告、分组结果、字段结果、逐题B−A差值和bootstrap区间。

同一命令同一输出目录可以续跑，已完成题（包括失败）不重发。请求发送前先落盘开始事件，发生中断时恢复为`interrupted_unknown_billing`失败，不再次发送可能已扣费的请求。需要诊断复跑时用新目录。单进程锁保护日志；异常终止留下`run.lock`时，先核对其中PID对应进程已结束，再手工删除这个锁文件。损坏JSONL必须人工恢复，工具不静默删掉可能的计费记录。

每题两模型顺序交替A/B、B/A；串行执行，本地模型先预热。主实验100题×2，规划100题×2；两阶段费用和调试费用分开。

意图正确要求请求/整题成功且所有适用字段正确，正式分母100。检索分母固定为金标准ready且至少有一个相关商品的题目；错误追问、范围误判或执行失败均按空结果计零。等级≥1算相关，NDCG使用`2^grade−1`，报告K=5/10；零相关题单独评价空结果正确率。宽泛查询的相关集合很大，Recall@10较低可能是分母特征，需同时解释NDCG与Top-K命中率。

bootstrap按题配对重采样2000次，固定种子20261010。区间仅反映本批诊断：合成目录、模板题相关性、每题一次及100题样本不能证明真实总体显著性。选型先看硬条件违规与失败，再看意图和检索区间；没有可靠优势时依据完整成本和成功耗时作暂定建议，不自动修改生产默认模型。

## 成本口径

价格文件为`evaluation/model_comparison_prices.json`，支持`--prices`传入已核对的新文件。2026-10-10按官方人民币每百万Token原价保存：DeepSeek空闲输入1、缓存0.02、输出4元，高峰为两倍；千问北京短上下文非思考输入0.8、隐式缓存0.16、输出2元。来源：[DeepSeek官方](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)、[千问官方](https://help.aliyun.com/zh/model-studio/qwen-plus)、[缓存说明](https://help.aliyun.com/zh/model-studio/context-cache)。

只在模型与厂商地址对应时使用价格；不支持的地域、超出已记录的输入阶梯均为未知。DeepSeek按请求UTC时间转北京时间确定窗口；未核对中国节假日日历时，工作日高峰窗口报告价格区间。缓存用量缺失时给出可定价请求的上下界；失败用量缺失或中断使总成本不完整，不能将区间上界误称完整账单上限。完整成本也是官方原价估算，实际账户促销、赠送额度和扣费以账单为准。

## UI重放截图

`screenshot_tasks.json`选择至少6个真实案例，尽量覆盖A胜、B胜、共同正确、共同错误；未观察到的类型明确写缺失，不虚构。

启动现有服务，打开任务中的`urls`。URL包含`benchmark_replay=1`，现有UI显示“UI重放，非冻结批次原始输出”，预填查询和模型；点击“开始寻找”才发送请求。重放使用规则规划、Top K=10、无画像，与主实验配置一致；通常为每案例两模型各一次，额外计费。截图须展示查询、模型选择、意图和结果；冻结批次原始输出以JSONL为准，重放输出可能不同。

API新增可选`planner_mode: rules|llm`，省略时保持原有行为。规则理解禁止智能规划，追问期间规划模式变更会被拒绝。普通UI无重放参数时沿用现有智能规划。

## 本次完成的批次

正式结果位于 `data/evaluation/model_comparison/formal_20261010/report.md`，截图集为同目录的 `ui_replay.md`。100题由吴琼靖人工确认，400条正式记录与14次真实UI重放已完成。81项测试通过。未修改生产默认模型。

报告代码修订后可使用 `report --run <批次目录> --allow-report-revision` 明确重新生成基础统计；该选项只允许报告代码变化，评分代码和冻结标签必须一致。基础报告重新生成会覆盖人工补充的解释及截图交付状态，完整交付报告应先保留副本。重新运行模型实验须使用独立数据目录重新复核冻结，不能修改本批结果。

生成器不会假造截图或将报告页面渲染称为真实UI重放。正式题集尚未确认或正式实验未结束时，截图和最终选型结论仍为待完成。
