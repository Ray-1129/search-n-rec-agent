# 无结果缓存的Hybrid + Rerank推理优化

本轮目标是原search_v1的100题：平均＜3000ms为阶段目标，≤2000ms为最终目标。保持两路各Top150、融合Top50、返回Top10、相同商品文本和512 token截断；三项总体相关性指标均不得低于同条件基线。热门Redis命中另列，不能代替无缓存验收。

## 最终正式结论

原100题×3轮、基线与优化各300次真实无缓存请求：平均3910.693→2656.930ms，P50 3892.462→2645.735ms，P95 4371.774→2996.299ms，平均下降32.06%。阶段目标（平均＜3000ms）已完成，最终目标（平均≤2000ms）未完成。Recall@10=0.356193、MRR@10=0.769333、NDCG@10=0.729180，三项总体指标均与同条件基线相同。

优胜配置是在第一版基础上关闭ORT空闲自旋：ONNX FP32融合图、8线程、batch4、无分桶、性能核亲和性及HighQoS；检索端Torch固定4线程。正式300次中Top10及顺序相同297次，余下是SQ021同等级商品的近似并列变化，逐题三项指标均相同。P95只是本地串行预热实验成绩，不代表完整Agent、冷启动或生产并发SLA。

完整证据：`data/search/rerank_optimization_nospin_20261022/report.md`、`outcome.json`及各`formal_no_spin_*`目录。原商品快照、原查询、两路各Top150、融合Top50、返回Top10、文本与512 token规则保持不变。默认仍为Torch，现有服务未主动重启；通过显式启动工具应用本轮已验收配置。

最终Redis独立场景各20次：实际命中0/20、10/20、18/20、20/20，平均分别2521.17、1395.35、261.19、6.87ms；这些不同重复比例下的构造流量不是生产命中率。80次逐题三项质量均与对应基线相同。真实TTL过期、缓存完整结果一致、不同材质偏好个性化一致、仅ID/分数载荷与Redis不可用降级均通过；启动工具`--check-only`通过。最终600条正式记录、源码/模型及冻结数据校验通过，相关70项回归通过，交付脚本语法检查通过。

主要限制：ONNX进程峰值内存约2.5GiB（Torch约1.3GiB），模型冷加载约6.4～6.6秒（Torch约3.9秒），不包含在预热延迟中；性能核编号与HighQoS只在本机验证。最终2秒目标仍未完成，INT8需补充标注后重新配对验收，未启用。完整Agent的外部LLM、并发排队和RAG不由这些组件指标覆盖。

## 第一版正式结论（保留作为优化对照）

100题×3轮、两组各300次真实无缓存请求：Torch基线平均3930.591ms、P50 3886.027ms、P95 4387.363ms；ONNX图融合FP32平均3275.637ms、P50 3264.243ms、P95 3648.873ms。平均降低16.66%，三项总体指标均相同（Recall@10=0.356193、MRR@10=0.769333、NDCG@10=0.729180）。阶段目标与最终目标均未完成。早先单轮2787.943ms只是预检，不能替代三轮验收。

正式配置为ONNX FP32、8线程、batch4、不分桶、独立优化产物目录、指定8个性能核和显式HighQoS；基线同样使用该CPU集合和HighQoS，Torch4线程。完整证据和独立Redis场景见`data/search/rerank_optimization_20261022/report.md`与`outcome.json`。现有服务未重启；已验收启动工具为显式选择，不代表默认服务已自动切换。

第一版分阶段汇总发现，重排forward已降至2768.774ms，但ONNX线程池存在时Embedding平均增至471.939ms（Torch基线6.015ms）。因此继续在独立`rerank_optimization_nospin_20261022`目录测试`RERANK_ONNX_SPINNING=false`，不覆盖第一版数据。该选项显式关闭ORT intra/inter空闲自旋，减少两个推理框架之间的CPU争用，进入缓存配置指纹；默认保留true，通过验收的启动工具按已验证配置设置。增加的开关、缓存失效和提供器异常测试后，相关70项回归通过。

关闭自旋的小规模完整链路中Embedding恢复约5ms，100题预检平均2665.948ms、P95 3051.422ms，三项质量指标相同；预检不替代三轮正式验收。方法依据：[ONNX Runtime线程池自旋说明](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)。

## 本轮修改范围

