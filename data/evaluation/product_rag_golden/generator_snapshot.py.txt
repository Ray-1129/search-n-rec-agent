"""Deterministic synthetic knowledge, never real buyer reviews or brand promises."""
import json
VERSION = 'synthetic-knowledge-v2'

def documents(product):
    p=product; a=p['attributes']; category=p['category']; brand=p['brand']
    warning='【模拟学习资料，不是真实品牌说明或真实用户评价】'
    specs={k:v for k,v in a.items() if k not in {'model','synthetic'}}
    material=a.get('material')
    scenarios={
        '辅食奶锅':('准备小份食材、分装和清洗收纳','先核对锅盖是否包含在规格内，再检查手柄、锅口和外观。清洗演示使用柔软清洁工具，擦干后收纳。具体炉具兼容性、加热方式和最高温度没有型号依据，不能确认。','模拟用户甲：规格标识清楚，准备小份食材前比较方便核对。模拟用户乙：希望补充锅盖清单和更详细的清洁图示。'),
        '奶瓶':('核对容量、区分配件和清洗收纳','先核对瓶身容量和瓶口规格，将瓶身、瓶盖和奶嘴分别清点。清洗后检查是否有可见残留和破损。具体消毒方法、奶嘴流量及更换周期未提供，应另查该型号说明。','模拟用户甲：容量信息容易找到。模拟用户乙：希望有配件拆装图，目前不能确定和家里其他奶嘴是否通用。'),
        '奶瓶清洗剂':('核对清洗对象、包装形式和补充装规格','先辨认是瓶装还是补充装，核对包装标识后使用。补充装的容器兼容性、稀释比例及每次用量均未提供；不能因为名称含清洗剂就推断可用于所有材质或具有消毒作用。','模拟用户甲：我更关心补充装与瓶装的区别。模拟用户乙：希望明确每次用量，目前资料还不够完整。')}
    scene,steps,opinions=scenarios.get(category,('核对包装、选择规格和使用后收纳','核对包装上的品类、规格和数量，按具体型号说明操作；发现外观异常先停止使用并联系销售方。没有提供的用量、保存期限或性能应继续核实。','模拟用户甲：我希望规格标注更醒目。模拟用户乙：希望补充具体使用步骤和配件清单。'))
    sections=[
      ('detail','商品详细说明',f'{brand} {category}。本学习商品用于模拟商品咨询。选购时应核对材质、规格、包装数量等字段；不同学习型号不可混用参数。产品图片、产地、生产批次、认证和售后政策尚未提供。模拟咨询场景是{scene}。以下内容按使用场景编写，不能当成真实品牌产品资料。{steps}选购前可分别询问规格、材质、是否含配件和包装数量，系统应返回当前商品记录而不是相似型号。价格仅保存在单独的模拟价格资料中，不表示当前促销。'),
      ('faq','FAQ',f'{category}常见咨询：问：怎么确认规格？答：本商品记录的规格为{json.dumps(specs,ensure_ascii=False,sort_keys=True)}。问：是否包含赠品？答：资料未记载赠品，不应自行承诺。问：是否可以与其他型号配件通用？答：暂无该型号兼容性证据，需要补充说明书。'),
      ('reviews','用户评价',f'{category}。{opinions}模拟评价样例一：我比较关注规格是否容易找到，希望购买前能清楚核对。模拟评价样例二：我希望使用说明更详细，尤其是清洁和收纳步骤。以上评论为程序虚构，无真实买家、订单、购买验证或统计意义；不能据此推断质量、销量或性能。'),
      ('usage','使用说明',f'{category}模拟使用流程：{steps}先核对收到的商品和所选规格，检查包装及外观是否完整；发现破损应暂停使用并联系售后。使用前查阅该型号正式说明书，确认组装、清洁和保管要求。资料未提供温度、配比、用量、加热时长等具体操作参数，不能自行猜测。食品类请以包装标注和正式指导为准。'),
      ('material','材质说明',f'{category}材质字段：{material if material is not None else "未提供"}。'+('涂层字段：'+('有涂层。' if a['coating'] else '无涂层。') if 'coating' in a else '')+'材质名称只表示模拟属性，不能证明耐温、认证、过敏适用性、清洁方式或特定设备兼容性。未提供的性质应回答无法确认。'),
      ('troubleshooting','常见问题与排查',f'{category}模拟排查：问：页面参数和包装不一致怎么办？答：先记录型号和不一致之处，暂停依赖该参数做使用决定，联系销售方核实。问：发现缺件或破损怎么办？答：记录包装清单及异常，联系销售方；退换条件尚未提供，不能承诺免费退换。问：没有操作说明怎么办？答：补充该型号正式说明书，不根据相似产品推断。'),
      ('price','模拟价格',f'{category}模拟价格：{p["price"]}元人民币。此为学习数据，不代表实时售价、优惠或库存。')]
    for field,title,text in sections:
        yield dict(product_id=p['product_id'],field=field,title=title,text=warning+text,
                   synthetic=True,source_type='deterministic_synthetic',source_path='data/week1_task2/products.csv',generation_version=VERSION)
