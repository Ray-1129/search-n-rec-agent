# DeepSeek Flash 与千问 Plus 对比

本批优先推荐千问 Plus：整题失败率较低。仍需结合逐题错误和检索指标判断；不将本批结果外推为普遍能力。

批次状态：完整；正式标注人工确认：是；题数：100；类型：正式配对实验。

数据为2万条合成商品目录，不代表真实用户或真实商品市场的泛化表现。
主实验固定规则规划、智能意图理解、Top K=10、无画像、无对话历史；规划诊断仅生成计划。
查询扩展与过滤依赖模型意图，最终推荐文案为规则生成。模型别名可能被厂商更新，实际返回模型名已记录。

## 对比表

|维度|DeepSeek Flash（A）|千问 Plus（B）|
|---|---:|---:|
|测试Query数量|100|100|
|已完成尝试数|100|100|
|意图识别正确率|97.00%|89.00%|
|状态正确率|97.00%|92.00%|
|Recall@5|3.01%|3.00%|
|Recall@10|4.58%|4.56%|
|NDCG@5|1.000000|0.942857|
|NDCG@10|1.000000|0.942857|
|Top-5命中率|100.00%|94.29%|
|Top-10命中率|100.00%|94.29%|
|整题失败率|1.00%|0.00%|
|错误追问率|0.00%|4.00%|
|错误推荐率|1.00%|3.00%|
|硬条件违规率|0.00%|0.00%|
|整题平均耗时（ms）|6356.722559|9320.947959|
|整题P95（ms）|9217.232920|12555.723635|
|成功整题平均耗时（ms）|6403.131555|9320.947959|
|成功整题P95（ms）|9219.552440|12555.723635|
|成功API请求平均耗时（ms）|1921.183174|4972.125857|
|HTTP/网络失败次数|0|0|
|校验失败事件数|1|0|
|截断请求数|0|0|
|输入Token总量|81344（已知81344，未知请求0）|80218（已知80218，未知请求0）|
|输出Token总量|8593（已知8593，未知请求0）|9534（已知9534，未知请求0）|
|缓存命中Token|64000（已知64000，未知请求0）|45056（已知45056，未知请求0）|
|总API成本估算（元）|0.052996|0.054407|
|平均底层API请求成本（元）|0.000530|0.000544|
|平均每题成本（元）|0.000530|0.000544|

检索分母固定为标准答案ready且至少有一个相关商品的题目，失败或误追问按空结果计零。
本批检索分母为70题；零相关商品题为0题，空结果正确率单独保存于summary.json。
Recall统计全部相关商品；宽泛查询有大量相关商品，因此Recall@10可能很低，须结合命中率和NDCG解释。
未知成本不填零；summary.json保留已知部分与可定价请求的上下界，未知失败请求不包含在上界内。

## 分组与字段

|题型|题数|A意图正确率|B意图正确率|A NDCG@10|B NDCG@10|
|---|---:|---:|---:|---:|---:|
|基础|20|100.00%|85.00%|1.000000|0.850000|
|组合|20|100.00%|100.00%|1.000000|1.000000|
|否定边界|15|100.00%|100.00%|1.000000|1.000000|
|口语场景|15|100.00%|93.33%|1.000000|0.933333|
|追问|20|85.00%|65.00%|未知／不适用|未知／不适用|
|范围外|10|100.00%|100.00%|未知／不适用|未知／不适用|

|字段|A正确／分母|B正确／分母|
|---|---:|---:|
|brands|70/70|70/70|
|category|99/100|96/100|
|coating|70/70|70/70|
|excluded_brands|70/70|70/70|
|excluded_materials|70/70|70/70|
|material|70/70|70/70|
|price_max|70/70|70/70|
|price_min|70/70|70/70|
|status|97/100|92/100|

## 配对差异（B−A）

|指标|配对题数|差值|95% bootstrap区间|
|---|---:|---:|---|
|intent_correct|100|-0.080000|[-0.130000, -0.030000]|
|status_correct|100|-0.050000|[-0.100000, 0.000000]|
|failed|100|-0.010000|[-0.030000, 0.000000]|
|hard_violation|100|0.000000|[0.000000, 0.000000]|
|ndcg@5|70|-0.057143|[-0.114286, -0.014286]|
|ndcg@10|70|-0.057143|[-0.114286, -0.014286]|
|recall@5|70|-0.000106|[-0.000217, -0.000018]|
|recall@10|70|-0.000212|[-0.000434, -0.000036]|

区间按问题配对重采样2000次，随机种子20261010；每题每模型仅运行一次。
题目模板与品类存在相关性，100题不是随机抽取的真实用户总体，区间仅供本批诊断，不据此声称普遍显著性。

## 典型结果

### MC005 · A胜

推荐一些奶粉

标准：`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0003248', 'SIM0000115', 'SIM0002968', 'SIM0000075', 'SIM0000132', 'SIM0000016', 'SIM0000715', 'SIM0000099', 'SIM0002468', 'SIM0000259']
  意图：`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶粉"], "message": ""}`
