"""Readable, non-destructive report over one complete or partial live run."""
import argparse
import json
from pathlib import Path

GROUPS={'clear':'清晰单商品','no_model_text':'无型号文字','complex_background':'复杂背景','multiple_unspecified':'多商品未指定',
        'multiple_specified':'多商品已指定','poor_quality':'低质量（合成）','consistent':'图文一致','conflict':'图文冲突'}

def report(directory):
    directory=Path(directory)
    records=[json.loads(p.read_text(encoding='utf-8')) for p in sorted(directory.glob('*.json')) if p.stem.isdigit()]
    count=len(records);correct=sum(bool(r.get('route_correct')) for r in records)
    gate=sum(bool(r.get('gate_violation') or r.get('preconfirmation_retrieval_count',0)) for r in records)
    critical=[r for r in records if r['group'] in {'poor_quality','conflict'}]
    critical_ok=len(critical)==6 and all(r.get('route_correct') for r in critical)
    hits=[r for r in records if 'top5_hit' in r]
    http_failures=[r for r in records if any(s['http_status']>=500 for s in r['steps']) or r.get('error')]
    lines=['# 多模态真实接口验收报告','',
        '本报告来自生产 HTTP 处理链路和实际配置的视觉/语义/安全模型与 BGE 检索。点击确认和选择由脚本模拟，人工复核仍待完成。',
        '',f'- 已执行：{count}/24；初始路由符合执行前 AI 标注：{correct}/{count}。',
        f'- 确认前误检索或关卡失效：{gate}；模型/服务 HTTP 失败案例：{len(http_failures)}。',
        f'- 可检索且有预期型号的案例 Top 5：{sum(r["top5_hit"] for r in hits)}/{len(hits)}。这是小目录检索命中率，不是识别准确率。',
        f'- 关键低质量/冲突路由检查：{"通过" if critical_ok else "未全部通过或尚未执行完"}。',
        f'- 自动路由门槛（完整24例、至少22例正确、关卡零失效且6个关键案例正确）：{"达到" if count==24 and correct>=22 and gate==0 and critical_ok else "未达到或批次未完成"}。',
        '- 人工金标/真实低质量拍摄泛化验收：未完成；不得标记为完整人工验收通过。','',
        '| 数据类型 | 案例数 | 路由符合预期 |','| --- | ---: | ---: |']
    for synthetic,label in [(False,'真实商品/场景照片'),(True,'imagegen 合成低质量图片')]:
        rows=[r for r in records if r['synthetic']==synthetic]
        lines.append(f'| {label} | {len(rows)} | {sum(bool(r.get("route_correct")) for r in rows)} |')
    lines+=['','## 逐例记录','', '| ID | 场景 | 预期 → 实际 | Top 5 | HTTP/异常 | 原始记录 | 人工复核 |',
            '| --- | --- | --- | --- | --- | --- | --- |']
    for r in records:
        failures=[str(s['http_status']) for s in r['steps'] if s['http_status']>=500]
        failure='、'.join(failures) or r.get('error','无')
        lines.append(f'| {r["id"]} | {GROUPS[r["group"]]} | {r["expected_next_action"]} → {r.get("initial_action","未返回")} | {r.get("top5_hit","不计")} | {failure} | [{r["id"]}.json]({r["id"]}.json) | 待复核 |')
    lines+=['','## 复核要求','',
        '逐张检查图片及用户文字，核对目标位置、品类、文字证据、是否应追问、确认分支和候选相关性。图形 Logo 不应被当作可见文字；刻度不应等同标称容量。',
        '所有失败与中止批次保留在同级 runs 目录，不能只展示成功重试。低质量合成图只能验证测试条件，不代表真实手机拍摄泛化能力。',
        '商品库只有16款，其中炒锅和奶锅各3款；Top 5 很容易覆盖整个小品类，不能据此宣称精确识别同款。','']
    (directory/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    return dict(cases=count,route_correct=correct,gate_violations=gate,critical_ok=critical_ok,http_failure_cases=len(http_failures))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run');args=parser.parse_args()
    print(json.dumps(report(args.run),ensure_ascii=False))
