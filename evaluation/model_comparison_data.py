"""Independent shopping benchmark drafts; never claim automatic labels are human reviewed."""
import json
from html import escape
from collections import Counter
from pathlib import Path

from agent.query_enhancement import Intent
from retrieval.attribute_filter import rejection_reasons

CATEGORIES = ['奶瓶清洗剂', '奶瓶刷', '奶粉', '奶瓶', '纸尿裤', '拉拉裤',
              '婴儿湿巾', '儿童餐具', '辅食奶锅', '儿童水杯']
CHECK_FIELDS = ['status', 'category', 'price_min', 'price_max', 'material', 'coating',
                'brands', 'excluded_brands', 'excluded_materials']
GROUP_COUNTS = {'基础': 20, '组合': 20, '否定边界': 15, '口语场景': 15, '追问': 20, '范围外': 10}


def expected(category=None, status='ready', **changes):
    value = dict(status=status, category=category, price_min=None, price_max=None,
                 material=None, coating=None, scenario=None, brands=[], excluded_brands=[],
                 excluded_materials=[], keywords=[], message='')
    value.update(changes)
    return value


def make_questions(products):
    by_category = {c: [p for p in products if p['category'] == c] for c in CATEGORIES}
    if any(not v for v in by_category.values()):
        raise ValueError('Benchmark requires all ten catalog categories')
    questions = []

    def add(group, query, intent, note='', check_fields=None):
        # Clarify inputs can be contradictory/unrepresentable: only score locked status/category.
        fields = check_fields or (CHECK_FIELDS if intent['status'] == 'ready' else ['status', 'category'])
        questions.append(dict(id=f'MC{len(questions)+1:03}', group=group, query=query,
                              expected=intent, check_fields=fields, acceptable_values={},
                              annotation_note=note))

    for c in CATEGORIES:
        add('基础', f'推荐一些{c}', expected(c))
        budget = float((int(by_category[c][0]['price']) // 10 + 2) * 10)
        add('基础', f'想买{c}，价格不超过{budget:g}元', expected(c, price_max=budget))
    for c in CATEGORIES:
        p = by_category[c][0]
        budget = float((int(p['price']) // 10 + 3) * 10)
        add('组合', f'推荐{p["brand"]}的{c}，预算上限{budget:g}元',
            expected(c, brands=[p['brand']], price_max=budget))
        material = p['attributes'].get('material')
        if material:
            add('组合', f'买{p["brand"]}的{c}，材质要{material}，{budget:g}元以内',
                expected(c, brands=[p['brand']], material=material, price_max=budget))
        else:
            lower = max(0., float(int(p['price']) - 10))
            add('组合', f'{p["brand"]}的{c}，价格在{lower:g}到{budget:g}元之间',
                expected(c, brands=[p['brand']], price_min=lower, price_max=budget))
    for c in CATEGORIES:
        brand = by_category[c][0]['brand']
        add('否定边界', f'买{c}，50到200元之间，不要{brand}品牌',
            expected(c, price_min=50., price_max=200., excluded_brands=[brand]))
    add('否定边界', '辅食奶锅不要涂层，100元以内', expected('辅食奶锅', coating=False, price_max=100.))
    add('否定边界', '奶瓶不要玻璃材质，200元以内', expected('奶瓶', excluded_materials=['玻璃'], price_max=200.))
    add('否定边界', '儿童水杯不要PP材质', expected('儿童水杯', excluded_materials=['PP']))
    add('否定边界', '儿童餐具要不锈钢，不要塑料', expected('儿童餐具', material='不锈钢', excluded_materials=['塑料']))
    p = by_category['奶瓶刷'][0]
    add('否定边界', f'奶瓶刷价格最低{p["price"]:g}元，最高也为{p["price"]:g}元',
        expected('奶瓶刷', price_min=p['price'], price_max=p['price']), '精确价格边界，包含等号。')
    aliases = ['奶瓶清洁剂', '刷洗奶瓶的刷子', '配方乳粉', '喂奶瓶', '尿不湿',
               '成长裤', '宝宝湿巾', '宝宝吃饭用的餐具', '给宝宝做辅食的锅', '宝宝喝水用的杯子']
    for c, alias in zip(CATEGORIES, aliases):
        add('口语场景', f'想买{alias}，最多花200元', expected(c, price_max=200.),
            '隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。')
    for c, query, budget in [('辅食奶锅', '给娃煮辅食用的小锅，别超过一百块', 100.),
                             ('奶瓶清洗剂', '洗奶瓶用的清洁剂，两百以内就行', 200.),
                             ('纸尿裤', '尿不湿有没有便宜些的，最多一百五', 150.),
                             ('儿童餐具', '给小朋友吃饭用的碗勺餐具，200块以内', 200.),
                             ('儿童水杯', '宝宝喝水的水杯，200元以内', 200.)]:
        add('口语场景', query, expected(c, price_max=budget))
    ambiguous = [
        ('想买点东西', None), ('推荐些宝宝用品', None), ('给我推荐商品', None), ('我想购物', None),
        ('奶瓶和纸尿裤一起推荐', None), ('奶粉或者拉拉裤都行', None),
        ('奶瓶价格要大于200元，同时小于100元', '奶瓶'),
        ('辅食奶锅既要无涂层又必须有涂层', '辅食奶锅'),
        ('奶瓶要贝亲品牌，但是不要贝亲', '奶瓶'),
        ('儿童水杯材质要PP，但又不能是PP', '儿童水杯'),
        ('奶瓶容量必须240毫升', '奶瓶'), ('奶瓶刷刷头必须是硅胶', '奶瓶刷'),
        ('奶粉必须适合3个月宝宝', '奶粉'), ('纸尿裤必须是M码', '纸尿裤'),
        ('拉拉裤必须适合15公斤宝宝', '拉拉裤'), ('婴儿湿巾必须每包80抽', '婴儿湿巾'),
        ('儿童餐具必须是三件套', '儿童餐具'), ('辅食奶锅必须是18厘米', '辅食奶锅'),
        ('儿童水杯必须500毫升', '儿童水杯'), ('奶瓶清洗剂必须无香型', '奶瓶清洗剂')]
    for query, c in ambiguous:
        add('追问', query, expected(c, status='clarify'), '不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。')
    unrelated = ['帮我写一首诗', '今天伦敦天气怎么样', '计算123乘456', '给我讲个笑话', '写一段Python排序代码',
                 '推荐一款笔记本电脑', '我想买手机', '帮我买汽车轮胎', '推荐成人跑鞋', '买一张办公桌']
    for query in unrelated:
        add('范围外', query, expected(status='out_of_scope'))
    assert Counter(q['group'] for q in questions) == GROUP_COUNTS
    return questions


def make_smoke_questions(products):
    # Separate IDs/text; never included in formal scores, never retune against formal outcomes.
    questions = []
    for i, c in enumerate(CATEGORIES, 1):
        questions.append(dict(id=f'DBG{i:02}', group='调试', query=f'请帮我找{c}，总预算不能超过300元',
                              expected=expected(c, price_max=300.), check_fields=CHECK_FIELDS,
                              acceptable_values={}, annotation_note='仅检查连接与链路，不作为正式题。'))
    return questions


def build_qrels(questions, products):
    output = []
    for q in questions:
        if q['expected']['status'] != 'ready':
            continue
        intent = Intent.model_validate(q['expected'])
        # Current draft has no separately asserted soft feature; all qualified products get grade 2.
        # Human reviewers may change 2 to 1 or 0 with written justification before freezing.
        labels = {p['product_id']: 2 for p in products if not rejection_reasons(p, intent)}
        output.append(dict(id=q['id'], grades=labels, unlisted_grade=0,
                           rationale='自动硬条件标签草稿，待人工核验；未列出商品默认0。'))
    return output


def validate_dataset(questions, qrels, products, formal=True):
    if formal and (len(questions) != 100 or Counter(q['group'] for q in questions) != GROUP_COUNTS):
        raise ValueError('Expected frozen 100 questions with specified distribution')
    ids = [q['id'] for q in questions]
    if len(ids) != len(set(ids)) or len({q['query'] for q in questions}) != len(questions):
        raise ValueError('Duplicate question IDs/text')
    by_id = {r['id']: r for r in qrels}
    if len(by_id) != len(qrels):
        raise ValueError('Duplicate qrels IDs')
    ready = {q['id'] for q in questions if q['expected']['status'] == 'ready'}
    if set(by_id) != ready:
        raise ValueError('Qrels must cover exactly every ready question')
    catalog = {p['product_id']: p for p in products}
    for q in questions:
        Intent.model_validate(q['expected'])
        if not q['query'].strip() or not q['check_fields'] or 'status' not in q['check_fields']:
            raise ValueError('Invalid query/check_fields')
        if any(f not in Intent.model_fields or f == 'message' for f in q['check_fields']):
            raise ValueError('Invalid scoring field')
        for field, variants in q.get('acceptable_values', {}).items():
            if field not in q['check_fields'] or not isinstance(variants, list):
                raise ValueError('Invalid accepted variants')
        if q['id'] not in by_id:
            continue
        if by_id[q['id']].get('unlisted_grade') != 0:
            raise ValueError('Unlisted products must be irrelevant')
        for pid, grade in by_id[q['id']]['grades'].items():
            if pid not in catalog or type(grade) is not int or grade not in (0, 1, 2):
                raise ValueError('Invalid product/grade')
            if grade > 0 and rejection_reasons(catalog[pid], Intent.model_validate(q['expected'])):
                raise ValueError(f'Relevant product violates gold constraints: {q["id"]}/{pid}')


def write_review(directory, questions, qrels, products, reviewer=None):
    by_id = {r['id']: r for r in qrels}
    by_product = {p['product_id']: p for p in products}
    lines = ['# 100题人工复核材料（尚未确认）', '',
             '数据来自合成商品目录；这些标准答案和相关性标签是自动生成草稿。', '',
             '请逐题核对：预期状态、被评分字段、未明示约束是否被添加，以及全量商品相关性标签。',
             '全量商品见 products.jsonl，全量标签见 qrels.jsonl（未列出的商品为0）。',
             '可编辑 questions.jsonl 的 expected/acceptable_values 与 qrels.jsonl 的 grades。',
             'review.html 可按题查看所有商品及等级；修改后再次运行 prepare --refresh-review。',
             '等级2完整满足，1硬条件满足但软需求较弱，0不相关或硬条件不满足。',
             '本批草稿未额外要求软功能，故初始等级均为2或0；不能仅为增加层次而虚构等级1。', '',
             '确认步骤见 docs/model_comparison.md；review.json 必须记录真实复核人、两类完整ID和当前文件哈希。', '']
    for q in questions:
        grades = by_id.get(q['id'], {}).get('grades', {})
        lines += [f'## {q["id"]} · {q["group"]} · {q["query"]}', '',
                  '`' + json.dumps({k: q['expected'][k] for k in q['check_fields']}, ensure_ascii=False) + '`', '',
                  f'相关商品数量：{sum(g > 0 for g in grades.values())}；接受变体：{json.dumps(q["acceptable_values"], ensure_ascii=False)}。',
                  q['annotation_note'], '']
        for pid in list(grades)[:3]:
            p = by_product[pid]
            lines.append(f'- 样例 {pid}：{p["title"]} / {p["brand"]} / ¥{p["price"]} / {json.dumps(p["attributes"], ensure_ascii=False)}')
        lines.append('')
    if reviewer:
        lines[0] = f'# 100题人工复核材料（{reviewer}已确认）'
        lines[2] = f'数据来自合成商品目录；自动标签草稿已由{reviewer}完成意图及全量商品标签复核。确认记录见review.json。'
    (directory / 'review.md').write_text('\n'.join(lines), encoding='utf-8')
    # Embed local frozen data, escape </script> and all user strings rendered via textContent.
    payload = json.dumps(dict(questions=questions, qrels=qrels, products=products), ensure_ascii=False).replace('<', '\\u003c')
    html = '''<!doctype html><meta charset="utf-8"><title>100题标注复核</title>
<style>body{font:16px system-ui;margin:30px;color:#183044}select,button,input{font:inherit;padding:8px}pre{white-space:pre-wrap}table{border-collapse:collapse;width:100%}td,th{padding:9px;border-bottom:1px solid #ccc;text-align:left}header{position:sticky;top:0;background:white;padding:10px}</style>
<h1>模型对比：人工标注复核草稿</h1><p>尚未人工确认。合成商品数据，未列出标签默认为0；此页面只读，修改请编辑JSONL后刷新材料。</p>
<header><select id="query"></select> <label><input id="only" type="checkbox" checked>只看相关商品</label> <input id="search" placeholder="筛选商品ID、标题或品牌"></header>
<h2 id="title"></h2><pre id="gold"></pre><p id="count"></p><button id="prev">上一页</button> <button id="next">下一页</button><span id="page"></span>
<table><thead><tr><th>ID</th><th>等级</th><th>标题／品牌</th><th>价格</th><th>属性／描述</th></tr></thead><tbody id="rows"></tbody></table>
<script id="data" type="application/json">PAYLOAD</script><script>
const d=JSON.parse(document.getElementById('data').textContent),select=document.getElementById('query');let page=0;
for(const q of d.questions){const o=document.createElement('option');o.value=q.id;o.textContent=q.id+' '+q.query;select.append(o)}
function render(){const q=d.questions.find(q=>q.id===select.value),r=d.qrels.find(r=>r.id===q.id)?.grades||{};
document.getElementById('title').textContent=q.group+'：'+q.query;document.getElementById('gold').textContent=JSON.stringify({expected:q.expected,check_fields:q.check_fields,acceptable_values:q.acceptable_values,note:q.annotation_note},null,2);
const text=document.getElementById('search').value.toLowerCase();const all=d.products.filter(p=>(!document.getElementById('only').checked||(r[p.product_id]||0)>0)&&JSON.stringify(p).toLowerCase().includes(text));
page=Math.max(0,Math.min(page,Math.ceil(all.length/50)-1));document.getElementById('count').textContent='匹配 '+all.length+' 件；标签非零 '+Object.values(r).filter(g=>g>0).length+' 件';document.getElementById('page').textContent=' 第'+(page+1)+'页';
const rows=document.getElementById('rows');rows.replaceChildren();for(const p of all.slice(page*50,page*50+50)){const tr=document.createElement('tr');for(const v of [p.product_id,r[p.product_id]||0,p.title+' / '+p.brand,p.price,JSON.stringify(p.attributes)+' / '+p.description]){const td=document.createElement('td');td.textContent=v;tr.append(td)}rows.append(tr)}}
for(const id of ['query','only','search'])document.getElementById(id).addEventListener('change',()=>{page=0;render()});document.getElementById('prev').onclick=()=>{page--;render()};document.getElementById('next').onclick=()=>{page++;render()};render();</script>'''
    if reviewer:
        html = html.replace('尚未人工确认。', '人工复核已确认：' + escape(reviewer) + '。')
    (directory / 'review.html').write_text(html.replace('PAYLOAD', payload), encoding='utf-8')
