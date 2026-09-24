# 基础召回模块

## 已交付

- 1000 条虚构用户：`data/retrieval/users.csv`。
- 24000 条虚构正向交互：`data/retrieval/interactions.csv`。每位用户 16 条训练、4 条验证、4 条测试，用户-商品对不重复。
- 实际训练过的双塔权重：`models/retrieval/two_tower.npz` 及特征、目录指纹元数据。
- 三路召回：`two_tower`、`strategy`、`llm`，以及 `hybrid` 融合。
- API：`POST /recall`。默认最多 500 条；结果不足时不放宽条件、不塞入无关商品。

原商品文件是 **20000 条**，不是 2000 条。默认搜索全部商品；`product_limit: 2000` 会从中取固定、可复现的 2000 条候选商品做实验。抽样按商品 ID 哈希排序，避免取 CSV 前 2000 行而全是奶粉。模型仍在全量数据上训练；这是缩小在线候选池，不是另训一个 2000 商品模型。

## DeepSeek 配置与验收

推荐先阅读 [本地配置与完整验收步骤](module2_setup.md)。提供隐藏密钥输入、自动加载 .env.local、状态检查及显式真实调用验收。

## 快速运行

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

打开 http://127.0.0.1:8000/docs ，选择 POST /recall。

从 2000 条候选中召回 500 条：

```json
{
  "user_id": "U0001",
  "method": "two_tower",
  "product_limit": 2000,
  "top_k": 500
}
```

先解析需求再融合召回：

```json
{
  "query": "贝亲奶瓶，预算100到200元，不要玻璃",
  "user_id": "U0001",
  "method": "hybrid",
  "top_k": 500
}
```

关键词策略召回：

```json
{"query": "洗奶瓶的，400ml", "method": "strategy", "top_k": 500}
```

不传 user_id 时，使用解析出的品类、品牌、预算构建临时用户特征，实现 query-only 冷启动。有 user_id 时，显式查询条件覆盖长期偏好；用户画像偏好只影响排序，不作为硬过滤。

只传 user_id 时，双塔按画像召回；hybrid 会跳过无查询词的策略路，并给出说明。不存在的 user_id 返回 404。无关输入或需澄清需求不调用模型，返回原需求理解状态。

## 双塔设计

