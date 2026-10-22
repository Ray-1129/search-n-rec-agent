# Week 4 Task 1：商品搜索 Evaluation Dataset

## V2 增量扩展：120 条查询

`data/evaluation/search_v2/` 为待确认草稿：继承已发布 V1 的 100 条查询、3,208 个标签、候选池及原始确认记录，新增 SQ101—SQ120 共 20 条自然中英文混合查询。冻结商品快照与检索模型、参数沿用 V1。原有七类数量保持不变，新增“中英文混合”20条；价格、属性、场景等另用 tags 表达。

新增品类：辅食奶锅7条；奶瓶、奶粉、纸尿裤、奶瓶清洗剂各2条；拉拉裤、婴儿湿巾、奶瓶刷、儿童餐具、儿童水杯各1条。原计划分配合计19条，缺少1条补至辅食奶锅，合计20条。最终品类配额见 V2 manifest。SQ104、SQ111、SQ117 与原题共享意图组；其英文改写重新检索、重新建议标签，未继承原题人工确认。

20条新增查询均完成真实本地四路检索，共617个候选，V2合计3,825个判断。新增等级为按已编写意图和冻结字段生成的AI建议，查询、标签及62个抽查项均待确认/复核；原有321个抽查状态及其“用户指示登记、未独立复核”的来源保持不变。V2分别保留原样本并对新增判断抽样10%，避免扩大数据后重新指定旧样本。

查看入口：

- [新增20题审核清单](../data/evaluation/search_v2/review_batch_6.md)：每个候选的卡片、建议等级、理由和证据；隐藏检索来源和排序。
- [逐题相关商品列表](../data/evaluation/search_v2/recommendations.md)：已确认商品与待确认建议按状态显示，附名称、品牌、价格及理由。
- [逐题完整JSONL](../data/evaluation/search_v2/records.jsonl)：`query_id`、`query`、`query_type`、`relevant_product_ids`、`relevance_score`、`notes`、商品详情及审核记录。`relevant_product_ids`和`relevance_score`仅收录已确认标签；新增建议放在`suggested_relevant_product_ids`，候选详情中保留建议等级。
- [V2质量报告](../data/evaluation/search_v2/quality_report.json)：是否可发布、待确认查询、判断和抽查统计。

新增数据的确认范围必须明确指向当前SQ101—SQ120及具体建议等级；旧批次确认不自动覆盖新增内容。审核时如需改等级，请提供query_id、product_id、等级和依据；完成新增查询/标签确认、抽查及争议复核后才能发布。不将AI复核或用户指示的状态登记写成独立人工审核。商品均为模拟数据，当前快照没有产品图片。

增量命令（在项目根目录执行；extend仅首次创建空目录，当前V2已创建）：

```powershell
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 extend --source data/evaluation/search_v1
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 pool
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 suggest
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 export-review
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 export-records
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 validate
# 完成新增确认与复核后：
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_v2 publish
```

继承完整性按原查询/标签记录、原候选文件哈希校验；`provenance/`保存V1发布清单、manifest和用户确认记录。汇总导出从底层记录派生，发布前自动重建并纳入发布哈希。V1发布文件不修改；版本配置兼容原有14题校准和100题完整构建流程。

本次仅兼容评测工具中的数据版本、查询数量和报告路径，未执行120题正式效果评测。历史Task2报告仍属于V1的100条查询。

2026-10-19验证：26项相关测试通过（13项原数据集测试、5项增量扩展测试、8项评测测试），包含仅在临时目录使用测试身份的V2完整发布、导出防篡改和待确认拦截。实际V1发布哈希校验通过，历史Task2离线复算全部汇总一致；实际V2继承记录及逐题导出一致，新增20题均有建议正例，仍为DRAFT_NOT_GOLDEN，未创建release.json。

## V1 交付状态

已冻结项目的20,000条模拟商品。首批14条校准查询及464个AI建议等级已获用户批量确认；已据此编写其余86条，现有**100条查询、3,208个已填写建议等级的Query—商品对**，类型和品类配额均通过校验。候选生成使用本地BM25、BGE Vector、Hybrid、Hybrid + Rerank及全库补充候选。五批审核卡片全部导出，等级分布为0分1,222个、1分0个、2分16个、3分1,970个。

**当前是 PUBLISHED：2026-10-18已完成本地正式版本冻结。** 100条查询及3,208个等级均获用户分两批明确确认，首批记录见 `human_confirmation_batch1.json`，后续86条及2,744个等级的确认见 `human_confirmation_remaining.json`。321个抽查项按用户明确指示登记为已复核；这是用户指示的状态登记，不声称执行过独立逐项复核（`independent_audit_performed=false`）。AI初审来源、原有等级、理由和证据均保留。

