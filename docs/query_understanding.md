# 需求理解与 Query 改写（第一版）

## 范围与实现选择

提供 POST /query/understand，把用户的一句话变成结构化商品需求和规范化查询。当前是 rules-v1：无外部模型调用、无新增依赖、无需 API Key，适合先打通母婴搜索流程。它支持已列举的词汇与句式，不等同于通用大模型语义理解。此页说明保留的规则版接口；双塔与召回模块已在后续实现。Week 2 新增的 LLM 结构化解析、多查询改写与召回见 [Week 2 说明](week2_query.md)。

## 调用

启动服务：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

在 http://127.0.0.1:8000/docs 中找到 POST /query/understand，使用：

```json
{
  "query": "给6个月宝宝买贝亲PPSU奶瓶，240ml，预算100到200元，不要玻璃的"
}
```

关键返回字段（节选）：

```json
{
  "status": "ready",
  "categories": ["奶瓶"],
  "brands": ["贝亲"],
  "excluded_brands": [],
  "price_min": 100.0,
  "price_max": 200.0,
  "attributes": {
    "material": "PPSU",
    "capacity_ml": 240.0,
    "age_months": 6.0
  },
  "excluded_attributes": {"material": ["玻璃"]},
  "needs_clarification": false,
  "parser": "rules-v1"
}
```

改写结果包含品类、品牌、规格、预算和排除条件，例如：
奶瓶 贝亲 material=PPSU capacity_ml=240.0 age_months=6.0 最低100元 最高200元 排除material:玻璃
（属性顺序属于实现细节，调用方应使用结构化字段。）

## 处理流程

1. 输入校验：query 必须是字符串，长度 1–2000。无效请求返回 HTTP 422；纯空白或表情经过归一化后走业务引导。
2. 归一化：Unicode NFKC 转换全角字符、英文转小写、去除零宽字符与装饰性符号、合并空白。保留数字、单位和预算相关标点。
3. 有限词典纠错：奶平→奶瓶、贝清→贝亲、爱它美→爱他美等。corrections 返回变更记录；original_query 始终保留原输入。
4. 实体提取：10 个商品品类、20 个品牌及常见英文别名。最长匹配优先，奶瓶清洗剂不会同时被误识别成奶瓶。
5. 条件解析：价格上下限、材质、容量、净重、直径、年龄、奶粉段位、尿裤尺码及奶锅涂层。根据否定词提取排除条件；不要玻璃的奶瓶不会排除整个奶瓶品类。
6. 决策：ready 表示规则已提取单一品类的需求；clarify 用于品类缺失、多品类、冲突、部分备选/范围表达；out_of_scope 表示未识别出购物或母婴需求。
7. 组装输出：rewritten_query 为规范查询文本，keywords 为正向检索词，排除条件另存。原文只作为数据，不执行其中的指令。

## 输出约定与后续召回对接

- status：ready / clarify / out_of_scope。只有 ready 且 needs_clarification=false 才进入自动召回。另两种状态应展示 message，请用户补充输入。
- original_query、normalized_query：保留完整需求。规则未识别的语义仍可能存在其中，不应假定 rewritten_query 完整覆盖原文。
- categories、brands：正向需求；excluded_categories、excluded_brands：负向需求。
- price_min、price_max：人民币元，null 表示未识别限制。当前按含端点范围处理，低于/高于也做含端点近似。
- attributes、excluded_attributes：正向属性与负向属性。负向值目前以字符串列表表达，后续过滤层需按属性类型转换。
- keywords：正向品类、品牌和属性值。不要直接将 rewritten_query 中的排除项当成正向检索词。
- parser：版本标记 rules-v1，方便以后替换或增加 LLM 解析实现。
- 年龄 age_months 是用户年龄需求，不能直接和商品属性中 age_range 的字符串做相等比较；需要后续过滤层解析适用区间。
- size_cm 需要后续过滤层映射到 CSV 的 size（如 16cm）。奶瓶 capacity_ml、清洗剂 volume_ml、奶粉 net_weight_g 与数据集字段保持对应。

## 典型行为

| 输入 | 结果 |
| --- | --- |
| 今天是什么日子 | out_of_scope，提示查找母婴商品 |
| 给我推荐【贝清】奶平！！ＰＰＳＵ ２４０ｍｌ🍼 | 贝亲 / 奶瓶 / PPSU / 240ml，记录纠错 |
| 找洗奶瓶的，贝亲，400毫升 | 奶瓶清洗剂 / 贝亲 / volume_ml=400 |
| 买奶瓶，不要贝亲和NUK，要新安怡 | 正向新安怡，排除贝亲和 NUK |
| 316L无涂层16cm奶锅 | 316L不锈钢 / coating=false / size_cm=16 |
| 奶瓶预算50-100 | 50–100 元 |
| 想买点东西 | clarify，要求补充品类 |
| 买奶瓶和奶粉 | clarify，要求选择品类或拆开查询 |
| 奶瓶100到50元 | clarify，提示预算冲突 |
| 奶瓶200到300ml | clarify，规格范围不作为精确过滤条件 |

## 已知边界

- 不支持任意错别字、拼音纠错、中文数字预算、跨轮对话和任意复杂否定。未知品牌、属性和未收录表达可能无法被提取。
- “防胀气”“适合敏感肌”“性价比高”等软性需求不自动映射成商品事实；完整原文保留供后续语义检索使用。
- 不根据年龄推断奶粉段位，不推断医疗需求，不承诺品牌商品适用性。
- 目前未处理所有价格表达（如千元单位、折扣换算、单件与套装预算）。
- ready 只表示满足当前规则的执行条件，不是置信度或完整理解保证。未知语义可以在后续接入 LLM 后提取，但仍需结构校验、排除条件校验和回归测试。
- 当前为单轮接口；澄清后应重新提交完整需求。

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

测试覆盖复杂组合需求、否定作用域、数字与单位、错别字、特殊字符、冲突、多品类、无关输入、输入长度/类型及 ASGI 实际路由响应；现有 /health 行为保持兼容。测试不联网、不依赖 API Key。
