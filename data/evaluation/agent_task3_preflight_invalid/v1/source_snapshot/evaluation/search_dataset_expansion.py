"""86 authored queries, following the confirmed calibration intents and quotas."""
from evaluation.search_dataset_seed import pending


def expanded_queries(calibration):
    rows = []

    def add(category, kind, text, hard=None, intent=None):
        i = len(rows) + 15
        rows.append({"query_id": f"SQ{i:03}", "query": text, "primary_type": kind,
                     "category": category, "tags": [kind], "intent_group_id": f"SI{i:03}",
                     "intent": intent or "按查询明确指定的品类和属性判断；不额外要求未提及的品牌、价格或功能。",
                     "hard_constraints": {"category": category, **(hard or {})},
                     "soft_preferences": {}, "review": pending()})

    c = "辅食奶锅"
    add(c, "精确", "爱仕达18厘米奶锅", {"brand": "爱仕达", "attributes.size": "18cm"})
    add(c, "精确", "九阳带盖辅食奶锅", {"brand": "九阳", "attributes.lid_included": True})
    add(c, "精确", "苏泊尔铝合金奶锅", {"brand": "苏泊尔", "attributes.material": "铝合金"})
    add(c, "精确", "316L不锈钢18cm奶锅", {"attributes.material": "316L不锈钢", "attributes.size": "18cm"})
    add(c, "模糊", "宝宝辅食锅都有哪些", intent="宽泛浏览辅食奶锅，未限制品牌、材质或尺寸。")
    add(c, "模糊", "煮一点宝宝饭的那种奶锅", intent="口语指向辅食奶锅；不增加容量和炉具兼容限制。")
    add(c, "模糊", "有没有不用涂层的辅食锅", {"attributes.coating": False})
    add(c, "模糊", "找口配盖子的宝宝锅", {"attributes.lid_included": True}, "宝宝锅解释为辅食奶锅，配盖是明确要求，不推断其他用途。")
    add(c, "长", "家里已有一口14厘米的奶锅，这次想换18厘米的，要有盖子，不买铝合金材质", {"attributes.size": "18cm", "attributes.lid_included": True, "not.attributes.material": "铝合金"}, "14厘米是已有商品背景，本次硬条件为18厘米、带盖、非铝合金。")
    add(c, "长", "准备买一口九阳奶锅，要304不锈钢的，16厘米就行，不需要限定是否配锅盖", {"brand": "九阳", "attributes.material": "304不锈钢", "attributes.size": "16cm"}, "不需要限定锅盖表示无锅盖条件，并非排除带盖商品。")
    add(c, "长", "想买一口奶锅，预算在80到180元之间，要316L不锈钢材质，不要表面涂层", {"price_min": 80, "price_max": 180, "attributes.material": "316L不锈钢", "attributes.coating": False})
    add(c, "属性", "14厘米带盖奶锅", {"attributes.size": "14cm", "attributes.lid_included": True})
    add(c, "属性", "304不锈钢的无涂层奶锅", {"attributes.material": "304不锈钢", "attributes.coating": False})
    add(c, "属性", "18厘米奶锅，不要铝合金", {"attributes.size": "18cm", "not.attributes.material": "铝合金"})
    add(c, "属性", "不带盖的16厘米奶锅", {"attributes.size": "16cm", "attributes.lid_included": False})
    add(c, "属性", "有涂层的铝合金奶锅", {"attributes.material": "铝合金", "attributes.coating": True})
    add(c, "属性", "带盖的316L奶锅", {"attributes.material": "316L不锈钢", "attributes.lid_included": True})
    add(c, "价格", "150元以内的苏泊尔奶锅", {"price_max": 150, "brand": "苏泊尔"})
    add(c, "价格", "80到120块钱的奶锅", {"price_min": 80, "price_max": 120})
    add(c, "价格", "价格不低于100元的18厘米奶锅", {"price_min": 100, "attributes.size": "18cm"})
    add(c, "价格", "200元以内带盖的辅食奶锅", {"price_max": 200, "attributes.lid_included": True})
    add(c, "场景", "做宝宝辅食用，想买14厘米的奶锅", {"attributes.size": "14cm"}, "辅食场景由品类支持，14厘米是明确尺寸要求，不推断实际容量。")
    add(c, "场景", "给家里辅食锅配个替换锅，原来用16厘米，这次也要16厘米", {"attributes.size": "16cm"}, "购买的是完整替换奶锅，不是单独锅盖或配件。")
    add(c, "场景", "给妈妈买个做宝宝辅食的带盖奶锅", {"attributes.lid_included": True}, "送给妈妈不额外意味着某品牌、高价或礼盒；明确需要带盖奶锅。")
    add(c, "场景", "辅食备餐想添个18厘米的奶锅，不要涂层", {"attributes.size": "18cm", "attributes.coating": False}, "只确认品类、尺寸和无涂层；不推断人数、炉具和保温性能。")
    add(c, "长尾", "爱仕达14厘米铝合金有涂层奶锅", {"brand": "爱仕达", "attributes.size": "14cm", "attributes.material": "铝合金", "attributes.coating": True})
    add(c, "长尾", "九阳316L奶锅要18厘米，不要锅盖", {"brand": "九阳", "attributes.material": "316L不锈钢", "attributes.size": "18cm", "attributes.lid_included": False})
    add(c, "长尾", "150元以内的苏泊尔16厘米304无涂层奶锅", {"brand": "苏泊尔", "attributes.size": "16cm", "attributes.material": "304不锈钢", "attributes.coating": False, "price_max": 150})

    c = "奶粉"
    add(c, "精确", "飞鹤4段900克奶粉", {"brand": "飞鹤", "attributes.stage": 4, "attributes.net_weight_g": 900})
    add(c, "精确", "诺优能3段700g奶粉", {"brand": "诺优能", "attributes.stage": 3, "attributes.net_weight_g": 700})
    add(c, "模糊", "想看看三段奶粉", {"attributes.stage": 3})
    add(c, "模糊", "有小罐一点的奶粉吗，400克的", {"attributes.net_weight_g": 400}, "400克是明确单件净含量，不根据总包装数量改变规格判断。")
    add(c, "长", "想囤一些奶粉，要美素佳儿3段、每件800克，整件商品里有两包装的", {"brand": "美素佳儿", "attributes.stage": 3, "attributes.net_weight_g": 800, "attributes.pack_count": 2})
    add(c, "属性", "900克单包装的4段奶粉", {"attributes.net_weight_g": 900, "attributes.pack_count": 1, "attributes.stage": 4})
    add(c, "属性", "3段奶粉，不要爱他美品牌", {"attributes.stage": 3, "not.brand": "爱他美"})
    add(c, "价格", "200元以内的800克奶粉", {"price_max": 200, "attributes.net_weight_g": 800}, "预算指整件总价，净含量指单件规格，不换算每克价格。")
    add(c, "场景", "出门要带一份奶粉，想找400克单包装的", {"attributes.net_weight_g": 400, "attributes.pack_count": 1}, "便携需求以用户指定规格判断，不推断包装重量、开封保存或携带规则。")
    add(c, "场景", "给家里补货，找四包装的3段奶粉", {"attributes.pack_count": 4, "attributes.stage": 3}, "补货场景不隐含用户年龄或饮食适应性，按段数和包装数标注。")
    add(c, "长尾", "伊利4段700克奶粉三包装", {"brand": "伊利", "attributes.stage": 4, "attributes.net_weight_g": 700, "attributes.pack_count": 3})

    c = "奶瓶"
    add(c, "精确", "贝亲PPSU宽口径奶瓶", {"brand": "贝亲", "attributes.material": "PPSU", "attributes.neck_type": "宽口径"})
    add(c, "精确", "布朗博士300毫升奶瓶", {"brand": "布朗博士", "attributes.capacity_ml": 300})
    add(c, "模糊", "不要玻璃的宝宝奶瓶", {"not.attributes.material": "玻璃"})
    add(c, "长", "想换个奶瓶，要260毫升的PPSU材质，买一个装的，品牌别选NUK", {"attributes.capacity_ml": 260, "attributes.material": "PPSU", "attributes.pack_count": 1, "not.brand": "NUK"})
    add(c, "属性", "160毫升玻璃奶瓶", {"attributes.capacity_ml": 160, "attributes.material": "玻璃"})
    add(c, "属性", "标准口径的PP奶瓶", {"attributes.neck_type": "标准口径", "attributes.material": "PP"})
    add(c, "属性", "透明的宽口径奶瓶", {"attributes.color": "透明", "attributes.neck_type": "宽口径"})
    add(c, "价格", "150元以内的贝亲奶瓶", {"price_max": 150, "brand": "贝亲"})
    add(c, "价格", "80到200元的300ml奶瓶", {"price_min": 80, "price_max": 200, "attributes.capacity_ml": 300})
    add(c, "场景", "家里和外出各备一个，买两包装的180毫升奶瓶", {"attributes.pack_count": 2, "attributes.capacity_ml": 180}, "场景已明确为两包装及180ml，不推断防漏性能。")
    add(c, "长尾", "NUK粉色标准口径180毫升PP奶瓶", {"brand": "NUK", "attributes.color": "粉色", "attributes.neck_type": "标准口径", "attributes.capacity_ml": 180, "attributes.material": "PP"})

    c = "纸尿裤"
    add(c, "精确", "花王L码纸尿裤", {"brand": "花王", "attributes.size": "L"})
    add(c, "模糊", "宝宝尿不湿，找S码的", {"attributes.size": "S"}, "尿不湿在本题解释为纸尿裤；不以拉拉裤替代。")
    add(c, "模糊", "刚出生穿的NB纸尿裤", {"attributes.size": "NB"}, "按明确NB码标注，不推断具体婴儿体重或医学适用性。")
    add(c, "长", "想囤纸尿裤，要帮宝适M码、每包64片的，两包装整件价格不超过200元", {"brand": "帮宝适", "attributes.size": "M", "attributes.pieces_per_pack": 64, "attributes.pack_count": 2, "price_max": 200})
    add(c, "属性", "每包80片的XL纸尿裤", {"attributes.pieces_per_pack": 80, "attributes.size": "XL"})
    add(c, "属性", "L码纸尿裤，不要花王", {"attributes.size": "L", "not.brand": "花王"})
    add(c, "价格", "50到120元的S码纸尿裤", {"price_min": 50, "price_max": 120, "attributes.size": "S"})
    add(c, "场景", "准备待产包，找一包装的NB码纸尿裤", {"attributes.size": "NB", "attributes.pack_count": 1}, "只确认纸尿裤、NB和一包装；不推断待产包的其他用品或个人适用性。")
    add(c, "长尾", "大王XL纸尿裤每包32片三包装", {"brand": "大王", "attributes.size": "XL", "attributes.pieces_per_pack": 32, "attributes.pack_count": 3})

    c = "奶瓶清洗剂"
    add(c, "精确", "贝亲500毫升奶瓶清洗剂", {"brand": "贝亲", "attributes.volume_ml": 500})
    add(c, "模糊", "洗奶瓶那个，想要没香味的", {"attributes.scent": "无香型"}, "解释为无香型奶瓶清洗剂；不扩大为消毒剂。")
    add(c, "长", "家里的奶瓶清洗剂用完了，要800毫升补充装、无香型的，品牌不限", {"attributes.volume_ml": 800, "attributes.package_type": "补充装", "attributes.scent": "无香型"})
    add(c, "属性", "瓶装淡香型奶瓶清洗剂", {"attributes.package_type": "瓶装", "attributes.scent": "淡香型"})
    add(c, "价格", "50元以内的奶瓶清洗剂", {"price_max": 50})
    add(c, "场景", "家里有空瓶了，找奶瓶清洗剂补充装", {"attributes.package_type": "补充装"}, "只判断补充装，不推断与特定容器的匹配或混用安全性。")
    add(c, "长尾", "NUK无香型400ml奶瓶清洗剂三包装", {"brand": "NUK", "attributes.scent": "无香型", "attributes.volume_ml": 400, "attributes.pack_count": 3})

    c = "拉拉裤"
    add(c, "精确", "好奇XXL拉拉裤", {"brand": "好奇", "attributes.size": "XXL"})
    add(c, "模糊", "宝宝穿的裤型尿裤，要L号", {"attributes.size": "L"}, "裤型尿裤解释为拉拉裤，L号是明确要求，不用纸尿裤替代。")
    add(c, "属性", "每包60片的XL拉拉裤", {"attributes.pieces_per_pack": 60, "attributes.size": "XL"})
    add(c, "价格", "100元以内的XXL拉拉裤", {"price_max": 100, "attributes.size": "XXL"})

    c = "婴儿湿巾"
    add(c, "模糊", "给宝宝用的湿纸巾", intent="解释为婴儿湿巾，未要求材质、包装或杀菌功能。")
    add(c, "属性", "翻盖装的棉柔无纺布婴儿湿巾", {"attributes.package_type": "翻盖装", "attributes.material": "棉柔无纺布"})
    add(c, "价格", "40元以内的婴儿湿巾", {"price_max": 40})
    add(c, "场景", "家里常备湿巾，要80抽翻盖装的", {"attributes.sheets_per_pack": 80, "attributes.package_type": "翻盖装"}, "以80抽和翻盖装支持常备需求，不推断保湿、消毒或保质期。")

    c = "奶瓶刷"
    add(c, "精确", "贝亲海绵奶瓶刷", {"brand": "贝亲", "attributes.brush_material": "海绵"})
    add(c, "模糊", "刷奶瓶里面用的刷子", intent="解释为奶瓶刷，不是清洗剂或单独奶嘴。")
    add(c, "属性", "旋转柄的尼龙奶瓶刷", {"attributes.handle_type": "旋转柄", "attributes.brush_material": "尼龙"})
    add(c, "场景", "奶瓶和奶嘴一起清洗，想买附奶嘴刷的刷子", {"attributes.includes_nipple_brush": True}, "附带奶嘴刷为明确场景条件，不推断除菌能力。")

    c = "儿童餐具"
    add(c, "精确", "babycare三件套儿童餐具", {"brand": "babycare", "attributes.set_pieces": 3})
    add(c, "属性", "米白色PP儿童餐具", {"attributes.color": "米白", "attributes.material": "PP"})
    add(c, "价格", "100元以内的304不锈钢儿童餐具", {"price_max": 100, "attributes.material": "304不锈钢"})
    add(c, "场景", "孩子学吃饭准备一套五件套餐具", {"attributes.set_pieces": 5}, "按儿童餐具和五件套判断，不把练习吃饭推断为防滑或吸盘功能。")

    c = "儿童水杯"
    add(c, "长", "想给孩子换个杯子，要300毫升的吸管杯，不要PP材质，整件预算150元以内", {"attributes.capacity_ml": 300, "attributes.cup_type": "吸管杯", "not.attributes.material": "PP", "price_max": 150})
    add(c, "价格", "100到200元的膳魔师儿童水杯", {"price_min": 100, "price_max": 200, "brand": "膳魔师"})
    add(c, "场景", "外出带着喝水，想找240毫升的儿童吸管杯", {"attributes.capacity_ml": 240, "attributes.cup_type": "吸管杯"}, "外出用途不隐含防漏或保温，按明确容量和杯型匹配。")
    add(c, "长尾", "贝亲浅蓝色350毫升Tritan吸管杯", {"brand": "贝亲", "attributes.color": "浅蓝", "attributes.capacity_ml": 350, "attributes.material": "Tritan", "attributes.cup_type": "吸管杯"})

    # Closely related paraphrases share intent groups even when their main types differ.
    groups = {
        "宝宝辅食锅都有哪些": "SI015_BROWSE_POT",
        "煮一点宝宝饭的那种奶锅": "SI015_BROWSE_POT",
        "找口配盖子的宝宝锅": "SI018_LID_POT",
        "给妈妈买个做宝宝辅食的带盖奶锅": "SI018_LID_POT",
        "带奶嘴刷的硅胶奶瓶刷": "SI008",
    }
    for q in rows:
        q["intent_group_id"] = groups.get(q["query"], q["intent_group_id"])
    assert len(rows) == 86
    return calibration + rows
