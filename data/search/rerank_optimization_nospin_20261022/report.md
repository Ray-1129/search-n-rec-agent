# 原100题Hybrid + Rerank无缓存推理优化报告

## 验收结论

阶段目标（平均＜3000ms）：已完成。
最终目标（平均≤2000ms）：未完成。
通过速度与质量门槛：True；最终候选配置：{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}。

正式比较均为原search_v1的100题×3轮，真实检索与重排，无结果缓存、无外部API调用。
保持BM25和Vector各Top150、RRF Top50、原文本及512 token截断、返回Top10；每题输入候选及顺序哈希与基线一致。
模型在每个隔离进程中以2件候选预热；并发1。三轮顺序为基线→优化、优化→基线、基线→优化，冷加载单列。
正式两组均使用相同CPU亲和性：0,2,4,6,8,10,12,14；检索端Torch固定4线程，重排线程独立记录。
两组显式HighQoS设置：True；状态记录于run.json，仅限进程，不修改系统电源计划。
100题是已用于开发的回归数据，不是独立泛化测试。P95为本地串行样本百分位，不是完整Agent或生产负载SLA。

## 正式结果

|方案|样本|平均ms|P50 ms|P95 ms|Recall@10|MRR@10|NDCG@10|质量通过|
|---|---:|---:|---:|---:|---:|---:|---:|---|
|baseline|300|3910.693|3892.462|4371.774|0.356193|0.769333|0.729180|True|
|optimized|300|2656.930|2645.735|2996.299|0.356193|0.769333|0.729180|True|

相对同条件基线平均耗时下降32.06%；优化方案Top10及顺序与采集基线相同297/300次。允许排序变化，但总体三项指标均必须不下降。

### 优化原理

同一BGE模型导出FP32并融合12个Attention、12个BiasGelu和24个SkipLayerNormalization，不改变权重、输入文本和截断规则；CPU参数固定为重排8线程、batch4，检索Torch4线程。
显式关闭ORT intra/inter空闲自旋，减少ORT与Torch Embedding线程池之间的CPU争用。第一版仍自旋时Embedding平均471.939ms、整体3275.637ms；本轮阶段结果见下表。第一版完整对照保留在data/search/rerank_optimization_20261022，不能用其预检或缓存命中替代本轮验收。
Redis只缓存个性化之前的候选ID/相关性分数，从当前候选恢复商品字段，再执行当前用户偏好、硬条件及安全流程；不共享最终个性化Top10。缓存键绑定精确查询、候选文本与顺序、后端、精度、模型产物和自旋设置，默认TTL300秒。
只缓存最终Top10会丢失个性化重新排序需要的其他候选，因此采用至多50个ID/分数的紧凑相关性缓存；不保存完整图片、标题、价格或最终用户综合分。商品内容变更换键；现有商品文件更新仍需重建索引并重启，TTL不能代替这一流程。
INT8在14题中虽更快，但产生未标注商品，因此停在质量未验收状态，未作为优胜配置。其unjudged_results.json需在新标注版本审核，不能给缺失标签赋0。

### 正式样本分阶段计时

|阶段（含子阶段，不能相加）|基线平均ms|优化平均ms|
|---|---:|---:|
|retrieval.bm25|4.713|5.298|
|retrieval.embedding|6.024|6.909|
|retrieval.faiss|3.395|3.705|
|retrieval.rrf|0.283|0.312|
|retrieval.hybrid|24.357|25.962|
|rerank.tokenize|14.778|15.482|
|rerank.forward|3870.665|2614.289|
|rerank.products|3886.304|2630.932|

该组件热路径没有RAG、商品SQL查询或外部API；不编造这些环节的耗时。
FP32全部50分数的最大绝对变化为1.52587891e-05；Redis 80个请求逐题三项质量均与对应基线一致。
相关回归通过70项，未声称全量测试套件重新全部通过。真实Redis TTL/个性化/故障验收见cache_acceptance.json，逐条证据校验见validation.json。

前置100题采集平均3919.457ms，三指标为{'recall_at_10': 0.3561926386989252, 'mrr_at_10': 0.7693333333333333, 'ndcg_at_10': 0.7291801235914808}；历史3767.35ms仅为参考，不与不同运行环境直接相减。

## 每轮与运行资源

