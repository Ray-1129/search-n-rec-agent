# Week 2 Task 3：属性硬过滤

已实现 retrieval.attribute_filter.filter_products(products, intent) 与 POST /search/filtered。

流程：需求理解 → 多查询改写 → Hybrid 候选召回 → 完整候选合并去重与融合 → 属性过滤 → 截取 Top K。不能先截取 Top K 再过滤，否则容易漏掉排名靠后但满足条件的商品。

支持：品类、价格上下限（含端点）、品牌要求与排除、材质要求与排除、涂层布尔值。泛指不锈钢可匹配 304/316/316L 不锈钢；具体钢号不自动互换。约束所需字段缺失时拒绝通过；字符串 false 或数字 0 不冒充布尔 False。保留候选原有排名，不修改商品、不补齐不合格结果。

/search/multi 保持未过滤候选接口；新 /search/filtered 执行过滤。旧 Week 1 接口保持兼容。当前 Schema 不支持严格小于/大于运算符，价格端点为包含关系；“以内”可精确表达，严格不含端点需求仍需后续扩展。scenario 是语义检索信息，不作为商品适用性保证。

## 演示

在 D:\Agent开发 启动服务，然后打开 http://127.0.0.1:8010/docs：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

POST /search/filtered 请求：

```json
{"query":"100元以内的无涂层不锈钢奶锅","mode":"rules","method":"hybrid","top_k":10}
```

此请求无需 LLM 密钥，使用实际本地 BGE/FAISS 与商品库。已配置 LLM 时可改 mode=llm；已有 [真实 LLM 完整流程记录](../data/search/week2_pipeline_live_acceptance.json)，过滤前 251 个候选、过滤后 59 个，取 50 个重排。

查看 hard_filters_applied、candidate_count_before_filter、candidate_count_after_filter、returned_count、results。若状态为 clarify/out_of_scope，则不会执行召回或过滤。过滤仅针对召回候选，数量不足不证明全库没有合格商品；也不会放宽用户条件。

## 验证记录

Task 3 初次验收时 112 项自动化测试通过；2026-10-07 全项目 169 项通过，包括缺失属性、真假布尔值、预算端点、品牌与材质排除、先过滤后 Top K、空结果及路由调用。

以下是初次真实本地检索记录（mode=rules，method=hybrid），不是 2026-10-07 完整重排请求的候选数；不同候选深度会影响数量：

| 查询 | 过滤前候选 | 过滤后候选 | 返回 |
| --- | ---: | ---: | ---: |
| 100元以内的无涂层不锈钢奶锅 | 68 | 24 | 10 |
| 贝亲奶瓶，不要玻璃，200元以内 | 102 | 31 | 10 |

返回商品逐条断言通过；原始记录：data/search/week2_filter_acceptance.json。该验收证明候选满足所解析的硬条件，不代表已验证真实 LLM 理解或 NDCG 提升。Task 4 Rerank 已实现（见 week2_rerank.md）；Task 5 Product RAG 已通过增强知识库路径的真实 LLM 验收，见 [Product RAG 说明](week2_product_rag.md)。2026-10-07 完整规则流程复跑得到 209 → 68 → 50 → 10，详见 [验收指南](week2_acceptance.md)。