参照 [TensorFlow 官方双塔召回示例](https://www.tensorflow.org/recommenders/examples/basic_retrieval) 的用户塔 / 商品塔和向量相似度结构，本项目为了保持 CPU 环境轻量，采用 NumPy 实现前向计算、梯度和 Adam 更新，没有引入 TensorFlow 或 PyTorch。

输入特征为 37 维：10 个品类、20 个品牌、6 个价格桶、1 个常量项。

- 用户塔：偏好品类 multi-hot、偏好品牌 multi-hot、预算价格桶。
- 商品塔：商品品类、品牌、实际价格桶。
- 两座塔参数独立，结构均为：37 → 48（tanh）→ 24。
- 用户向量和商品向量点积作为召回分数，分数不是概率。
- 使用 BPR 成对排序损失：`log(1 + exp(-(正样本得分 - 负样本得分)))`，加 L2 正则。
- 训练对取训练集正向交互；负样本从商品库随机采样，排除该用户训练集中的正向交互。验证、测试交互不输入训练；未观测商品作为负样本仍有假负例可能。
- 25 个 epoch，Adam 学习率 0.003，batch size 512，固定随机种子 20260924。
- 商品向量在服务初始化时计算并缓存。在线算用户向量，对候选池做精确点积 Top-K；2 万商品不必引入 ANN 服务。
- 这是基础特征双塔，不含文本大模型 embedding，也不使用年龄特征学习商品适用性。

模型不是手写打分规则：两座塔的权重由交互数据优化。人工偏好规则仅用于构造模拟训练数据，所以评测结果只证明模型能学习这些模拟规律。

## 用户数据生成与评测

用户包括 user_id、两个偏好品类、偏好品牌、预算目标、宝宝月龄及模拟标记，不包含姓名、联系方式等真实个人信息。年龄为保留字段，不参与训练。合成偏好随主品类、次品类、品牌、预算匹配程度变化，并按概率抽取不重复商品。

每位用户按生成序号划分 16/4/4，序号不是实际行为时间。当前固定超参数，不使用验证集调参；测试评估候选排除训练和验证商品，只检查测试商品命中。报告在 `data/retrieval/training_report.json`。

本次固定种子结果（全量 20000 商品、1000 用户、每人 4 个测试正例）：

| 指标 | 数值 |
| --- | --- |
| 双塔 Recall@50 | 0.1160 |
| 双塔 Recall@500 | 0.55525 |
| 训练交互热门商品基线 Recall@500 | 0.03125 |
| 均匀随机基线期望 Recall@500 | 0.025025 |
| 首轮 / 末轮训练损失 | 0.41819 / 0.07611 |

Recall@500 表示每位用户 4 个留出正例中有多少落入前 500，再对用户平均；它不是“返回 500 条中有 55.5% 相关”。真实线上质量还需要真实交互、人工标注和独立评估。

重建用户、交互、权重与报告（会覆盖上述生成文件）：

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m tools.prepare_retrieval --users 1000 --epochs 25 --seed 20260924
```

可复现的是数据和流程；不同 BLAS/平台可能有浮点微差。服务初始化校验商品目录指纹，商品变化后必须重建模型并重启服务，避免使用陈旧特征。

## 策略召回

`retrieval/strategy.py` 构建 BM25 倒排索引：

- 文本为商品品类、品牌、标题；品类和品牌重复计入以加强字段影响。
- 中文使用相邻二字片段，英文、数字用正则切分，无额外分词依赖。
- 查询使用第一模块输出的正向 keywords；排除品牌和属性不会当成正向搜索词。
- 过滤后按 BM25 分数排序，返回最多 top_k；分数是关键词相关性，不是点击概率。

## 统一约束与融合

三路共用 `retrieval/catalog.py` 的过滤函数，检查正向品类/品牌、排除项、预算、材质、容量、段位、尺码等。16cm 会和解析出的 size_cm=16 对齐，涂层按布尔值处理，数字型排除属性也会转为数值比较。

年龄只在商品已有 age_range 时核对；没有年龄字段的商品仍保留，并返回说明，不能据此承诺适用性。前一个规则解析器没有识别出的条件，也无法在本层凭空变成硬过滤。

Hybrid 将各路 Top-K 合并去重，用 RRF 排序：每路贡献 `1 / (60 + rank)`。不直接相加模型点积和 BM25 原始分数，因为两者量纲不同。结果保留 sources 和 route_scores，便于解释来源。LLM 路默认关闭，只有显式请求才会调用。

## 采样后 LLM 召回

LLM 路是真实 HTTP 调用适配器，不用规则模拟大模型输出：

1. 先执行相同硬过滤。
2. 计算双塔候选排序。
3. 取一半高位候选，加一半剩余候选的固定种子随机样本。
4. 默认最多发送 80 条商品，sample_size 可设置 1–200。
5. 向配置的模型发送原查询和样本商品的 ID、标题、品类、品牌、价格、属性。
6. 每 40 个候选分一批，要求返回 JSON 中的商品 ID、0–1 分数和简短原因，各批合并后截取 top_k。
7. 校验 ID 必须属于样本、无重复、分数有限且范围合法；未知 ID、非法结构或截断返回作为错误，不进入结果。

这条路只能选中样本中的商品，不能声称在所有 20000 条上做了 LLM 全量判断；默认也不可能单独返回 500 条。需要整体返回最多 500 条时使用 hybrid，双塔和策略路提供主要候选。

使用兼容 Chat Completions 的模型服务，启动前在当前 PowerShell 设置：

```powershell
$env:RECALL_LLM_URL = "https://你的服务地址/v1/chat/completions"
$env:RECALL_LLM_MODEL = "你的模型名"
$env:RECALL_LLM_API_KEY = "你的本地密钥"
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

代码自动加载项目根目录 .env.local（Git 忽略），普通 .env 不读取；.env.example 是变量名模板。进程环境变量优先，修改后重启服务。密钥不进入 Git、日志或响应。HTTP 只允许 localhost，远程必须 HTTPS；不跟随重定向。每批最多 40 个候选，每批超时 30 秒，response_format=json_object；DeepSeek 显式关闭思考模式。429/500/502/503/504 最多重试一次，其他失败不自动重试；目标服务需要支持这些请求字段。真实服务尚未配置/验证，目前以注入的模拟响应测试覆盖请求构造和返回校验。

单独测试：

```json
{"query": "贝亲奶瓶，不要玻璃", "method": "llm", "sample_size": 80, "top_k": 20}
```

加入融合：

```json
{"query": "奶瓶", "method": "hybrid", "include_llm": true, "top_k": 500}
```

- 独立 LLM 路：未配置返回 HTTP 503；网络、格式或响应校验错误返回 HTTP 502。
- Hybrid：LLM 不可用时保留双塔和策略结果，并在 llm_status、warnings 中明确说明降级。
- 默认 include_llm=false，运行普通召回不会产生 LLM 调用。
- 用户查询和商品文本作为不可信数据发送；不给模型执行工具，校验仅允许样本 ID。此约束限制模型输出范围，不保证模型判断一定正确。

## API 输出

关键字段：

- requested_k / returned_count：请求条数和实际返回条数。
- catalog_count / pool_count / eligible_count：完整目录、实验候选池、过滤后候选数量。
- parsed_query：第一模块的解析结果。
- results：商品信息、score、sources、route_scores、LLM reason。
- route_counts：每路候选数，去重前。
- sampled_count / llm_status：调用 LLM 路时的样本数和状态。
- warnings：缺失年龄、结果不足、LLM 不可用等情况。
- score_type：two_tower、strategy、llm 或 rrf，不要跨类型比较分数。

限制：当前不排除用户历史点击商品；模拟交互用于训练评估，在线接口也可以再次推荐历史商品。单进程内缓存模型和索引；多进程各自加载。

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

包括实际 ASGI 接口、模型数值梯度校验、权重保存回读、2000→500、全量→500、个性化、约束与排除、融合去重、CSV 外键和划分、LLM 样本边界及非法响应、超时与缺失配置。模拟 LLM 测试不等于真实模型调用验收。