|轮次/方案|平均ms|P95 ms|冷加载ms|进程峰值MiB|配置|
|---|---:|---:|---:|---:|---|
|1/baseline|3925.497|4391.023|3887.56|1316.9|{'backend': 'torch', 'threads': 4, 'batch': 4, 'buckets': False, 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|
|1/optimized|2647.936|2923.425|6573.49|2567.6|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|
|2/optimized|2643.862|2958.114|6394.77|2568.0|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|
|2/baseline|3893.764|4318.012|3897.43|1298.2|{'backend': 'torch', 'threads': 4, 'batch': 4, 'buckets': False, 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|
|3/baseline|3912.816|4358.299|3891.36|1318.2|{'backend': 'torch', 'threads': 4, 'batch': 4, 'buckets': False, 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|
|3/optimized|2678.993|3037.315|6543.57|2567.8|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|

正式测量期间不并行运行本任务的其他模型或测试；仍无法完全排除操作系统后台活动和CPU频率波动。

## 四种方法比较

|方法|验证与采用标准|
|---|---|
|Redis紧凑缓存|仅作为热门请求优化，命中与混合流量单独报告，不用于无缓存达标|
|CPU线程/批量/长度分桶/亲和性|24配置初筛，最快两个完整配置再跑14题×2；补测经系统CPU拓扑确认的性能核亲和性；超时与早停保留原始记录|
|ONNX Runtime FP32|同一权重、动态形状、CPU图优化，检查FP32数值与质量|
|ONNX Runtime INT8|常量MatMul/Gemm动态量化，AVX2 reduced-range；质量下降或未判断商品均不启用|

### 14题筛选

|配置|测量范围|完整样本|平均ms|质量通过|原因|
|---|---|---:|---:|---|---|
|{'backend': 'onnx_int8', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized'}|rerank_only|28|1102.421|False|unjudged_results|
|{'backend': 'onnx_int8', 'threads': 4, 'batch': 4, 'buckets': False}|rerank_only|28|1536.093|False|unjudged_results|
|{'backend': 'onnx_int8', 'threads': 4, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized'}|rerank_only|28|1553.570|False|unjudged_results|
|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True}|rerank_only|28|2494.566|True|all_three_metrics_nondecreasing|
|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}|hybrid_top50_plus_rerank_top10|28|2505.836|True|all_three_metrics_nondecreasing|
|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14'}|rerank_only|28|2609.920|True|all_three_metrics_nondecreasing|
|{'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized'}|rerank_only|28|2772.665|True|all_three_metrics_nondecreasing|
|{'backend': 'torch', 'threads': 8, 'batch': 2, 'buckets': False}|rerank_only|28|3250.435|True|all_three_metrics_nondecreasing|
|{'backend': 'torch', 'threads': 8, 'batch': 1, 'buckets': False}|rerank_only|28|3625.126|True|all_three_metrics_nondecreasing|
|{'backend': 'onnx_fp32', 'threads': 4, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized'}|rerank_only|28|3739.211|True|all_three_metrics_nondecreasing|
|{'backend': 'onnx_fp32', 'threads': 4, 'batch': 4, 'buckets': False}|rerank_only|28|3904.229|True|all_three_metrics_nondecreasing|

固定候选筛选仅测重排，no_spin补充筛选测完整Hybrid与重排，范围逐行标明；不同范围不能直接当作同一延迟口径。初始进程内线程切换尝试已中止，保留诊断但不纳入正式结果。

### 100题预验收

- {'backend': 'onnx_fp32', 'threads': 8, 'batch': 4, 'buckets': False, 'onnx_dir': 'models/reranker/onnx_optimized', 'affinity': '0,2,4,6,8,10,12,14', 'high_qos': True, 'spinning': False}：quality_pass=True，all_three_metrics_nondecreasing；证据：data\search\rerank_optimization_nospin_20261022\preflight_no_spin_0_onnx_fp32。

## 分组质量与退步

逐题配对指标见各正式目录paired_quality.json。下表将三轮同一查询的指标取平均，再按分组宏平均。

|分组|样本查询数|基线Recall/MRR/NDCG|优化Recall/MRR/NDCG|
|---|---:|---|---|
|primary_type:价格|15|0.272275/0.493333/0.369897|0.272275/0.493333/0.369897|
|primary_type:场景|15|0.386103/0.880000/0.869107|0.386103/0.880000/0.869107|
|primary_type:属性|20|0.296490/0.750000/0.699004|0.296490/0.750000/0.699004|
|primary_type:模糊|15|0.379479/0.833333/0.825020|0.379479/0.833333/0.825020|
|primary_type:精确|15|0.348366/0.955556/0.971179|0.348366/0.955556/0.971179|
|primary_type:长|10|0.323095/0.500000/0.482885|0.323095/0.500000/0.482885|
|primary_type:长尾|10|0.566516/0.950000/0.858106|0.566516/0.950000/0.858106|
|category:儿童水杯|5|0.424510/0.800000/0.759352|0.424510/0.800000/0.759352|
|category:儿童餐具|5|0.347143/0.866667/0.882777|0.347143/0.866667/0.882777|
|category:奶瓶|12|0.339337/0.683333/0.657020|0.339337/0.683333/0.657020|
|category:奶瓶刷|5|0.383997/0.740000/0.770395|0.383997/0.740000/0.770395|
|category:奶瓶清洗剂|8|0.480093/0.937500/0.934209|0.480093/0.937500/0.934209|
|category:奶粉|12|0.381294/0.812500/0.788944|0.381294/0.812500/0.788944|
|category:婴儿湿巾|5|0.274457/0.800000/0.800000|0.274457/0.800000/0.800000|
|category:拉拉裤|5|0.216117/0.650000/0.519866|0.216117/0.650000/0.519866|
|category:纸尿裤|10|0.443834/0.703333/0.706840|0.443834/0.703333/0.706840|
|category:辅食奶锅|33|0.317015/0.762626/0.677650|0.317015/0.762626/0.677650|

NDCG逐题提升0题、持平100题、退步0题。

## Redis混合请求（单独实验）

|构造重复比例|实际重排命中|平均ms|P50 ms|P95 ms|
|---|---:|---:|---:|---:|
|0%|0/20|2521.173|2577.816|2960.192|
|50%|10/20|1395.350|1269.735|3131.433|
|90%|18/20|261.193|7.544|2480.354|
|100%|20/20|6.874|6.508|8.723|

每场景20个真实请求，独立随机命名空间、实验TTL600秒，先预热一个精确查询；未使用语义近似命中或跨用户最终结果缓存。构造比例不是生产流量估计，不同场景的查询构成不同，质量按同一查询逐题与基线比较。

## 产物、启用与风险

各运行目录保存records.jsonl、candidates.jsonl、summary.json、paired_quality.json、run.json及源码快照。ONNX目录另存backend_artifact.json，记录实际文件SHA256；原始Torch权重SHA256也写入run.json。
若有unjudged_results.json，该方案的相应质量不能声称通过；原冻结标签不改，待新版本补标与确认后才能重新配对验收。
默认后端仍为Torch，没有中断或重启用户正在运行的服务。只有accepted=true时才生成validated_runtime.json，作为已验收配置；显式设置RERANK_BACKEND、产物目录和线程/批量，并使用记录的CPU亲和性重启后生效。
未固定CPU亲和性的首轮预检在SQ024检测到候选差异后中止；固定检索线程后完成100题预检与第一轮两组比较，第二轮遇到连续约12秒的慢请求后中止以筛选调度方案。原始记录及host_diagnostic_round2.json、cpu_sets.json保留在data/search/rerank_optimization_20261022；它们不冒充完整三轮验收，也不与后续相同亲和性正式数据混合。诊断尚不能确定慢请求具体原因，更不能归因于VPN。
仅使用亲和性的后续基线也出现持续慢请求并中止，随后在新目录中比较同样启用HighQoS的两组。不能断言系统自动QoS是先前慢请求的确切原因；所有中止数据保留，不属于完成的正式统计。
风险：INT8或FP32计算顺序可能改变近似并列；不能只看两题或14题就部署。缓存过期/失效与完整Agent的LLM、安全、数据库、排队仍须单独考虑；旧检查点可能因代码指纹改变而要求重新开始。
ONNX进程峰值内存约2.5GiB，高于Torch约1.3GiB，冷加载也更慢（每轮表中单列）。8个性能核及HighQoS配置是本机验证结果，换机器、并发负载和电池模式均须重新验证，不承诺完整Agent或所有单题小于2/3秒。
回滚：设置RERANK_BACKEND=torch、RERANK_THREADS=4、RERANK_BATCH_SIZE=4、RERANK_LENGTH_BUCKETS=false并重启；模型产物与冻结数据均保留。
完整实施说明与修改范围见docs/rerank_inference_optimization.md。