- 推理和缓存版本：`ranking/reranker.py`、`ranking/onnx_backend.py`，显式后端、线程参数、产物校验、后端/精度指纹及相同分词截断。
- 评测接口：`evaluation/search_evaluation.py`，后端/线程/禁用缓存参数和P50/P95，兼容历史离线复算。
- 准备和依赖：`tools/prepare_reranker_onnx.py`、`tools/optimize_reranker_onnx.py`、`requirements-rerank-onnx.txt`、`.env.example`。
- 实验与证据：`tools/rerank_experiment.py`、`tools/screen_rerank_cpu.py`、`tools/run_rerank_optimization.py`、`tools/benchmark_rerank_mixed.py`、`tools/report_rerank_optimization.py`、`tools/finalize_rerank_validation.py`。
- Windows诊断与显式启动：`tools/inspect_cpu_sets.py`、`tools/windows_process_qos.py`、`tools/serve_validated_search.py`。
- 验证：`tests/test_onnx_reranker.py`及扩展`tools/check_rerank_cache.py`；最终相关70项回归通过。首次全量测试运行发现新测试模拟导入顺序问题，修正后针对性重跑通过，未声称全量套件重新全部通过。
- 文档：本文件、`docs/hybrid_rank_performance.md`及README中的本轮链接。原冻结数据和历史报告未覆盖。

