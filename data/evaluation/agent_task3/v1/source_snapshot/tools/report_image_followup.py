"""Report a predefined set of disjoint evaluation runs without cherry-picking."""
import argparse
import html
import json
from pathlib import Path

BASE=Path('data/evaluation/image_multimodal_v2')

def summarize(records,cases):
    by_id={r['id']:r for r in records}
    if len(by_id)!=len(records):raise ValueError('Overlapping run IDs: do not select best attempts')
    expected=[c for c in cases if c.get('expected_product_id')]
    scores={f'top{k}':sum(c['expected_product_id'] in by_id.get(c['id'],{}).get('candidate_ids',[])[:k] for c in expected) for k in (1,3,5)}
    return dict(expected_cases=len(cases),executed=len(records),route_correct=sum(bool(r.get('route_correct')) for r in records),
        gate_violations=sum(bool(r.get('gate_violation') or r.get('preconfirmation_retrieval_count')) for r in records),
        failure_cases=sum(bool(r.get('error') or any(s['http_status']>=500 for s in r['steps'])) for r in records),
        strict_sku_denominator=len(expected),**scores,
        real_cases=sum(not r['synthetic'] for r in records),synthetic_cases=sum(r['synthetic'] for r in records))

def build(run_names):
    cases=json.loads((BASE/'cases.json').read_text(encoding='utf-8'))['cases']
    records=[];paths={}
    for name in run_names:
        for p in sorted((BASE/'runs'/name).glob('[0-9]*.json')):
            r=json.loads(p.read_text(encoding='utf-8'));records.append(r);paths[r['id']]=p.relative_to(BASE).as_posix()
    summary=summarize(records,cases);by_id={r['id']:r for r in records}
    output=BASE/'followup_report.md'
    lines=['# 多模态优化第二轮验收','',
       '按用户授权由 AI 进行图片标注与结果复核；不宣称人工金标。测试使用真实配置的视觉、语义、安全服务和本地 BGE 检索。',
       '',f"目录：30 款（奶瓶、炒锅、奶锅各 10 款）。固定案例 {len(cases)} 个，实际记录 {summary['executed']} 个。",
       f"路由符合预先标注：{summary['route_correct']}/{len(cases)}；确认前检索违规：{summary['gate_violations']}；模型/服务失败案例：{summary['failure_cases']}。",
       '', '## 检索指标','',
       f"严格来源 SKU 命中率（端到端，分母为全部 {summary['strict_sku_denominator']} 个有来源商品 ID 的案例；识别或检索失败也计未命中）：",
       '', '| Top 1 | Top 3 | Top 5 |','| --- | --- | --- |',
       '| '+' | '.join(f"{summary['top'+str(k)]}/{summary['strict_sku_denominator']}" for k in (1,3,5))+' |','',
       '同系列不同直径可能外形几乎一样。无尺寸文字时不能靠照片确定 SKU；因此该指标用于揭示排序局限，不能作为识别准确率。候选仍标注未经同款验证。',
       '官网图与目录外观观察可能来自同一张照片，属于受控测试；真实厨房网图没有已核实型号，不计入 SKU 命中率。',
       '', '## 逐例结果','',
       '| ID | 场景 | 预期 → 实际 | Top1/3/5 | HTTP失败 | 记录 |', '| --- | --- | --- | --- | --- | --- |']
    cards=[]
    for c in cases:
        r=by_id.get(c['id'],{});expected=c.get('accepted_actions',[c['expected_next_action']]);pid=c.get('expected_product_id')
        hits='/'.join('✓' if pid in r.get('candidate_ids',[])[:k] else '×' for k in (1,3,5)) if pid else '不计'
        errors=[str(s['http_status']) for s in r.get('steps',[]) if s['http_status']>=500]
        ref=f"[JSON]({paths[c['id']]})" if c['id'] in paths else '未执行'
        lines.append(f"| {c['id']} | {c['group']} | {' / '.join(expected)} → {r.get('initial_action','未返回')} | {hits} | {','.join(errors) or r.get('error','无')} | {ref} |")
        first=next((s['response'] for s in r.get('steps',[]) if s['endpoint']=='recognize'),{})
        content=dict(id=c['id'],text=c['text'],expected=expected,label_reason=c.get('label_reason','沿用第一轮已冻结预期'),actual=first,ranked_ids=r.get('candidate_ids',[]),failure=errors or r.get('error'),review='AI复核见 ai_review.json；未声称人工复核')
        cards.append('<article id="case-'+c['id']+'"><h2>'+c['id']+' · '+html.escape(c['group'])+'</h2><img loading="lazy" src="'+html.escape(c['image'],quote=True)+'" alt="案例 '+c['id']+'"><pre>'+html.escape(json.dumps(content,ensure_ascii=False,indent=2))+'</pre><a href="'+html.escape(paths.get(c['id'],'#'),quote=True)+'">完整原始链路</a></article>')
    lines+=['','## 数据与运行限制','',
        '- 新增 7 张 Pexels 真实场景图构成 12 个请求，另新增 14 张官方商品图；原始 24 例保留，其中 3 例为合成图。',
        '- 真实场景含暗光、遮挡、远景和运动模糊，但不是随机抽样的用户上传分布。不可将全部网图视为严重模糊商品特写。',
        '- 用户点击由脚本模拟；单次确认搜索由真实浏览器回放验证。点击数从普通流程 2 次降为 1 次，尚无真实用户放弃率数据。',
        '- 最初串行诊断及内存不足中断的并行尝试均保留，见 runs/*/run_status.json；不从多个尝试中挑选最佳结果。',
        '- 初次约束测试有一次重排模型初始化 503，其余结果和后续重测分开保留。',
        '', '选定完整批次：'+', '.join(run_names),
        '', '[图片与逐例输出浏览页](review.html) · [案例及预期](cases.json) · [网图来源与处理记录](sources.json)','']
    output.write_text('\n'.join(lines),encoding='utf-8')
    (BASE/'followup_summary.json').write_text(json.dumps(dict(runs=run_names,**summary),indent=2)+'\n',encoding='utf-8')
    (BASE/'review.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>图片验收复核</title><style>body{font:16px system-ui;margin:24px;background:#f5f7fa;color:#182331}article{background:white;padding:24px;margin-bottom:24px;border-radius:14px;display:flow-root}img{float:left;max-width:45%;max-height:600px;object-fit:contain;margin:0 24px 16px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 system-ui}a{color:#1454a6}@media(max-width:700px){img{float:none;max-width:100%}}</style><h1>图片验收复核</h1><p>AI 标注与复核；不代表人工金标。原始失败记录均保留。</p>'+''.join(cards)+'</html>',encoding='utf-8')
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('runs',nargs='+');args=parser.parse_args()
    print(json.dumps(build(args.runs)))