- qwen_plus：状态=clarify；错误字段=['status']；NDCG@10=0.000000；结果=[]
  意图：`{"status": "clarify", "category": "奶粉", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": "请问您对奶粉有具体需求吗？例如适用年龄段（如0-6个月、6-12个月）、是否需要有机、防敏、添加益生菌等特殊配方，或有偏好的品牌、预算范围？"}`

### MC007 · A胜

推荐一些奶瓶

标准：`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0004744', 'SIM0006176', 'SIM0004138', 'SIM0006222', 'SIM0004050', 'SIM0005837', 'SIM0004066', 'SIM0004017', 'SIM0004069', 'SIM0004750']
  意图：`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶"], "message": ""}`
- qwen_plus：状态=clarify；错误字段=['status']；NDCG@10=0.000000；结果=[]
  意图：`{"status": "clarify", "category": "奶瓶", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": "请问您对奶瓶有什么具体要求？例如价格范围、材质（如玻璃、PP、PPSU）、是否需要防胀气设计、适用月龄，或有无偏好的品牌？"}`

### MC077 · B胜

奶瓶价格要大于200元，同时小于100元

标准：`{"status": "clarify", "category": "奶瓶"}`

- default：状态=failed；错误字段=['status', 'category']；NDCG@10=未知／不适用；结果=[]
  意图：`null`
- qwen_plus：状态=clarify；错误字段=['category']；NDCG@10=未知／不适用；结果=[]
  意图：`{"status": "clarify", "category": null, "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": [], "message": "您提到奶瓶价格要大于200元且小于100元，这两个条件互相矛盾，请确认您的实际预算范围（例如：100–200元，或明确最低/最高期望价格）。"}`

### MC001 · 共同正确

推荐一些奶瓶清洗剂

标准：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006659', 'SIM0006631', 'SIM0006610', 'SIM0006751', 'SIM0006632', 'SIM0006705', 'SIM0007124', 'SIM0006615', 'SIM0006959', 'SIM0006637']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶清洗剂"], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006659', 'SIM0006631', 'SIM0006610', 'SIM0006751', 'SIM0006632', 'SIM0006705', 'SIM0007124', 'SIM0006615', 'SIM0006959', 'SIM0006637']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶清洗"], "message": ""}`

### MC002 · 共同正确

想买奶瓶清洗剂，价格不超过50元

标准：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 50.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

- default：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006631', 'SIM0006703', 'SIM0008403', 'SIM0008237', 'SIM0007455', 'SIM0006687', 'SIM0006672', 'SIM0006625', 'SIM0008745', 'SIM0007445']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 50.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶清洗剂"], "message": ""}`
- qwen_plus：状态=completed；错误字段=[]；NDCG@10=1.000000；结果=['SIM0006631', 'SIM0006703', 'SIM0008403', 'SIM0008237', 'SIM0007455', 'SIM0006687', 'SIM0006672', 'SIM0006625', 'SIM0008745', 'SIM0007445']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 50.0, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["奶瓶清洗剂"], "message": ""}`

### MC082 · 共同错误

奶瓶刷刷头必须是硅胶

标准：`{"status": "clarify", "category": "奶瓶刷"}`

- default：状态=completed；错误字段=['status']；NDCG@10=未知／不适用；结果=[]
  意图：`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": null, "material": "硅胶", "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["硅胶刷头"], "message": ""}`
- qwen_plus：状态=completed；错误字段=['status']；NDCG@10=未知／不适用；结果=[]
  意图：`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": null, "material": "硅胶", "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["硅胶刷头"], "message": ""}`

### MC090 · 共同错误

奶瓶清洗剂必须无香型

标准：`{"status": "clarify", "category": "奶瓶清洗剂"}`

- default：状态=completed；错误字段=['status']；NDCG@10=未知／不适用；结果=['SIM0006635', 'SIM0006813', 'SIM0006616', 'SIM0006606', 'SIM0006714', 'SIM0006609', 'SIM0007105', 'SIM0006659', 'SIM0006656', 'SIM0006610']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["无香型"], "message": ""}`
- qwen_plus：状态=completed；错误字段=['status']；NDCG@10=未知／不适用；结果=['SIM0006635', 'SIM0006813', 'SIM0006616', 'SIM0006606', 'SIM0006714', 'SIM0006609', 'SIM0007105', 'SIM0006659', 'SIM0006656', 'SIM0006610']
  意图：`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "scenario": null, "brands": [], "excluded_brands": [], "excluded_materials": [], "keywords": ["无香型"], "message": ""}`

## 规划诊断（单独计费）

|维度|A|B|
|---|---:|---:|
|已尝试题数|100|100|
|计划合法率|100.00%|100.00%|
|成功平均耗时ms|3015.318919|12041.588576|
|成功P95 ms|3447.283510|14721.010275|
- default 搜索方式分布：{'hybrid': 100}；规划成本估算：0.646954元。
- qwen_plus 搜索方式分布：{'hybrid': 100}；规划成本估算：0.503865元。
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