## 后端与模型准备

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-rerank-onnx.txt
.\.venv\Scripts\python.exe -m tools.prepare_reranker_onnx
.\.venv\Scripts\python.exe -m tools.optimize_reranker_onnx
```

本机使用CPU版PyTorch，AVX2，无CUDA。模型准备只读取原有`models/reranker`权重，在其`onnx/`子目录生成FP32和INT8产物、原模型与分词器校验和、导出/量化参数和依赖版本。已存在文件拒绝覆盖；FP32导出成功但量化失败后可使用`--quantize-only`继续。中文Windows路径下，ORT shape inference采用ModelProto/临时路径以规避其C++路径兼容问题。

导出采用opset17与动态batch/sequence；FP32从同一模型导出，INT8只量化常量MatMul/Gemm权重，per-channel、reduced-range。采用这些配置不代表质量已经通过，需要真实评测。

官方方法依据：[PyTorch ONNX导出接口](https://docs.pytorch.org/docs/2.14/onnx.html)、[ONNX Runtime动态量化与AVX2说明](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html)。

第二条图优化路线在独立的`models/reranker/onnx_optimized/`目录融合12个Attention、12个BiasGelu和24个SkipLayerNormalization，不使用GELU近似，不融合XLM-R位置Embedding。动态量化融合图时以已知FP32作为缺失中间类型的默认值，随后执行ONNX检查和实际推理验证。若量化中断，使用`tools.optimize_reranker_onnx --quantize-only`继续，已验证FP32文件不覆盖。通过`RERANK_ONNX_DIR`选择目录，其manifest指纹进入缓存版本。

## 接口、缓存与回滚

- 公共`score()`、`score_texts()`及`rerank_products()`返回结构保持不变。后端配置`RERANK_BACKEND=torch|onnx_fp32|onnx_int8`，默认仍为torch，无静默回退；ONNX未准备或哈希不符明确报错。
- `RERANK_THREADS`、`RERANK_BATCH_SIZE`和`RERANK_LENGTH_BUCKETS`控制推理配置。更改配置后重启进程；Torch线程设置是进程级的，正式测试隔离进程并记录线程数，未承诺多请求并发收益。
- 缓存键新增后端、精度、导出文件指纹及线程设置，防止FP32/INT8之间复用分数。继续只缓存个性化之前的结果，TTL、商品/查询变化、故障降级和用户隔离逻辑保留。
- `evaluation.search_evaluation`新增`--backend`、`--threads`、`--disable-cache`；汇总增加P50/P95，历史报告离线复算仍兼容。正式推理实验使用独立工具，不覆盖原数据或历史结果。
- 本轮只生成通过验收的推荐配置文件，不中断用户现有服务，不修改Torch默认后端。显式设置`RERANK_BACKEND=torch`并重启即可回滚。

## 实验阶段与复现

```powershell
$env:OMP_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
.\.venv\Scripts\python.exe -m tools.rerank_experiment --output data/search/rerank_optimization_NEW/capture --backend torch --threads 4 --batch 4 --scope all
.\.venv\Scripts\python.exe -m tools.run_rerank_optimization --root data/search/rerank_optimization_NEW --phase screen
.\.venv\Scripts\python.exe -m tools.run_rerank_optimization --root data/search/rerank_optimization_NEW --phase screen_optimized
.\.venv\Scripts\python.exe -m tools.run_rerank_optimization --root data/search/rerank_optimization_NEW --phase formal
```

1. capture阶段重新运行全部100题真实检索与重排，保存每题Top50商品、输入文本/顺序哈希、完整50分数、Top10、标签和逐阶段计时。
2. CPU筛选固定SQ001与SQ013，比较线程1/2/4/8、批量1/2/4及分桶开关，共24个配置。每个配置隔离进程，模型用2件候选预热；首题耗时超过同题基线两倍则早停，150秒仍无法完成的配置记超时，不冒充两题完整结果。最快两个完整配置再执行七类各两题、两轮评测；ONNX FP32与INT8各执行相同14题两轮。此阶段只计固定候选的重排时间，不能混入最终完整链路统计。
3. 按速度依次对14题质量通过的方案进行100题预验收。每次重新真实召回并严格对照候选、文本、顺序和召回分哈希；不同输入不允许声称是同条件优化。未判断返回商品导出清单，质量验收暂停，不能当作0分或自动通过。
4. 基线与通过100题预验收的方案各执行三轮完整100题，分别加载于隔离进程，按基线/优化、优化/基线、基线/优化顺序串行执行。禁止同时运行其他模型或测试。报告冷加载、进程峰值内存、平均值/P50/P95、每轮和分组质量。

所有正式样本关闭召回与重排结果缓存，并显式注入实际scorer，保证每题重新执行模型。阶段日志写入`records.jsonl`，候选写入`candidates.jsonl`，源码快照和SHA256、发布数据哈希及模型修订写入`run.json`。

GitHub同步使用`data/search/** -text`保留原始证据字节及SHA256；模型权重不上传，按准备命令本地生成。Git将项目Python源码规范化为LF时，启动和离线校验仅允许经原始快照哈希验证后的CRLF/LF转换，其他源码变化仍拒绝。同步前使用独立暂存内容目录完成70项相关回归及配置检查，Word导出、search_v2草稿等无关改动另行保留。

检索端的PyTorch固定4线程，ONNX Runtime线程数独立设置，避免调整重排线程时同时改变Embedding数值。首轮预检在SQ024检测到候选哈希变化后中止，原证据保留于`preflight_3_onnx_fp32/input_mismatch.json`；修正后的实验使用`preflight_v2_`目录，不将中止样本计入验收。

持续运行时出现约12秒的慢请求后，补充性能核亲和性筛选。通过Windows `GetSystemCpuSetInformation`实际枚举确认本机0/2/4/6/8/10/12/14各属于不同性能核，不根据CPU型号猜编号。两题诊断后扩展为14题两轮；最终基线和候选均使用相同CPU集合，完整预检与三轮正式记录使用`preflight_affinity_`及`formal_affinity_`新目录。该设置仅限实验进程，不改电源计划；旧慢样本保留但不与新配置混算。尚不能仅凭这些诊断证明先前慢请求是调度引起。

亲和性实验命令：在调度工具的`--phase screen_affinity`和`--phase formal`后均传`--affinity 0,2,4,6,8,10,12,14`。换机器时先重新枚举，不复用这些编号。Windows拓扑字段解释见[微软CPU Set文档](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_cpu_set_information)。

亲和性不能保证消除慢请求：后续Torch基线同样出现持续约12秒的请求，原实验中止，不能冒充完成验收。进一步在新进程显式请求Windows HighQoS（`--high-qos`），仅设置当前进程的执行速度节能控制位，随后读取状态校验；不修改电源计划、优先级或其他进程。基线和候选同样启用，记录于`run.json.process_qos`，正式目录为`formal_high_qos_*`。系统此前返回ControlMask=0、StateMask=0，未发现显式EcoQoS，不能据此断言自动QoS是慢请求原因。参见[微软进程QoS文档](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation)。

仅当三轮正式验收生成`validated_runtime.json`后，可用以下工具核对和启动配置。它检查冻结数据、相关源码、原始权重和ONNX产物，设置记录的亲和性/QoS及独立推理线程；不会替你停止已有服务。更换机器或更新源码/模型后应重新验收。

```powershell
.\.venv\Scripts\python.exe -m tools.serve_validated_search --validation-root data/search/rerank_optimization_nospin_20261022 --check-only
.\.venv\Scripts\python.exe -m tools.serve_validated_search --validation-root data/search/rerank_optimization_nospin_20261022 --port 8000
```

14题和100题均为已用于开发的数据，不称为独立泛化测试。量化质量不合格或出现未判断商品的方案不能启用；如需继续验证，应在新标注版本中审核这些商品后，对基线与候选一起重算，冻结search_v1保持不变。
