# DeepSeek Flash 与千问 Plus 对比

本报告仅为10道独立调试题的冒烟诊断，标签尚未人工确认；不得作为100题正式实验或模型选型结论。

批次状态：完整；正式标注人工确认：否；题数：10；类型：冒烟调试（非正式实验）。

数据为2万条合成商品目录，不代表真实用户或真实商品市场的泛化表现。
主实验固定规则规划、智能意图理解、Top K=10、无画像、无对话历史；规划诊断仅生成计划。
查询扩展与过滤依赖模型意图，最终推荐文案为规则生成。模型别名可能被厂商更新，实际返回模型名已记录。

## 对比表

|维度|DeepSeek Flash（A）|千问 Plus（B）|
|---|---:|---:|
|测试Query数量|10|10|
|已完成尝试数|10|10|
|意图识别正确率|100.00%|90.00%|
|状态正确率|100.00%|90.00%|
|Recall@5|0.35%|0.33%|
|Recall@10|0.70%|0.66%|
|NDCG@5|1.000000|0.900000|
|NDCG@10|1.000000|0.900000|
|Top-5命中率|100.00%|90.00%|
|Top-10命中率|100.00%|90.00%|
|整题失败率|0.00%|0.00%|
|错误追问率|0.00%|10.00%|
|错误推荐率|0.00%|0.00%|
|硬条件违规率|0.00%|0.00%|
|整题平均耗时（ms）|8452.166050|10790.453930|
|整题P95（ms）|9219.131140|13429.483805|
|成功整题平均耗时（ms）|8452.166050|10790.453930|
|成功整题P95（ms）|9219.131140|13429.483805|
|HTTP/网络失败次数|0|0|
|校验失败事件数|0|0|
|截断请求数|0|0|
|输入Token总量|8166（已知8166，未知请求0）|8058（已知8058，未知请求0）|
|输出Token总量|730（已知730，未知请求0）|863（已知863，未知请求0）|
|缓存命中Token|6400（已知6400，未知请求0）|2048（已知2048，未知请求0）|
|总API成本估算（元）|0.004814|0.006862|
|平均底层API请求成本（元）|0.000481|0.000686|
|平均每题成本（元）|0.000481|0.000686|

检索分母固定为标准答案ready且至少有一个相关商品的题目，失败或误追问按空结果计零。
Recall统计全部相关商品；宽泛查询有大量相关商品，因此Recall@10可能很低，须结合命中率和NDCG解释。
未知成本不填零；summary.json保留已知部分与可定价请求的上下界，未知失败请求不包含在上界内。

## 分组与字段

|题型|题数|A意图正确率|B意图正确率|A NDCG@10|B NDCG@10|
|---|---:|---:|---:|---:|---:|
|调试|10|100.00%|90.00%|1.000000|0.900000|

|字段|A正确／分母|B正确／分母|
|---|---:|---:|
|brands|10/10|10/10|
|category|10/10|10/10|
|coating|10/10|10/10|
|excluded_brands|10/10|10/10|
|excluded_materials|10/10|10/10|
|material|10/10|10/10|
|price_max|10/10|10/10|
|price_min|10/10|10/10|
|status|10/10|9/10|

## 配对差异（B−A）

|指标|配对题数|差值|95% bootstrap区间|
|---|---:|---:|---|
|intent_correct|10|-0.100000|[-0.300000, 0.000000]|
|status_correct|10|-0.100000|[-0.300000, 0.000000]|
|failed|10|0.000000|[0.000000, 0.000000]|
|hard_violation|10|0.000000|[0.000000, 0.000000]|
|ndcg@5|10|-0.100000|[-0.300000, 0.000000]|
|ndcg@10|10|-0.100000|[-0.300000, 0.000000]|
|recall@5|10|-0.000201|[-0.000604, 0.000000]|
|recall@10|10|-0.000403|[-0.001209, 0.000000]|

区间按问题配对重采样2000次，随机种子20261010；每题每模型仅运行一次。
题目模板与品类存在相关性，100题不是随机抽取的真实用户总体，区间仅供本批诊断，不据此声称普遍显著性。

## 典型结果

- 本批未观察到“B胜”案例，不能虚构该类示例。
- 本批未观察到“共同错误”案例，不能虚构该类示例。
### DBG04 · A胜

请帮我找奶瓶，总预算不能超过300元

