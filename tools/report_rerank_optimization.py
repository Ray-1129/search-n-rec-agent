"""Render the cache-free acceptance and separate Redis results from persisted evidence."""
import argparse
from pathlib import Path
from statistics import mean

from evaluation import search_dataset as ds


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    root=args.root
    outcome=ds.read_json(root/'outcome.json')
    if outcome['status']!='completed':raise ValueError('Completed formal experiments required')
    capture=ds.read_json(root/'capture'/'summary.json')
    lines=['# 原100题Hybrid + Rerank无缓存推理优化报告','',
           '## 验收结论','',
           f"阶段目标（平均＜3000ms）：{'已完成' if outcome['phase_target_met'] else '未完成'}。",
           f"最终目标（平均≤2000ms）：{'已完成' if outcome['final_target_met'] else '未完成'}。",
           f"通过速度与质量门槛：{outcome['accepted']}；最终候选配置：{outcome['chosen']}。",'',
           '正式比较均为原search_v1的100题×3轮，真实检索与重排，无结果缓存、无外部API调用。',
           '保持BM25和Vector各Top150、RRF Top50、原文本及512 token截断、返回Top10；每题输入候选及顺序哈希与基线一致。',
           '模型在每个隔离进程中以2件候选预热；并发1。三轮顺序为基线→优化、优化→基线、基线→优化，冷加载单列。',
           f"正式两组均使用相同CPU亲和性：{outcome['chosen'].get('affinity','由操作系统调度')}；检索端Torch固定4线程，重排线程独立记录。",
           f"两组显式HighQoS设置：{outcome['chosen'].get('high_qos',False)}；状态记录于run.json，仅限进程，不修改系统电源计划。",
           '100题是已用于开发的回归数据，不是独立泛化测试。P95为本地串行样本百分位，不是完整Agent或生产负载SLA。','',
           '## 正式结果','',
           '|方案|样本|平均ms|P50 ms|P95 ms|Recall@10|MRR@10|NDCG@10|质量通过|',
           '|---|---:|---:|---:|---:|---:|---:|---:|---|']
    for kind,s in outcome['summaries'].items():
        m=s['metrics']
        lines.append(f"|{kind}|{s['n']}|{s['mean_ms']:.3f}|{s['p50_ms']:.3f}|{s['p95_ms']:.3f}|{m['recall_at_10']:.6f}|{m['mrr_at_10']:.6f}|{m['ndcg_at_10']:.6f}|{s['quality_pass']}|")
    if 'optimized' in outcome['summaries']:
        a,b=outcome['summaries']['baseline'],outcome['summaries']['optimized']
        lines += ['',f"相对同条件基线平均耗时下降{1-b['mean_ms']/a['mean_ms']:.2%}；优化方案Top10及顺序与采集基线相同{b['equal_top10']}/{b['n']}次。允许排序变化，但总体三项指标均必须不下降。"]
    if outcome['chosen'].get('spinning') is False:
        lines += ['', '### 优化原理','',
                  '同一BGE模型导出FP32并融合12个Attention、12个BiasGelu和24个SkipLayerNormalization，不改变权重、输入文本和截断规则；CPU参数固定为重排8线程、batch4，检索Torch4线程。',
                  '显式关闭ORT intra/inter空闲自旋，减少ORT与Torch Embedding线程池之间的CPU争用。第一版仍自旋时Embedding平均471.939ms、整体3275.637ms；本轮阶段结果见下表。第一版完整对照保留在data/search/rerank_optimization_20261022，不能用其预检或缓存命中替代本轮验收。',
                  'Redis只缓存个性化之前的候选ID/相关性分数，从当前候选恢复商品字段，再执行当前用户偏好、硬条件及安全流程；不共享最终个性化Top10。缓存键绑定精确查询、候选文本与顺序、后端、精度、模型产物和自旋设置，默认TTL300秒。',
                  '只缓存最终Top10会丢失个性化重新排序需要的其他候选，因此采用至多50个ID/分数的紧凑相关性缓存；不保存完整图片、标题、价格或最终用户综合分。商品内容变更换键；现有商品文件更新仍需重建索引并重启，TTL不能代替这一流程。',
                  'INT8在14题中虽更快，但产生未标注商品，因此停在质量未验收状态，未作为优胜配置。其unjudged_results.json需在新标注版本审核，不能给缺失标签赋0。']
    validation=root/'validation.json'
    if validation.exists():
        evidence=ds.read_json(validation)
        lines += ['', '### 正式样本分阶段计时','', '|阶段（含子阶段，不能相加）|基线平均ms|优化平均ms|','|---|---:|---:|']
        stage=evidence['stage_means_ms']
        for name in ('retrieval.bm25','retrieval.embedding','retrieval.faiss','retrieval.rrf',
                     'retrieval.hybrid','rerank.tokenize','rerank.forward','rerank.products'):
            lines.append(f"|{name}|{stage['baseline'].get(name,0):.3f}|{stage['optimized'].get(name,0):.3f}|")
        lines += ['', '该组件热路径没有RAG、商品SQL查询或外部API；不编造这些环节的耗时。',
                  f"FP32全部50分数的最大绝对变化为{evidence['max_fp32_logit_abs_delta']:.9g}；Redis {evidence['redis_paired_query_count']}个请求逐题三项质量均与对应基线一致。",
                  f"相关回归通过{evidence['regression']['passed']}项，未声称全量测试套件重新全部通过。真实Redis TTL/个性化/故障验收见cache_acceptance.json，逐条证据校验见validation.json。"]
    lines += ['',f"前置100题采集平均{capture['mean_ms']:.3f}ms，三指标为{capture['metrics']}；历史3767.35ms仅为参考，不与不同运行环境直接相减。",'',
              '## 每轮与运行资源','',
              '|轮次/方案|平均ms|P95 ms|冷加载ms|进程峰值MiB|配置|','|---|---:|---:|---:|---:|---|']
    for entry in outcome['schedule']:
        directory=Path(entry['directory'])
        s=ds.read_json(directory/'summary.json');run=ds.read_json(directory/'run.json')
        lines.append(f"|{entry['round']}/{entry['kind']}|{s['mean_ms']:.3f}|{s['p95_ms']:.3f}|{run['cold_load_ms']:.2f}|{run['max_rss_bytes']/1024**2:.1f}|{entry['config']}|")
    lines += ['', '正式测量期间不并行运行本任务的其他模型或测试；仍无法完全排除操作系统后台活动和CPU频率波动。', '',
              '## 四种方法比较','',
              '|方法|验证与采用标准|','|---|---|',
              '|Redis紧凑缓存|仅作为热门请求优化，命中与混合流量单独报告，不用于无缓存达标|',
              '|CPU线程/批量/长度分桶/亲和性|24配置初筛，最快两个完整配置再跑14题×2；补测经系统CPU拓扑确认的性能核亲和性；超时与早停保留原始记录|',
              '|ONNX Runtime FP32|同一权重、动态形状、CPU图优化，检查FP32数值与质量|',
              '|ONNX Runtime INT8|常量MatMul/Gemm动态量化，AVX2 reduced-range；质量下降或未判断商品均不启用|','',
              '### 14题筛选','',
              '|配置|测量范围|完整样本|平均ms|质量通过|原因|','|---|---|---:|---:|---|---|']
    for entry in ds.read_json(root/'screen_selection.json'):
        s=entry.get('summary',{})
        run_path=Path(entry['directory'])/'run.json'
        measurement=ds.read_json(run_path).get('measurement','unknown') if run_path.exists() else 'incomplete'
        lines.append(f"|{entry['config']}|{measurement}|{s.get('n',0)}|{s.get('mean_ms',float('nan')):.3f}|{entry['quality_pass']}|{entry['reason']}|")
    lines += ['', '固定候选筛选仅测重排，no_spin补充筛选测完整Hybrid与重排，范围逐行标明；不同范围不能直接当作同一延迟口径。初始进程内线程切换尝试已中止，保留诊断但不纳入正式结果。', '',
              '### 100题预验收','']
    for entry in ds.read_json(root/'preflight_selection.json'):
        lines.append(f"- {entry['config']}：quality_pass={entry['quality_pass']}，{entry['reason']}；证据：{entry['directory']}。")
    lines += ['', '## 分组质量与退步','',
              '逐题配对指标见各正式目录paired_quality.json。下表将三轮同一查询的指标取平均，再按分组宏平均。','',
              '|分组|样本查询数|基线Recall/MRR/NDCG|优化Recall/MRR/NDCG|','|---|---:|---|---|']
    grouped={kind:[] for kind in ('baseline','optimized')}
    for entry in outcome['schedule']:
        grouped[entry['kind']]+=ds.read_rows(Path(entry['directory'])/'records.jsonl')
    if grouped['optimized']:
        for dimension in ('primary_type','category'):
            for name in sorted({r[dimension] for r in grouped['baseline']}):
                summaries=[]
                for kind in ('baseline','optimized'):
                    rows=[r for r in grouped[kind] if r[dimension]==name]
                    summaries.append('/'.join(f"{mean(r['metrics'][k] for r in rows):.6f}" for k in ('recall_at_10','mrr_at_10','ndcg_at_10')))
                lines.append(f"|{dimension}:{name}|{len({r['query_id'] for r in grouped['baseline'] if r[dimension]==name})}|{summaries[0]}|{summaries[1]}|")
        by_id={qid:mean(r['metrics']['ndcg_at_10'] for r in grouped['baseline'] if r['query_id']==qid)
               for qid in {r['query_id'] for r in grouped['baseline']}}
        deltas={qid:mean(r['metrics']['ndcg_at_10'] for r in grouped['optimized'] if r['query_id']==qid)-v for qid,v in by_id.items()}
        lines += ['',f"NDCG逐题提升{sum(v>1e-12 for v in deltas.values())}题、持平{sum(abs(v)<=1e-12 for v in deltas.values())}题、退步{sum(v< -1e-12 for v in deltas.values())}题。",'']
    mixed=root/'redis_mixed'/'summary.json'
    lines += ['## Redis混合请求（单独实验）','']
    if mixed.exists() and ds.read_json(mixed)['status']=='completed':
        data=ds.read_json(mixed)
        lines += ['|构造重复比例|实际重排命中|平均ms|P50 ms|P95 ms|','|---|---:|---:|---:|---:|']
        for s in data['scenarios']:
            lines.append(f"|{s['repeat_percentage']}%|{s['hits']}/{s['hits']+s['misses']}|{s['mean_ms']:.3f}|{s['p50_ms']:.3f}|{s['p95_ms']:.3f}|")
        lines += ['', '每场景20个真实请求，独立随机命名空间、实验TTL600秒，先预热一个精确查询；未使用语义近似命中或跨用户最终结果缓存。构造比例不是生产流量估计，不同场景的查询构成不同，质量按同一查询逐题与基线比较。']
    else:lines.append('尚未完成，不能用历史缓存数字替代本轮结果。')
    lines += ['', '## 产物、启用与风险','',
              '各运行目录保存records.jsonl、candidates.jsonl、summary.json、paired_quality.json、run.json及源码快照。ONNX目录另存backend_artifact.json，记录实际文件SHA256；原始Torch权重SHA256也写入run.json。',
              '若有unjudged_results.json，该方案的相应质量不能声称通过；原冻结标签不改，待新版本补标与确认后才能重新配对验收。',
              '默认后端仍为Torch，没有中断或重启用户正在运行的服务。只有accepted=true时才生成validated_runtime.json，作为已验收配置；显式设置RERANK_BACKEND、产物目录和线程/批量，并使用记录的CPU亲和性重启后生效。',
              '未固定CPU亲和性的首轮预检在SQ024检测到候选差异后中止；固定检索线程后完成100题预检与第一轮两组比较，第二轮遇到连续约12秒的慢请求后中止以筛选调度方案。原始记录及host_diagnostic_round2.json、cpu_sets.json保留在data/search/rerank_optimization_20261022；它们不冒充完整三轮验收，也不与后续相同亲和性正式数据混合。诊断尚不能确定慢请求具体原因，更不能归因于VPN。',
              '仅使用亲和性的后续基线也出现持续慢请求并中止，随后在新目录中比较同样启用HighQoS的两组。不能断言系统自动QoS是先前慢请求的确切原因；所有中止数据保留，不属于完成的正式统计。',
              '风险：INT8或FP32计算顺序可能改变近似并列；不能只看两题或14题就部署。缓存过期/失效与完整Agent的LLM、安全、数据库、排队仍须单独考虑；旧检查点可能因代码指纹改变而要求重新开始。',
              'ONNX进程峰值内存约2.5GiB，高于Torch约1.3GiB，冷加载也更慢（每轮表中单列）。8个性能核及HighQoS配置是本机验证结果，换机器、并发负载和电池模式均须重新验证，不承诺完整Agent或所有单题小于2/3秒。',
              '回滚：设置RERANK_BACKEND=torch、RERANK_THREADS=4、RERANK_BATCH_SIZE=4、RERANK_LENGTH_BUCKETS=false并重启；模型产物与冻结数据均保留。',
              '完整实施说明与修改范围见docs/rerank_inference_optimization.md。','']
    (root/'report.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':main()
