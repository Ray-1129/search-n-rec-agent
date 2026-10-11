"""Reproducible Chinese reports from immutable per-trial journals; no live calls."""
import csv
import html
import json
from collections import Counter
from statistics import mean

from evaluation.model_comparison import (MODELS, read_json, read_jsonl, write_json, digest,
                                         dataset_hashes, json_hash)
from evaluation.model_comparison_metrics import score_trial, aggregate_cost, paired_bootstrap, percentile


def average(values):
    return mean(values) if values else None


def fmt(value, percent=False):
    if value is None:
        return '未知／不适用'
    if isinstance(value, bool):
        return '是' if value else '否'
    return f'{value * 100:.2f}%' if percent else f'{value:.6f}' if isinstance(value, float) else str(value)


def aggregate(questions, records, scores, events, card, phase):
    planned = len(questions)
    rows = [records[q['id']] for q in questions if q['id'] in records]
    selected_events = [e for e in events if e.get('phase') == phase]
    cost = aggregate_cost(selected_events, card)
    latency = [r['latency_ms'] for r in rows if r.get('latency_ms') is not None]
    success = [r['latency_ms'] for r in rows if r.get('latency_ms') is not None and
               (r['status'] in ('completed', 'clarify', 'out_of_scope') if phase == 'main' else bool(r.get('plan')))]
    result = dict(planned=planned, executed=len(rows), missing=planned - len(rows), cost=cost,
                  mean_trial_ms=average(latency), p95_trial_ms=percentile(latency, .95),
                  mean_success_ms=average(success), p95_success_ms=percentile(success, .95),
                  average_trial_cny=cost['total_cny'] / len(rows) if cost['total_cny'] is not None and rows else None,
                  http_failures=sum(e.get('event') == 'request' and bool(e.get('error')) for e in selected_events),
                  invalid_validations=sum(e.get('event') == 'validation' and e.get('valid') is False for e in selected_events),
                  truncated_requests=sum(e.get('event') == 'request' and e.get('finish_reason') == 'length' for e in selected_events),
                  actual_models=dict(Counter(e['actual_model'] for e in selected_events
                                            if e.get('event') == 'request' and e.get('actual_model'))))
    requests = [e for e in selected_events if e.get('event') == 'request']
    request_latency = [e['latency_ms'] for e in requests]
    success_request_latency = [e['latency_ms'] for e in requests if not e.get('error')]
    result.update(mean_request_ms=average(request_latency), p95_request_ms=percentile(request_latency, .95),
                  mean_success_request_ms=average(success_request_latency),
                  p95_success_request_ms=percentile(success_request_latency, .95))
    if phase == 'plan':
        valid = [r for r in rows if r.get('plan') is not None and r['status'] != 'failed']
        result.update(plan_valid_rate=len(valid) / planned, failed=sum(r['status'] == 'failed' for r in rows),
                      search_methods=dict(Counter(r['plan']['steps'][2]['method'] for r in valid)))
        return result
    per_question = [scores[q['id']] for q in questions]
    for key in ('intent_correct', 'status_correct', 'failed', 'wrong_clarify', 'wrong_recommendation', 'hard_violation'):
        result[key] = sum(s[key] for s in per_question) / planned
    for key in ('recall@5', 'recall@10', 'ndcg@5', 'ndcg@10', 'hit@5', 'hit@10', 'correct_empty'):
        values = [s[key] for s in per_question if key in s]
        result[key] = average(values)
        result[key + '_denominator'] = len(values)
    fields = sorted({f for q in questions for f in q['check_fields']})
    result['fields'] = {f: dict(correct=sum(s['fields'].get(f, False) for s in per_question),
                                denominator=sum(f in s['fields'] for s in per_question)) for f in fields}
    result['states'] = {}
    for state in ('ready', 'clarify', 'out_of_scope'):
        subset = [scores[q['id']] for q in questions if q['expected']['status'] == state]
        result['states'][state] = dict(denominator=len(subset), correct=sum(s['status_correct'] for s in subset),
                                      accuracy=average([s['status_correct'] for s in subset]))
    return result