标准：`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0004101', 'SIM0004050', 'SIM0004087', 'SIM0004089', 'SIM0004109', 'SIM0004088', 'SIM0004024', 'SIM0004020', 'SIM0004084', 'SIM0004090']
  意图：`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`
- qwen_plus：状态=clarify；错误字段=['status']；NDCG@10=0.000000；结果=[]
  意图：`{"status": "clarify", "category": "奶瓶", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": "请问您对奶瓶的材质（如玻璃、PP、PPSU）、容量（如120ml、240ml）、是否需要防胀气设计、品牌偏好或适用月龄有具体要求吗？"}`

### DBG01 · 共同正确

请帮我找奶瓶清洗剂，总预算不能超过300元

标准：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006748', 'SIM0008237', 'SIM0006608', 'SIM0006675', 'SIM0006625', 'SIM0006635', 'SIM0006637', 'SIM0006610', 'SIM0006615', 'SIM0006813']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶清洗剂"], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006748', 'SIM0008237', 'SIM0006608', 'SIM0006675', 'SIM0006625', 'SIM0006635', 'SIM0006637', 'SIM0006610', 'SIM0006615', 'SIM0006813']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`

### DBG02 · 共同正确

请帮我找奶瓶刷，总预算不能超过300元

标准：`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0015074', 'SIM0015660', 'SIM0015014', 'SIM0015006', 'SIM0015026', 'SIM0015059', 'SIM0015004', 'SIM0015080', 'SIM0015245', 'SIM0015450']
  意图：`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶刷"], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0015074', 'SIM0015660', 'SIM0015014', 'SIM0015006', 'SIM0015026', 'SIM0015059', 'SIM0015004', 'SIM0015080', 'SIM0015245', 'SIM0015450']
  意图：`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`

### DBG03 · 共同正确

请帮我找奶粉，总预算不能超过300元

标准：`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0003869', 'SIM0003865', 'SIM0003847', 'SIM0000017', 'SIM0003807', 'SIM0002691', 'SIM0003095', 'SIM0000075', 'SIM0002495', 'SIM0002658']
  意图：`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0003869', 'SIM0003865', 'SIM0003847', 'SIM0000017', 'SIM0003807', 'SIM0002691', 'SIM0003095', 'SIM0000075', 'SIM0002495', 'SIM0002658']
  意图：`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`

### DBG05 · 共同正确

请帮我找纸尿裤，总预算不能超过300元

标准：`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0009625', 'SIM0009895', 'SIM0009593', 'SIM0011632', 'SIM0009676', 'SIM0009995', 'SIM0009066', 'SIM0009663', 'SIM0009621', 'SIM0009769']
  意图：`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0009625', 'SIM0009895', 'SIM0009593', 'SIM0011632', 'SIM0009676', 'SIM0009995', 'SIM0009066', 'SIM0009663', 'SIM0009621', 'SIM0009769']
  意图：`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`

### DBG06 · 共同正确

请帮我找拉拉裤，总预算不能超过300元

标准：`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0013005', 'SIM0013570', 'SIM0012477', 'SIM0013261', 'SIM0012663', 'SIM0012915', 'SIM0013000', 'SIM0012706', 'SIM0012948', 'SIM0012270']
  意图：`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0013005', 'SIM0013570', 'SIM0012477', 'SIM0013261', 'SIM0012663', 'SIM0012915', 'SIM0013000', 'SIM0012706', 'SIM0012948', 'SIM0012270']
  意图：`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 300.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": ""}`

## 规划诊断（单独计费）

|维度|A|B|
|---|---:|---:|
|已尝试题数|10|10|
|计划合法率|100.00%|100.00%|
|成功平均耗时ms|3062.087190|11711.647260|
|成功P95 ms|3671.866025|13881.553850|
- default 搜索方式分布：{'hybrid': 10}；规划成本估算：0.065003元。
- qwen_plus 搜索方式分布：{'hybrid': 10}；规划成本估算：0.050491元。
计划合法性依赖现有六步Schema与画像跳过校验；搜索方式分布不等于搜索方式质量。

## 价格与可复现性

官方按量原价估算，非账户实际账单；不计赠送额度与促销。只支持本实验短上下文、非思考、无显式缓存创建的请求。
价格核对日期：2026-10-10；配置参数与文件哈希见run.json。
- default：[China官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)；北京时间工作日9-12及14-18为高峰；周末及中国法定节假日空闲。未校验节假日日历时，高峰窗口给出区间，不宣称精确计费。
- qwen_plus：[华北2（北京）官方价格](https://help.aliyun.com/zh/model-studio/qwen-plus)；非思考、输入不超过128K、隐式缓存；缓存用量未返回时报告估算区间。其他地域或业务空间地址不得自动套用北京价格。

调试费用在独立smoke目录报告，未混入正式主实验或规划诊断。
重试全部计入请求日志；HTTP失败用量缺失、中断和缓存用量缺失均使成本不完整。
未完成批次的区间与比例仅为进度诊断，不可用作选型证据。

## UI重放截图

截图任务见 screenshot_tasks.json。需在现有Agent UI中选择同一模型并以规则规划重放，截取查询、模型选择、意图和结果；图片注明“重放，非冻结批次原始输出”。重放调用另计费。
本报告生成器不调用模型、不伪造UI截图；正式截图完成前交付状态仍为待完成。