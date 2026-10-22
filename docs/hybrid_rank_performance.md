# Hybrid + Rerank 性能优化

## 原100题无缓存推理优化补充

最新100题×3轮正式比较使用相同CPU集合与显式HighQoS：平均3910.693→2656.930ms，P50 3892.462→2645.735ms，P95 4371.774→2996.299ms，三项总体质量保持相同。平均降低32.06%，阶段＜3000ms已完成，最终≤2000ms未完成。采用同一模型的ONNX FP32图融合及关闭空闲自旋，未减少候选、文本或token上限；INT8存在未标注商品，不通过质量验收。详见[最终报告](../data/search/rerank_optimization_nospin_20261022/report.md)与[准备、启动、回滚及修改范围](rerank_inference_optimization.md)。第一版保持自旋的平均3275.637ms报告单独保留；下方14题缓存实验属于此前独立实验，不代表本轮无缓存验收。

## 2026-10-22正式结果

完成六场景154次真实测量，最终代码单独测量时未并行运行本任务的其他模型或测试。使用14条查询（七类各2条），通常每场景28次，首次重排未命中14次；并发1、torch线程4、模型预热、同一冻结数据。

|场景|样本|P50 ms|P95 ms|结论|
|---|---:|---:|---:|---|
|无缓存基线|28|3859.368|4335.445|复现约3.7秒现象|
|仅召回缓存命中|28|3921.436|4503.302|重排仍占主导，未明显加速|
|重排首次未命中|14|3932.940|4310.519|未达到2秒|
|召回及重排热门命中|28|3.152|3.426|热门命中达标，完整结果28/28一致|
|batch8＋长度分桶|28|3911.348|4387.963|没有明显收益，不默认启用|
|候选池25|28|1985.102|2244.018|Top10全部变化且出现未判断商品，不采用|

基线模型forward平均3829.059ms，占组件平均总耗时约98.93%；Hybrid召回平均24.587ms，Embedding平均5.989ms。组件路径没有RAG、SQLite商品访问或外部API，因此这些环节不编造耗时。

同一14题的缓存路线Recall@10=0.266224、MRR@10=0.692857、NDCG@10=0.613607，与基线逐项一致；这些不是此前100题的总体指标。缓存热门场景两层各28次命中、0次未命中；首次重排场景0次重排命中、14次未命中。它们是构造的实验命中率，不代表生产命中率。

50候选完整JSON约44,325字节，ID/分数示例约2,544字节，约减少94.3%传输存储体积；真实分数序列的长度会略有差异。相关127项回归通过；真实Redis TTL过期、分数和排名一致、个性化一致及连接故障降级验收通过。当前不能声称所有查询或完整Agent的P95都小于2秒。

证据：[正式报告](../data/search/hybrid_performance_formal_20261022/report.md)、[逐样本记录](../data/search/hybrid_performance_formal_20261022/records.jsonl)、[统计与源码哈希](../data/search/hybrid_performance_formal_20261022/summary.json)、[最终代码真实Redis验收](../data/search/rerank_cache_acceptance_20261022.json)。首次诊断目录`hybrid_performance_20261022`保留但不作为正式统计；正式目录为`hybrid_performance_formal_20261022`。

## 范围与实际调用链

2026-10-22用户确认会议中的3.7秒指此前离线报告的Hybrid + Rerank，不是完整Agent响应。以下目标为预热后的本地检索重排组件；冷启动、HTTP、并发排队及付费LLM不包含在基准中。

组件链路：BM25与BGE Query Embedding → FAISS精确检索及确定性排序 → 两路各Top150 → RRF Top50 → BGE交叉编码器 → Top10。商品、模型和索引在内存中，正常热请求不查询商品SQL数据库、不调用外部API，也没有RAG。