def choose_cases(questions, scores):
    groups = {name: [] for name in ('A胜', 'B胜', '共同正确', '共同错误')}
    def quality(s):
        return (-s['hard_violation'], -s['failed'], s['intent_correct'], s.get('ndcg@10', 0))
    for q in questions:
        a, b = scores['default'][q['id']], scores['qwen_plus'][q['id']]
        qa, qb = quality(a), quality(b)
        group = 'A胜' if qa > qb else 'B胜' if qb > qa else '共同正确' if a['intent_correct'] else '共同错误'
        groups[group].append(q['id'])
    selected = []
    for group, ids in groups.items():
        selected.extend({'id': pid, 'type': group} for pid in ids[:2])
    if len(selected) < 6:
        used = {c['id'] for c in selected}
        for group, ids in groups.items():
            for pid in ids:
                if pid not in used and len(selected) < 6:
                    selected.append({'id': pid, 'type': group})
                    used.add(pid)
    return selected, {name: len(ids) for name, ids in groups.items()}


def recommendation(summary, paired, complete, smoke):
    if smoke:
        return '本报告仅为10道独立调试题的冒烟诊断，标签尚未人工确认；不得作为100题正式实验或模型选型结论。'
    if not complete:
        return '正式批次尚未完整结束；缺失题暂计失败，仅供进度诊断，不给出模型选型结论。'
    a, b = summary['default']['main'], summary['qwen_plus']['main']
    labels = {'default': 'DeepSeek Flash', 'qwen_plus': '千问 Plus'}
    for key, title in [('hard_violation', '硬条件违规率'), ('wrong_recommendation', '应追问或范围外却推荐商品的比例'), ('failed', '整题失败率')]:
        if a[key] != b[key]:
            chosen = 'default' if a[key] < b[key] else 'qwen_plus'
            return f'本批优先推荐{labels[chosen]}：{title}较低。仍需结合逐题错误和检索指标判断；不将本批结果外推为普遍能力。'
    effects = {}
    for key in ('intent_correct', 'ndcg@10', 'recall@10'):
        ci = paired.get(key)
        if ci and ci['ci95'][0] > 0:
            effects[key] = 'qwen_plus'
        elif ci and ci['ci95'][1] < 0:
            effects[key] = 'default'
    if len(set(effects.values())) > 1:
        return '意图与检索指标存在方向相反的可靠差异，本批不能给出统一效果赢家；报告保留各项差异供业务取舍。'
    if effects:
        winner = next(iter(effects.values()))
        return f'本批效果优先推荐{labels[winner]}：配对区间支持其在{", ".join(effects)}上的优势；其他指标仍需参照表格。'
    text = '本批题目未证明明显效果优势；这不等于证明两模型效果相同。'
    ca, cb = a['cost']['total_cny'], b['cost']['total_cny']
    if ca is not None and cb is not None and ca != cb:
        winner = 'default' if ca < cb else 'qwen_plus'
        savings = (max(ca, cb) - min(ca, cb)) / max(ca, cb) if max(ca, cb) else 0
        return text + f' 按本批完整用量与冻结官方价格估算，推荐{labels[winner]}以降低成本（约节省{savings:.2%}），账户实际扣费以账单为准。'
    if a['mean_success_ms'] is not None and b['mean_success_ms'] is not None:
        winner = 'default' if a['mean_success_ms'] <= b['mean_success_ms'] else 'qwen_plus'
        return text + f' 成本尚不能可靠区分，成功请求平均耗时较低的是{labels[winner]}，可作为速度优先的暂定选择。'
    return text + ' 成本或时延证据不足，暂不推荐切换默认模型。'


