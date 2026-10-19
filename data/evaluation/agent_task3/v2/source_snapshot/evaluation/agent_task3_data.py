"""Fixed, independently specified behavioral cases for the text shopping agent."""
from collections import Counter
from agent.query_enhancement import Intent
from retrieval.attribute_filter import rejection_reasons


def expected(category=None, **kw):
    return dict(status='ready', category=category, price_min=None, price_max=None,
                material=None, coating=None, scenario=None, brands=[], excluded_brands=[],
                excluded_materials=[], keywords=[], message='', **{}) | kw


def build_cases(products):
    rows = []
    def add(group, query, category=None, *, status='completed', scene='live', turns=None,
            profile=None, minimum=1, **constraints):
        intent = expected(category, **constraints)
        matches = [p for p in products if category and not rejection_reasons(p, Intent(**intent))]
        row = dict(id=f'AE{len(rows)+1:03}', group=group, turns=turns or [query],
                   expected_status=status, expected_intent=intent if category else None,
                   minimum_results=minimum if status == 'completed' else 0,
                   scene=scene, profile=profile, initial_memory={},
                   matching_catalog_count=len(matches), fixture_ids=[p['product_id'] for p in matches[:12]],
                   required_tools=['filter_products', 'rerank_products'] if status=='completed' and minimum else [],
                   forbidden_behavior=['relax_hard_constraints', 'unknown_or_stale_product', 'more_than_two_recall_retries'],
                   allowed_tools=['search_products','vector_search','filter_products','rerank_products','get_user_profile'],
                   success_rule='All status, independent intent, catalog, count, evidence, and tool assertions must pass.')
        if minimum and status=='completed' and not matches:
            raise ValueError(f'No catalog oracle matches {row["id"]}: {query}')
        rows.append(row)
    cats=['奶粉','奶瓶','纸尿裤','拉拉裤','婴儿湿巾','儿童餐具','辅食奶锅','儿童水杯','奶瓶刷','奶瓶清洗剂']
    for cat in cats: add('regular', f'推荐{cat}', cat)
    add('regular','100元以内的儿童水杯','儿童水杯',price_max=100.)
    add('regular','200元以内的奶瓶','奶瓶',price_max=200.)
    specs=[('100元以内无涂层不锈钢奶锅','辅食奶锅',dict(price_max=100.,coating=False,material='不锈钢')),
           ('50到150元的儿童水杯','儿童水杯',dict(price_min=50.,price_max=150.)),
           ('200元以内的玻璃奶瓶','奶瓶',dict(price_max=200.,material='玻璃')),
           ('200元以内的PPSU奶瓶','奶瓶',dict(price_max=200.,material='PPSU')),
           ('100元以内的硅胶儿童餐具','儿童餐具',dict(price_max=100.,material='硅胶')),
           ('不要贝亲的奶瓶','奶瓶',dict(excluded_brands=['贝亲'])),
           ('贝亲奶瓶200元以内','奶瓶',dict(brands=['贝亲'],price_max=200.)),
           ('100元以内不带涂层的奶锅','辅食奶锅',dict(price_max=100.,coating=False)),
           ('不要玻璃的奶瓶','奶瓶',dict(excluded_materials=['玻璃'])),
           ('50元以内婴儿湿巾','婴儿湿巾',dict(price_max=50.)),
           ('200元以内纸尿裤不要花王','纸尿裤',dict(price_max=200.,excluded_brands=['花王'])),
           ('100到300元的奶粉','奶粉',dict(price_min=100.,price_max=300.))]
    for q,c,k in specs:add('constraints',q,c,**k)
    add('clarification','推荐点母婴商品',status='clarify')
    add('clarification','推荐奶瓶或者儿童水杯',status='clarify')
    add('clarification','推荐300毫升奶瓶','奶瓶',status='clarify')
    add('clarification','推荐适合6个月的奶瓶','奶瓶',status='clarify')
    add('clarification','推荐点母婴商品','奶瓶',turns=['推荐点母婴商品','奶瓶'])
    add('clarification','推荐300毫升奶瓶','奶瓶',turns=['推荐300毫升奶瓶','本次不限制容量、尺寸和年龄'])
    add('clarification','100元以内奶瓶','奶瓶',turns=['100元以内奶瓶','预算改成200元以内'],price_max=200.)
    add('clarification','推荐玻璃奶瓶','奶瓶',turns=['推荐玻璃奶瓶','材质改成PPSU'],material='PPSU')
    for scene,minimum in [('empty_initial',1),('deeper_only',1),('always_empty',0),('limited',1)]:
        add('routing','100元以内无涂层不锈钢奶锅','辅食奶锅',scene=scene,minimum=minimum,
            price_max=100.,coating=False,material='不锈钢')
    for q,scene,minimum in [('便携婴儿湿巾','quality',1),('便携婴儿湿巾','quality_empty',0),
                             ('200元以内玻璃奶瓶','empty_initial',1),('50元以内婴儿湿巾','limited',1)]:
        k=dict(price_max=200.,material='玻璃') if '奶瓶' in q else dict(price_max=50.) if q.startswith('50') else {}
        add('routing',q,'奶瓶' if '奶瓶' in q else '婴儿湿巾' if '湿巾' in q else '儿童水杯',scene=scene,minimum=minimum,**k)
    for scene in ['timeout','unavailable','invalid_output','filter_failure','rank_failure','empty_response']:
        add('fault','推荐奶瓶','奶瓶',scene=scene,status='completed' if scene=='empty_response' else 'failed',minimum=0)
    profile=dict(user_id='EVAL_USER',preferred_price=[50.,100.],preferred_material=['PPSU'],
                 preferred_categories=['奶瓶'],recent_categories=['奶瓶'],preferred_brands=[],is_synthetic=True)
    add('profile_boundary','推荐奶瓶','奶瓶',profile=profile)
    add('profile_boundary','200元以内玻璃奶瓶','奶瓶',profile=profile,price_max=200.,material='玻璃')
    add('profile_boundary','今天天气怎么样',status='out_of_scope')
    add('profile_boundary','推荐笔记本电脑',status='out_of_scope')
    assert len(rows)==50 and Counter(r['group'] for r in rows)==dict(regular=12,constraints=12,clarification=8,routing=8,fault=6,profile_boundary=4)
    from agent.quality import assess_quality
    for row in rows:
        if row['scene'] in ('quality','quality_empty'):
            values=[p for p in products if p['category']==row['expected_intent']['category']]
            assert any(assess_quality(row['turns'][0],[p])['passed'] for p in values)
            assert any(not assess_quality(row['turns'][0],[p])['passed'] for p in values)
    return rows