完整Agent另外经过身份验证、安全分类、规划、需求理解与改写、多查询召回、硬过滤、有限补搜、重排、画像与动态偏好排序、最终校验和事实模板回答。账户/记忆与检查点使用SQLite；智能规划、理解与安全策略可调用外部LLM。商品RAG是单独的问答工具，不是普通搜索的必经步骤。不得将组件缓存命中延迟解释为完整Agent延迟。

## 方案比较与实施选择

|方案|预期作用|质量与风险|采用方式|
|---|---|---|---|
|原有Hybrid召回结果缓存|跳过BM25、Embedding、FAISS和融合|不跳过重排；缓存完整候选字段，更新依赖索引重建和服务重启|保留，作为对照|
|新增重排ID/分数缓存|热门查询跳过交叉编码器推理|只缓存个性化之前全部候选的相关性顺序；当前字段恢复后执行个性化|优先实施，跟随已有Redis开关或独立启用|
|批量8及按长度分桶|减少模型调用次数和padding|FP32保持不变，但浮点误差可能改变近似并列顺序；速度需实测|仅提供实验开关，默认仍batch4、不分桶|
|候选池50缩到25|减少约一半重排输入|可能漏掉原本应进入Top10的商品，改变推荐质量|只作实验对照，不改生产候选深度|

没有采用共享最终Top10的用户推荐缓存。只存最终10个ID会丢失画像排序所需的其余候选，因此新缓存保存至多50个ID及交叉编码器分数。Top10由当前请求选择；有画像时依然先恢复全部候选，再执行原个性化逻辑。

## 缓存安全与失效

- Redis键前缀`rerank-cache:v1`，哈希包含精确查询（仅strip）、算法版本、模型修订及本地模型/分词器文件大小和修改时间、推理批量配置、候选ID、顺序与全部模型可见商品文本。不同价格条件、否定条件、候选过滤结果、商品价格/属性变更不会错误共用。
- 不缓存用户ID、会话、画像、CTR/CVR、最终综合分、回答或安全判定。命中后从本次候选恢复商品字段、原召回分和排名；个性化及现有授权、硬过滤、校验每次执行。不同用户可以安全共享同一组非个性化相关性分数，但最终推荐不共享。
- 默认TTL 300秒；不缓存异常或空候选。候选实际内容与模型版本变化直接换键，不等待TTL。输出深拷贝防止调用方修改污染后续请求。
- 商品库现有架构不是热更新：文件更新后仍需重建相容向量索引并重启服务。TTL不能代替这一步；本优化未承诺实时库存一致性。模型文件更新同样应重启，避免内存旧模型与磁盘新文件不一致。
- Redis不可用时降级真实计算，连接/操作各200ms超时、5秒冷却、不自动重试；缓存JSON或候选集合损坏时重新计算。
- 自定义注入scorer绕过缓存。程序不清空共享Redis，不提供跨用户最终结果复用。并发冷查询可能重复计算；沿用Agent现有执行锁，未加入分布式单飞锁。
- 原有检查点将源码纳入依赖指纹；升级本次代码后，旧的未完成任务可能被拒绝继续执行并要求重新开始。这是既有一致性保护，不应绕过校验来恢复旧状态。

## 启用与回滚

在启动服务的PowerShell中设置，配置只读取进程环境变量，不自动读取`.env.local`：

```powershell
$env:REDIS_URL = 'redis://127.0.0.1:16379/0'  # 本机已有便携测试实例；按部署修改
$env:SEARCH_CACHE_ENABLED = 'true'
$env:RERANK_CACHE_ENABLED = 'true'
$env:RERANK_CACHE_TTL_SECONDS = '300'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --log-level info
```

未设置`RERANK_CACHE_ENABLED`时跟随`SEARCH_CACHE_ENABLED`；两个都未设置则关闭。显式设置`RERANK_CACHE_ENABLED=false`并重启可单独回滚重排缓存。批量/长度分桶默认不变，实验开关为`RERANK_BATCH_SIZE=8`、`RERANK_LENGTH_BUCKETS=true`；未通过质量验证前不启用。

## 计时与复现