本版确认与发布流程已完成，无待确认查询或标签。每条查询均有等级≥2的商品；类型配额、品类配额、证据字段及硬条件校验通过。`release.json` 锁定商品快照、查询、标签、候选池、确认记录、审核卡片和汇总文件，后续修改必须创建新版本。

查看[AI建议标注汇总](../data/evaluation/search_v1/ai_review_summary.md)。可通过 `python -m tools.annotate_search_calibration` 复现已编写的14题/100题查询意图的字段判断规则；该脚本跳过人工已确认记录，拒绝未包含在编写清单中的新查询。

以下构建和审核命令保留为新版本操作指南；当前search_v1已经冻结，不能再运行写入命令。可运行 `python -m tools.search_dataset validate` 验证发布哈希。

入口：[首批审核卡片](../data/evaluation/search_v1/review_batch_1.md)、[查询与解释](../data/evaluation/search_v1/queries.jsonl)、[人工标注文件](../data/evaluation/search_v1/qrels.jsonl)、[质量报告](../data/evaluation/search_v1/quality_report.json)。

已有商品知识问答 Golden Dataset 不受影响；本数据集评价搜索返回的商品，不评价 RAG 文档块或答案。

## 如何开始审核

1. 打开 `review_batch_1.md`。先确认每个查询的解释、硬条件与软偏好，再逐个判断候选商品。页面隐藏算法来源、分数和原始排名；卡片顺序使用固定随机种子。
2. 在 `queries.jsonl` 对应查询的 `review` 中记录真实审核信息。在 `qrels.jsonl` 按 `query_id + product_id` 找到对应商品，填写等级、理由、证据及 `review`。也可以在聊天中按这两个 ID 提供人工判断，再由工具整理到文件；“同意构建计划”不等于确认具体等级。
3. 标为“需抽查”的商品另填 `spot_check`；存在争议的标签设置 `disputed=true`，复核后填写 `adjudication`。可以由同一人二次检查，但要如实记录，不冒充双人独立标注。
4. 运行 `validate` 查看待处理统计。首批所有查询和候选已确认、每题有确认正例后可以扩展（`expansion_ready`）；独立抽查可在全量标注期间完成，仍是正式发布的必备条件，不由批量确认代替。

审核对象保留以下结构，值必须由真人实际判断后填写：

```json
{
  "status": "pending",
  "reviewer": "",
  "reviewed_at": "",
  "notes": ""
}
```

审核完成时改为 `status="approved"`，填写实际审核人及 ISO 日期或时间。候选标签还需要 `reason` 和 `evidence`；证据使用字段路径和值，例如 `{"field":"attributes.material","value":"304不锈钢"}`。此例仅展示引用格式，不代表任何商品已经审核。

| 等级 | 判断标准 |
|---|---|
| 3 | 核心意图、所有明确硬条件满足，软偏好也有充分支持 |
| 2 | 核心意图及明确硬条件满足，但软偏好一般 |
| 1 | 部分相关或关键证据缺失，不能确认完整满足需求 |
| 0 | 无关或明确违反任何硬条件 |

未填写的标签为 `null`。价格以商品整件 CNY 价格判断，“以内”和区间含端点。明确否定条件也必须有字段证据；属性缺失不能证明符合。`false`、`0`、`"false"` 不混同。场景判断只引用商品实际数据，不推断电磁炉适配、除菌效果等未记录功能。

若找不到人工认可的正例，应检查冻结全库，区分召回遗漏和查询不适合当前商品库。不得为了发布而强行给高分。如需改写已建池查询，创建新版本目录并导入修订后的 14 条校准查询；旧版本作为审计证据保留，相关标签需要重审。

## CLI 与扩展流程

在项目根目录执行，`--base` 是全局参数，应放在子命令前。

```powershell
# 当前目录已经 prepare 和 pool，下面只需导出或检查
.\.venv\Scripts\python.exe -m tools.search_dataset export-review
.\.venv\Scripts\python.exe -m tools.search_dataset validate

# 完整发布条件检查；当前草稿会失败，这是预期行为
.\.venv\Scripts\python.exe -m tools.search_dataset validate --require-release
```

新版本初始化及真实候选生成：

```powershell
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_custom prepare
.\.venv\Scripts\python.exe -m tools.search_dataset --base data/evaluation/search_custom pool
```

`prepare --queries <文件>` 可导入人工修订的首批 14 条；初始化仍要求七类各两条。工具从本地现有模型和索引执行搜索，不自动下载模型、不调用外部 LLM。不可用时记录 `pool_failure.json` 并报错，已完成查询可以断点续跑，不使用模拟检索结果补位。

