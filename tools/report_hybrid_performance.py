"""Render a performance report only from completed real benchmark records."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    report = json.loads((args.directory / 'summary.json').read_text(encoding='utf-8'))
    if report['status'] != 'completed':
        raise ValueError('Completed measurement required')
    rows = report['summaries']
    by = {r['scenario']: r for r in rows}
    names = dict(baseline='无缓存基线', recall_cache_hot='仅召回缓存命中',
                 rank_cache_miss='重排缓存首次未命中', rank_cache_hot='召回及重排缓存热门命中',
                 batch8_buckets='batch8＋长度分桶', depth25='候选池25（未采用）')
    lines = ['# Hybrid + Rerank 性能分析与优化验收', '',
             f"真实运行：{report['started_at']} 至 {report['finished_at']}（UTC）。", '',
             '结论：热门缓存命中显著低于2秒；未命中未达到2秒。没有通过缩小候选池或跳过个性化降低质量。', '',
             '## 一致测试条件', '',
             f"固定search_v1：{len(report['query_ids'])}题，每类最前两题，ID：{', '.join(report['query_ids'])}。",
             f"同一商品快照、模型、线程数{report['threads']}、CPU、串行并发1；模型与索引预热后计时。每个场景{report['repeats']}轮，首次未命中仅1轮；NumPy线性百分位。",
             f"硬件：{report['cpu']}；模型和索引冷加载约{report['cold_load_ms']:.1f}ms，单独记录，不计入热请求表。",
             '正式测量期间未并行运行本任务的功能测试或其他模型基准；场景顺序固定，不能完全排除温度、频率、后台系统活动与顺序效应。',
             '测量对象为公共组件函数，包含检索/Redis/重排，不包含HTTP、完整Agent、外部LLM、SQLite或RAG。完整Agent额外步骤未被缓存跳过。',
             '这14题是开发回归子集，不能将指标与此前100题总体指标直接对比；小样本P95不是线上SLA。', '',
             '## 实测对比', '',
             '|方案|样本|P50 ms|P95 ms|召回命中/访问|重排命中/访问|Top10完全相同|',
             '|---|---:|---:|---:|---:|---:|---:|']
    for row in rows:
        def hit(kind):
            hits, misses = row[kind+'_hits'], row[kind+'_misses']
            return f'{hits}/{hits+misses}' if hits+misses else '未启用'
        lines.append(f"|{names[row['scenario']]}|{row['n']}|{row['p50_ms']:.3f}|{row['p95_ms']:.3f}|{hit('recall')}|{hit('rank')}|{row['equal_ids_count']}/{row['n']}|")
    lines += ['', '命中率按层分开统计。重排首次未命中场景中召回已命中，不能把两层计数混成“重排命中50%”。热门场景100%命中是人为构造重复流量，不是实际业务流量预测。', '',
              '## 瓶颈', '', '|基线阶段（包含子调用）|平均ms|', '|---|---:|']
    for stage, value in by['baseline']['stage_mean_ms'].items():
        lines.append(f'|{stage}|{value:.3f}|')
    forward = by['baseline']['stage_mean_ms']['rerank.forward']
    total = by['baseline']['stage_mean_ms']['ranking.compare']
    lines += ['', f'模型forward约占组件总时间的{forward/total:.2%}。BM25、Embedding、FAISS和融合均不是当前主要瓶颈；仅缓存召回无法省去重排forward。',
              '这些阶段为inclusive计时，不可将所有行相加；未出现数据库、外部API或RAG计时是因为这条组件链路不调用它们。', '',
              '## 质量与功能正确性', '', '|方案|可评分样本|Recall@10|MRR@10|NDCG@10|含分数的完整结果一致|',
              '|---|---:|---:|---:|---:|---:|']
    for row in rows:
        m = row['metrics']
        values = '|'.join(f'{m[k]:.6f}' if k in m else '未评估' for k in ('recall_at_10','mrr_at_10','ndcg_at_10'))
        lines.append(f"|{names[row['scenario']]}|{row['judged_n']}/{row['n']}|{values}|{row['exact_result_count']}/{row['n']}|")
    lines += ['', '缓存命中/未命中路线保留原分数与排名，不仅比较商品集合。batch8可能因浮点计算批次差异产生分数微差；没有证据证明其在所有查询上保持同样排序，且未明显加速，因此不默认启用。',
              '候选25产生新的未判断商品时不自动赋0分，因此无法证明质量不下降，不采用。未修改冻结标签以迎合方案，也未把未评分样本当成通过。',
              '个性化仍对全部已重排候选执行，最终Top10不跨用户共享。单元测试覆盖不同用户偏好、同用户偏好更新、CTR字段恢复、查询/商品/模型变更、TTL、故障降级、损坏缓存及返回对象隔离。', '',
              '## 缓存内容与成本', '',
              f"同一50候选的完整JSON约{report['payload_bytes']['full_candidates50']}字节；ID/分数约{report['payload_bytes']['ids_scores50']}字节（实际分数长度会影响大小）。",
              '只保存最终Top10 ID不适合当前个性化：用户偏好可能将第11～50名提升到前10。因此保存至多50个ID/原始相关性分数，再按当前用户选择Top10。',
              'TTL默认300秒；实验独立命名空间600秒。键绑定查询、候选内容/顺序、模型与推理配置。商品更新仍遵循索引重建和进程重启，不承诺热库存一致性。', '',
              '## 风险与达标边界', '',
              '- 新查询、过期、Redis失效或缓存被淘汰仍需模型推理，未命中仍可能超过2秒；不能声称所有查询P95已经低于2秒。',
              '- 当未命中几乎都超过2秒时，混合流量P95达标通常要求命中率高于约95%，还需实流量验证；不能用平均耗时取代P95。',
              '- Redis失败最多增加读写超时开销后降级，存在5秒冷却；热门冷查询并发首次请求可能重复计算，没有新增分布式锁。',
              '- 完整Agent还存在安全/LLM/SQLite/全局执行锁排队，公共组件优化不等于端到端达标。',
              '- 没有采用候选减少、截短文本、半精度或量化来换速度；下一步若必须让未命中也稳定小于2秒，需要独立评估推理后端/硬件，并重新验证质量。', '',
              '## 复现、修改与证据', '',
              '实测原始样本见records.jsonl；配置、计数与统计见summary.json；运行时核心代码及哈希见source_snapshot/和summary.json的code_sha256。',
              '运行：`python -m tools.benchmark_hybrid_rank --output <不存在的新目录>`；报告：`python -m tools.report_hybrid_performance <运行目录>`。',
              '主要实现：ranking/reranker.py（紧凑缓存及可配置推理）、retrieval/search_cache.py（紧凑结构校验）、retrieval/performance.py（阶段计时）；检索、Agent、SQLite、LLM和RAG插入计时，backend/metrics.py输出日志与缓存指标。',
              '相关测试：tests/test_rerank_performance.py；真实TTL/故障验收：tools/check_rerank_cache.py；明确预热热门查询：tools/warm_hybrid_rank.py。',
              '启用、失效、回滚和完整边界见docs/hybrid_rank_performance.md。', '']
    (args.directory / 'report.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