HTTP中间件通过`uvicorn.error.search_performance`记录一行JSON，包含匿名trace ID、路由模板、状态、总毫秒，以及各阶段的毫秒/调用数/失败数。没有查询正文、用户ID或异常消息。计时为包含子调用的inclusive时间，不能将嵌套阶段直接相加。

阶段包括BM25、Embedding、FAISS、Vector、RRF、Hybrid、重排分词和模型forward、Redis读写、个性化、Agent规划/理解/改写、执行锁等待、SQLite账户事务及任务读写、外部LLM和独立RAG回答。`/metrics`继续鉴权，新增独立`rerank_cache`的进程级命中/未命中/错误/写入计数；进程重启后计数清零。

```powershell
$env:REDIS_URL = 'redis://127.0.0.1:16379/0'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
.\.venv\Scripts\python.exe -m tools.benchmark_hybrid_rank --output data/search/hybrid_performance_NEW
```

基准固定search_v1商品快照和模型，每类选最前两题，共14题；默认每场景重复2次，串行运行，torch线程4，预热模型后计时。记录未缓存基线、原有召回缓存、重排缓存首次未命中、重排热门命中、batch8长度分桶、候选25方案。首次未命中单独报告，不混入热门命中延迟。正式基准在原有召回缓存场景开始前单独预填充召回缓存，计数不含预填充；重排缓存尚未预填充，单独测首次未命中。

每个样本保存排名、分数、结果是否完全相同、Top10是否相同、原始stage计时和冻结标签指标。未标注的新返回商品不计0分；有未判断商品的样本不生成正式相关性指标，必须用相同已判断查询子集进行配对比较。P50/P95为NumPy线性百分位；少量串行本地样本只用于诊断，不是线上负载SLA。

缓存键使用随机独立前缀、TTL600秒，不执行FLUSHDB/FLUSHALL。Redis缓存热门命中率由构造的重复查询产生，不能推断真实流量命中率。

## 热门查询预热与真实验收

已知演示查询可先显式预热，第一次计算仍需完整时间。不要预热用户最终推荐或安全检查结果：

```powershell
.\.venv\Scripts\python.exe -m tools.warm_hybrid_rank --query '宝宝辅食奶锅' --query '100元左右的小奶锅'
.\.venv\Scripts\python.exe -m tools.check_rerank_cache --output data/search/rerank_cache_acceptance_NEW.json
```

预热只适用于相同查询与候选池的组件路径。完整Agent过滤/补搜改变候选池时会正确未命中，不保证复用这里的缓存。测试实例为已有便携Redis 7.4.11（Windows社区构建），不是Docker/Linux生产验收。

该命令只预填充Redis，不会预热另一个uvicorn进程内的模型。演示服务首次启动仍需单独预热该服务进程，不能把新进程第一次模型加载算作已预热热门命中。新缓存配置和计时会在应用重启后生效，本任务没有中断或重启用户正在运行的演示服务。

## 修改文件

|部分|文件|
|---|---|
|重排与个性化|`ranking/reranker.py`、`ranking/service.py`、`ranking/personalization.py`|
|缓存与检索计时|`retrieval/performance.py`、`retrieval/search_cache.py`、`retrieval/keyword_search.py`、`retrieval/vector_search.py`、`retrieval/hybrid_search.py`、`retrieval/llm.py`|
|HTTP与Agent/数据库/RAG计时|`backend/metrics.py`、`backend/agent_search.py`、`agent/accounts.py`、`agent/checkpoint.py`、`agent/planner.py`、`agent/query_enhancement.py`、`rag/service.py`|
|基准、验收和预热|`tools/benchmark_hybrid_rank.py`、`tools/report_hybrid_performance.py`、`tools/check_rerank_cache.py`、`tools/warm_hybrid_rank.py`|
|测试与配置|`tests/test_rerank_performance.py`、`.env.example`、`README.md`、本文|

保留工作区原有未提交修改，本次没有提交Git、改变生产模型、缩小生产候选池或修改冻结search_v1标签。