首批审核完成后，依据反馈编写剩余 86 条，整理成完整的 100 条 JSONL。前 14 条保持原顺序及全部内容，包括审核记录。新增查询保持相同字段结构，设置待审核状态，按语义关系填写 `intent_group_id`，不能用批量换品牌凑数量。

```powershell
# full_queries.jsonl 为校准后实际编写的完整输入文件
.\.venv\Scripts\python.exe -m tools.search_dataset prepare --queries full_queries.jsonl
.\.venv\Scripts\python.exe -m tools.search_dataset pool
.\.venv\Scripts\python.exe -m tools.search_dataset export-review
.\.venv\Scripts\python.exe -m tools.search_dataset validate

# 完成全部人工标注与复核后才可执行成功
.\.venv\Scripts\python.exe -m tools.search_dataset publish
```

后续分批数量为 22、22、21、21。抽查集合按全体标签的稳定哈希选取至少 10%；扩展后可能新增首批抽查项，重新导出时会标明。未满足 100 条配额、人工查询确认、全部候选标注、逐题正例和复核要求时，`publish` 会拒绝。发布后 `release.json` 锁定数据、候选池与清单哈希，后续修改必须另建版本。

## 候选与数据格式

- `queries.jsonl`：`query_id`、`query`、`primary_type`、`category`、`tags`、`intent_group_id`、`intent`、`hard_constraints`、`soft_preferences`、`review`。
- `qrels.jsonl`：`query_id`、`product_id`、`grade`、`reason`、`evidence`、`review`、`disputed`、`adjudication`、`spot_check`。
- `pools/SQxxx.json`：候选商品 ID、召回来源、原始排名与分数、查询内容哈希，仅供审计，不作为人工标准答案。
- `catalog.csv.gz`：原商品 CSV 压缩快照；`manifest.json` 保存原文件及解析后哈希、模型版本、配置、配额、候选池哈希；`quality_report.json` 保存实时人工完成情况。

每题合并四路 Top10。重排输入为现有 Hybrid Top50；沿用现有 Hybrid 的候选深度策略，Top10 每路召回50，Top50 每路召回150。补充最多5件商品：优先3件声明硬条件匹配商品、2件同品类仅违反一项条件的近似商品，不足时用剩余匹配商品填补。补充候选按查询和商品 ID 的稳定哈希选择；这是候选构造规则，不能替代人工相关性标签。

## 质量与后续评测限制

七类查询最终配额：精确15、模糊15、长10、属性20、价格15、场景15、长尾10。原计划品类数量合计97；2026-10-15用户确认将辅食奶锅从30补为33；奶瓶12、奶粉12、纸尿裤10、奶瓶清洗剂8，其余五类各5，合计100。正式品类配额也记录在 `manifest.json` 的 `category_quotas` 中。

等级≥2作为相关商品。该版本用于开发和回归，标签只覆盖候选池，**Recall@10 的分母是已标注正例，不是全库全部相关商品**。NDCG@10 同样受候选池覆盖限制。新方法返回未判断商品时应先在新数据版本中补标，不能当作0分。这里不实现指标对比、算法调优或独立测试集。

自动校验覆盖结构、ID唯一性、配额、证据字段一致性、硬条件冲突、快照及候选绑定、人工记录完整性、抽查和发布不可覆盖。它不能证明填写者确实进行了人工审核，也不能自动判断软偏好、语义解释或近似改写是否合理，这些仍需真实人工复核。

## 本次验证记录

2026-10-15：新增13项数据集测试通过；原有BM25/Hybrid核心9项、向量文档3项及非HTTP向量索引9项通过，共34项。实际首批14题四路检索完成，候选数每题26～38、合计464，草稿完整性校验通过，真实草稿执行 `publish` 按预期被拒绝，未创建 `release.json`。完整100题扩展与发布路径仅在临时测试数据中验证，测试中的审核身份明确标为 UNIT TEST FIXTURE ONLY，不进入实际数据。

原有HTTP/ASGI用例在 `SearchApiTests.test_bm25_only_never_loads_bge` 与 `VectorTests.test_real_faiss_asgi` 处未返回，已中断，未计为通过；本次未修改搜索API或这些历史测试。Windows受限环境中运行测试时可将进程的 `TEMP`、`TMP` 指向工作区 `tmp`，旧测试还需将项目 `tests` 目录加入 `PYTHONPATH`。

后续扩展验证：13项数据集测试再次通过，新增了“批量确认可启用扩展，但未完成抽查仍不可发布”的断言。真实100题均已建池并填写建议等级，3,208条证据字段和硬条件校验通过；100题均有建议相关商品，前14题及464个已确认标签与确认时的字节哈希一致，新增标签全部保留pending。当前尚不满足正式发布条件。