def report_run(run_directory, allow_report_revision=False):
    from pathlib import Path
    from urllib.parse import urlencode
    run_directory = Path(run_directory)
    meta = read_json(run_directory / 'run.json')
    signature = meta['signature']
    directory = Path(meta['dataset_directory'])
    if dataset_hashes(directory) != signature['dataset_hashes']:
        raise ValueError('Dataset changed since run; cannot rescore against different labels')
    if signature.get('freeze_sha256') and digest(directory / 'freeze.json') != signature['freeze_sha256']:
        raise ValueError('Freeze attestation changed')
    # Report generation uses the same scorer as execution, never silently rescoring with changed code.
    for name in ('evaluation/model_comparison_metrics.py', 'evaluation/model_comparison_report.py'):
        from retrieval.catalog import ROOT
        original_hash = signature['runtime']['source_hashes'][name]
        current_hash = digest(ROOT / name)
        if current_hash != original_hash:
            if name.endswith('model_comparison_report.py') and allow_report_revision:
                write_json(run_directory / 'report_revision.json', dict(original_sha256=original_hash,
                    revised_sha256=current_hash, scoring_unchanged=True, additional_api_calls=0,
                    reason='报告决策先检查错误推荐，再检查请求失败；完善解释，不修改评分、题集或模型输出。'))
                continue
            raise ValueError('Report/scoring code changed; use the recorded code version')
    prefix = 'smoke_' if signature['smoke'] else ''
    questions = read_jsonl(directory / f'{prefix}questions.jsonl')
    qrels = {r['id']: r['grades'] for r in read_jsonl(directory / f'{prefix}qrels.jsonl')}
    products = {p['product_id']: p for p in read_jsonl(directory / 'products.jsonl')}
    rows, events = read_jsonl(run_directory / 'results.jsonl'), read_jsonl(run_directory / 'events.jsonl')
    records = {(r['phase'], r['question_id'], r['model']): r for r in rows}
    if len(records) != len(rows):
        raise ValueError('Duplicate per-trial records')
    expected_keys = {(phase, q['id'], model) for phase in signature['phases'] for q in questions for model in MODELS}
    if set(records) - expected_keys:
        raise ValueError('Unexpected trial keys')
    complete = bool(set(records) == expected_keys and (run_directory / 'completion.json').exists() and
                (signature['smoke'] or (meta['human_review'] and signature.get('freeze_sha256'))))
    if complete and read_json(run_directory / 'completion.json')['signature_sha256'] != json_hash(signature):
        raise ValueError('Completion signature mismatch')
    scores = {}
    summaries, grouped = {}, {}
    for model in MODELS:
        main = {q['id']: records.get(('main', q['id'], model), {'status': 'failed', 'result_ids': []}) for q in questions}
        scores[model] = {q['id']: score_trial(q, main[q['id']], qrels.get(q['id'], {}), products) for q in questions}
        summaries[model], grouped[model] = {}, {}
        model_events = [e for e in events if e['model'] == model]
        for phase in signature['phases']:
            phase_rows = {q['id']: records[(phase, q['id'], model)] for q in questions if (phase, q['id'], model) in records}
            card = signature['prices'].get('models', {}).get(model)
            summaries[model][phase] = aggregate(questions, phase_rows, scores[model], model_events, card, phase)
        if 'main' in signature['phases']:
            for group in dict.fromkeys(q['group'] for q in questions):
                selected = [q for q in questions if q['group'] == group]
                phase_rows = {q['id']: main[q['id']] for q in selected if ('main', q['id'], model) in records}
                selected_events = [e for e in model_events if e['question_id'] in {q['id'] for q in selected}]
                grouped[model][group] = aggregate(selected, phase_rows, scores[model], selected_events,
                                                  signature['prices'].get('models', {}).get(model), 'main')
    paired = {}
    if 'main' in signature['phases']:
        for key in ('intent_correct', 'status_correct', 'failed', 'hard_violation', 'ndcg@5', 'ndcg@10', 'recall@5', 'recall@10'):
            ids = [q['id'] for q in questions if key in scores['default'][q['id']] and key in scores['qwen_plus'][q['id']]]
            paired[key] = paired_bootstrap([scores['default'][pid][key] for pid in ids], [scores['qwen_plus'][pid][key] for pid in ids])
    cases, case_counts = choose_cases(questions, scores) if 'main' in signature['phases'] else ([], {})
    choice = recommendation(summaries, paired, complete, signature['smoke']) if 'main' in signature['phases'] else '仅规划诊断，没有主实验结果，不能据此选型。'
    payload = dict(smoke=signature['smoke'], complete=complete, human_review=meta['human_review'],
                   summaries=summaries, by_group=grouped, paired_bootstrap=paired,
                   case_counts=case_counts, cases=cases, recommendation=choice)
    write_json(run_directory / 'summary.json', payload)
    with (run_directory / 'paired.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        fields = ['id', 'group', 'query', 'model', 'status', 'intent_correct', 'status_correct',
                  'failed', 'hard_violation', 'wrong_clarify', 'wrong_recommendation',
                  'recall@5', 'recall@10', 'ndcg@5', 'ndcg@10', 'hit@5', 'hit@10', 'latency_ms']
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        if 'main' in signature['phases']:
            for q in questions:
                for model in MODELS:
                    r = records.get(('main', q['id'], model), {})
                    s = scores[model][q['id']]
                    writer.writerow(dict(id=q['id'], group=q['group'], query=q['query'], model=model,
                        status=r.get('status', 'missing'), latency_ms=r.get('latency_ms'),
                        **{key: s.get(key) for key in fields[5:-1]}))
    with (run_directory / 'paired_differences.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        metrics = ['intent_correct', 'status_correct', 'failed', 'hard_violation', 'recall@5', 'recall@10', 'ndcg@5', 'ndcg@10']
        writer = csv.DictWriter(stream, fieldnames=['id', 'group', 'query'] + ['delta_' + m for m in metrics])
        writer.writeheader()
        if 'main' in signature['phases']:
            for q in questions:
                a, b = scores['default'][q['id']], scores['qwen_plus'][q['id']]
                writer.writerow(dict(id=q['id'], group=q['group'], query=q['query'],
                    **{'delta_' + m: b[m] - a[m] if m in a and m in b else None for m in metrics}))
    lines = ['# DeepSeek Flash 与千问 Plus 对比', '', choice, '',
             f'批次状态：{"完整" if complete else "未完成"}；正式标注人工确认：{fmt(meta["human_review"])}；'
             f'题数：{len(questions)}；类型：{"冒烟调试（非正式实验）" if signature["smoke"] else "正式配对实验"}。', '',
             '数据为2万条合成商品目录，不代表真实用户或真实商品市场的泛化表现。',
             '主实验固定规则规划、智能意图理解、Top K=10、无画像、无对话历史；规划诊断仅生成计划。',
             '查询扩展与过滤依赖模型意图，最终推荐文案为规则生成。模型别名可能被厂商更新，实际返回模型名已记录。', '',
             '## 对比表', '', '|维度|DeepSeek Flash（A）|千问 Plus（B）|', '|---|---:|---:|']
    if 'main' in signature['phases']:
        metrics = [('planned', '测试Query数量', False), ('executed', '已完成尝试数', False),
                   ('intent_correct', '意图识别正确率', True), ('status_correct', '状态正确率', True),
                   ('recall@5', 'Recall@5', True), ('recall@10', 'Recall@10', True),
                   ('ndcg@5', 'NDCG@5', False), ('ndcg@10', 'NDCG@10', False),
                   ('hit@5', 'Top-5命中率', True), ('hit@10', 'Top-10命中率', True),
                   ('failed', '整题失败率', True), ('wrong_clarify', '错误追问率', True),
                   ('wrong_recommendation', '错误推荐率', True), ('hard_violation', '硬条件违规率', True),
                   ('mean_trial_ms', '整题平均耗时（ms）', False), ('p95_trial_ms', '整题P95（ms）', False),
                   ('mean_success_ms', '成功整题平均耗时（ms）', False), ('p95_success_ms', '成功整题P95（ms）', False),
                   ('mean_success_request_ms', '成功API请求平均耗时（ms）', False),
                   ('http_failures', 'HTTP/网络失败次数', False), ('invalid_validations', '校验失败事件数', False),
                   ('truncated_requests', '截断请求数', False)]
        for key, title, percent in metrics:
            values = [fmt(summaries[m]['main'].get(key), percent) for m in MODELS]
            lines.append(f'|{title}|{values[0]}|{values[1]}|')
        for key, title in [('input_tokens', '输入Token总量'), ('output_tokens', '输出Token总量'), ('cache_hit_tokens', '缓存命中Token')]:
            values = [fmt(summaries[m]['main']['cost'][key]['total']) +
                      f'（已知{summaries[m]["main"]["cost"][key]["known_sum"]}，未知请求{summaries[m]["main"]["cost"][key]["unknown_requests"]}）' for m in MODELS]
            lines.append(f'|{title}|{values[0]}|{values[1]}|')
        for key, title in [('total_cny', '总API成本估算（元）'), ('average_request_cny', '平均底层API请求成本（元）')]:
            values = [fmt(summaries[m]['main']['cost'][key]) for m in MODELS]
            lines.append(f'|{title}|{values[0]}|{values[1]}|')
        values = [fmt(summaries[m]['main']['average_trial_cny']) for m in MODELS]
        lines.append(f'|平均每题成本（元）|{values[0]}|{values[1]}|')
        lines += ['', '检索分母固定为标准答案ready且至少有一个相关商品的题目，失败或误追问按空结果计零。',
                  f'本批检索分母为{summaries["default"]["main"]["ndcg@10_denominator"]}题；'
                  f'零相关商品题为{summaries["default"]["main"]["correct_empty_denominator"]}题，空结果正确率单独保存于summary.json。',
                  'Recall统计全部相关商品；宽泛查询有大量相关商品，因此Recall@10可能很低，须结合命中率和NDCG解释。',
                  '未知成本不填零；summary.json保留已知部分与可定价请求的上下界，未知失败请求不包含在上界内。', '',
                  '## 分组与字段', '', '|题型|题数|A意图正确率|B意图正确率|A NDCG@10|B NDCG@10|', '|---|---:|---:|---:|---:|---:|']
        for group in grouped['default']:
            a, b = grouped['default'][group], grouped['qwen_plus'][group]
            lines.append(f'|{group}|{a["planned"]}|{fmt(a["intent_correct"], True)}|{fmt(b["intent_correct"], True)}|{fmt(a["ndcg@10"])}|{fmt(b["ndcg@10"])}|')
        lines += ['', '|字段|A正确／分母|B正确／分母|', '|---|---:|---:|']
        for field in summaries['default']['main']['fields']:
            values = [summaries[m]['main']['fields'][field] for m in MODELS]
            lines.append(f'|{field}|{values[0]["correct"]}/{values[0]["denominator"]}|{values[1]["correct"]}/{values[1]["denominator"]}|')
        lines += ['', '## 配对差异（B−A）', '', '|指标|配对题数|差值|95% bootstrap区间|', '|---|---:|---:|---|']
        for key, ci in paired.items():
            if ci:
                lines.append(f'|{key}|{ci["pairs"]}|{ci["delta"]:.6f}|[{ci["ci95"][0]:.6f}, {ci["ci95"][1]:.6f}]|')
        lines += ['', '区间按问题配对重采样2000次，随机种子20261010；每题每模型仅运行一次。',
                  '题目模板与品类存在相关性，100题不是随机抽取的真实用户总体，区间仅供本批诊断，不据此声称普遍显著性。', '', '## 典型结果', '']
        for group, count in case_counts.items():
            if not count:
                lines.append(f'- 本批未观察到“{group}”案例，不能虚构该类示例。')
        by_id = {q['id']: q for q in questions}
        for case in cases:
            q = by_id[case['id']]
            lines += [f'### {q["id"]} · {case["type"]}', '', q['query'], '',
                      '标准：`' + json.dumps({f: q['expected'][f] for f in q['check_fields']}, ensure_ascii=False) + '`', '']
            for model in MODELS:
                r = records.get(('main', q['id'], model), {})
                s = scores[model][q['id']]
                wrong = [field for field, valid in s['fields'].items() if not valid]
                lines += [f'- {model}：状态={r.get("status", "missing")}；错误字段={wrong}；'
                          f'NDCG@10={fmt(s.get("ndcg@10"))}；结果={r.get("result_ids", [])}',
                          '  意图：`' + json.dumps(r.get('intent'), ensure_ascii=False) + '`']
            lines.append('')
    if 'plan' in signature['phases']:
        lines += ['## 规划诊断（单独计费）', '', '|维度|A|B|', '|---|---:|---:|']
        for key, title, pct in [('executed', '已尝试题数', False), ('plan_valid_rate', '计划合法率', True),
                                ('mean_success_ms', '成功平均耗时ms', False), ('p95_success_ms', '成功P95 ms', False)]:
            values = [fmt(summaries[m]['plan'][key], pct) for m in MODELS]
            lines.append(f'|{title}|{values[0]}|{values[1]}|')
        for model in MODELS:
            lines.append(f'- {model} 搜索方式分布：{summaries[model]["plan"]["search_methods"]}；'
                         f'规划成本估算：{fmt(summaries[model]["plan"]["cost"]["total_cny"])}元。')
        lines.append('计划合法性依赖现有六步Schema与画像跳过校验；搜索方式分布不等于搜索方式质量。')
    lines += ['', '## 价格与可复现性', '', signature['prices']['billing_basis'],
              f'价格核对日期：{signature["prices"]["checked_at"]}；配置参数与文件哈希见run.json。']
    for model, card in signature['prices'].get('models', {}).items():
        lines += [f'- {model}：[{card["region"]}官方价格]({card["source"]})；{card["note"]}']
    lines += ['', '调试费用在独立smoke目录报告，未混入正式主实验或规划诊断。',
              '重试全部计入请求日志；HTTP失败用量缺失、中断和缓存用量缺失均使成本不完整。',
              '未完成批次的区间与比例仅为进度诊断，不可用作选型证据。', '',
              '## UI重放截图', '',
              '截图任务见 screenshot_tasks.json。需在现有Agent UI中选择同一模型并以规则规划重放，'
              '截取查询、模型选择、意图和结果；图片注明“重放，非冻结批次原始输出”。重放调用另计费。',
              '本报告生成器不调用模型、不伪造UI截图；正式截图完成前交付状态仍为待完成。']
    markdown = '\n'.join(lines)
    (run_directory / 'report.md').write_text(markdown, encoding='utf-8')
    # Standalone, inspectable artifact; every output string escaped.
    (run_directory / 'report.html').write_text('<!doctype html><meta charset="utf-8"><title>模型配对实验</title>'
        '<style>body{max-width:1300px;margin:30px auto;font:15px system-ui;color:#183044}pre{white-space:pre-wrap;line-height:1.7}</style>'
        '<h1>模型对比报告</h1><pre>' + html.escape(markdown) + '</pre>', encoding='utf-8')
    tasks = dict(status='pending_real_ui_replay', benchmark_complete=complete, smoke=signature['smoke'],
                 required_case_types=['A胜', 'B胜', '共同正确', '共同错误'], observed_case_counts=case_counts,
                 warning='真实UI重放有额外调用费用；不得将保存结果渲染图称为真实重放截图。',
                 cases=[dict(case, query=next(q['query'] for q in questions if q['id'] == case['id']),
                             models=list(MODELS), planner_mode='rules', top_k=10, user_id=None,
                             urls={model: 'http://127.0.0.1:8000/?' + urlencode(dict(benchmark_replay='1', model=model,
                                   query=next(q['query'] for q in questions if q['id'] == case['id']))) for model in MODELS},
                             caption='UI重放，非冻结批次原始输出') for case in cases])
    write_json(run_directory / 'screenshot_tasks.json', tasks)
    print(json.dumps({'report': str(run_directory / 'report.md'), 'complete': complete,
                      'smoke': signature['smoke'], 'recommendation': choice}, ensure_ascii=False))
    return payload
