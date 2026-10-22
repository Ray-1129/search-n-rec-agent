# Week 4 Task 2：Search Evaluation

V2兼容说明：工具按当前发布数据集的实际查询数量、类型及品类生成报告，复算命令引用实际数据路径。新增120题的search_v2当前为待确认草稿，不能进入正式评测；下文400组结果仍来自search_v1。V2发布后应使用新的输出目录执行120×4组检索，不能沿用V1指标或将数据变化归因为算法提升。本次增量扩展未运行V2正式评测。

**已完成（2026-10-18）。** 正式运行目录为`data/evaluation/search_task2/formal_20261018`：400组真实检索完成，无未标注Top10，历史排序差异0组。所有总体及分组汇总离线逐值复算一致，发布数据哈希校验通过。7项新增测试、13项数据集测试、9项BM25/RRF、5项重排及12项向量组件测试通过，共46项；未运行全项目HTTP用例。

总体Recall@10 / MRR@10 / NDCG@10分别为：BM25 0.2434 / 0.5960 / 0.5294；Vector 0.2967 / 0.7009 / 0.6367；Hybrid 0.2924 / 0.7305 / 0.6290；Hybrid + Rerank 0.3562 / 0.7693 / 0.7292。见[正式报告](../data/evaluation/search_task2/formal_20261018/report.md)。

## 运行与复算

从项目根目录执行，输出目录必须是不存在的新目录，且位于冻结数据集之外：

```powershell
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
.\.venv\Scripts\python.exe -m evaluation.search_evaluation --dataset data/evaluation/search_v1 --output data/evaluation/search_task2/formal_20261018
.\.venv\Scripts\python.exe -m evaluation.search_evaluation --dataset data/evaluation/search_v1 --rescore data/evaluation/search_task2/formal_20261018
```

首条命令真实运行本地模型，无外部LLM调用、无自动下载。第二条命令不运行模型、不写文件，从已保存排名和冻结标签重新计算，并逐值比较全部总体及分组汇总。

## 固定实验设计

使用已发布search_v1的100条原始查询与20,000条模拟商品快照，评价商品检索组件。等级为0～3；等级≥2是Recall和MRR的相关商品。无改写、硬过滤、画像排序或Agent补搜。

|方法|配置|
|---|---|
|BM25|返回Top10|
|Vector|bge-small-zh-v1.5，返回Top10|
|Hybrid|BM25与Vector各召回50，RRF常数60，融合返回Top10|
|Hybrid + Rerank|BM25与Vector各召回150，融合Top50，再由bge-reranker-base重排返回Top10|

沿用Task 1建池时配置。Hybrid与重排路线的召回深度不同，因此结果比较包含候选深度及重排的共同影响，不能将全部差值归因为重排模型。重排输入Top50保存在原始记录中。

- Recall@10：Top10内等级≥2的商品数，除以该查询全部已标注等级≥2商品数。
- MRR@10：Top10内首个等级≥2商品的排名倒数；未命中为0。图中MRR经用户确认采用此截断口径。
- NDCG@10：增益为2^grade−1，位置折扣为log2(rank+1)；理想排序来自该题全部已标注商品。
- 三项指标均按查询宏平均；合法空结果计0；正例缺失、重复商品、未知商品及未标注结果不允许进入正式汇总。

启动前及结束后验证发布文件哈希，向量引擎检查索引与快照兼容性，模型配置必须与建池清单一致。未判断的Top50候选可以留存，但Top10必须全部有标签。Top10存在未判断商品时输出unjudged_results.json并标记失败，需另建数据版本补标，不能覆盖search_v1。

## 交付文件

- `records.jsonl`：每题每方法的真实排名、分数、标签、耗时及重排输入。
- `per_query.csv`：400组逐题指标；`summary.json`、`summary.csv`：总体、七类查询及十个品类的汇总。
- `run.json`：状态、起止时间、Python与依赖版本、源码哈希、发布文件哈希、索引哈希、模型配置和冷加载时间。
- `pool_comparison.json`：与Task 1历史四路Top10的逐题排序差异。
- `report.md`：自动生成对比表、分组结果与按NDCG差值选取的提升/退步案例。

单次顺序运行耗时仅用于组件诊断，受到缓存与机器负载影响，不代表线上延迟。中断或失败的运行保留原始记录，不作为正式完成结果；重新执行使用新的输出目录。

## 解释边界

检索真实执行，但商品库本身是模拟数据。标签为AI建议后用户分批确认；321个抽查项按用户指示登记，不声称执行过独立逐项复核。

Recall分母是已标注候选池中的正例，NDCG理想排序也仅基于候选池。四路方法参与过建池，当前100题用于开发和回归，不构成独立泛化测试。此次不调参、不修改生产默认值。

## 验证

新增测试覆盖手算NDCG、MRR首次命中、等级1、短列表、空结果、无正例、非法等级、重复商品、未判断商品、未知商品、缺失/重复运行、冻结目录保护及完整性失败。另运行数据集测试及BM25、RRF、重排组件回归。正式运行后必须执行离线复算并再次验证冻结数据完整性。
