"""Only the calibration queries; author the remaining 86 after human feedback."""

TYPE_QUOTAS = {"精确": 15, "模糊": 15, "长": 10, "属性": 20, "价格": 15, "场景": 15, "长尾": 10}
CATEGORY_QUOTAS = {"辅食奶锅": 33, "奶瓶": 12, "奶粉": 12, "纸尿裤": 10,
                   "奶瓶清洗剂": 8, "拉拉裤": 5, "婴儿湿巾": 5, "奶瓶刷": 5,
                   "儿童餐具": 5, "儿童水杯": 5}


def pending():
    return {"status": "pending", "reviewer": "", "reviewed_at": "", "notes": ""}


def calibration_queries():
    # Constraints describe the intended judgment, not the production parser output.
    rows = [
        ("精确", "辅食奶锅", "苏泊尔304不锈钢奶锅", {"brand": "苏泊尔", "attributes.material": "304不锈钢"}, {},
         "明确品牌、材质和品类，不要求锅盖或特定直径。"),
        ("精确", "奶粉", "爱他美3段800克奶粉", {"brand": "爱他美", "attributes.stage": 3, "attributes.net_weight_g": 800}, {},
         "品牌、段数与单件净含量均需匹配；不推断营养效果。"),
        ("模糊", "辅食奶锅", "给娃弄点辅食的小锅", {}, {"preferred_sizes": ["14cm", "16cm"]},
         "解释为辅食奶锅；小尺寸是软偏好，14/16cm优于18cm，不承诺具体烹饪表现。"),
        ("模糊", "奶瓶清洗剂", "洗奶瓶用的那个清洁液", {}, {},
         "解释为奶瓶清洗剂，不是奶瓶刷；不增加除菌或消毒要求。"),
        ("长", "辅食奶锅", "想买个给孩子做辅食的奶锅，预算100元以内，要不锈钢的，不要涂层，最好带个盖子", 
         {"price_max": 100, "attributes.material": ["304不锈钢", "316L不锈钢"], "attributes.coating": False},
         {"lid_included": True}, "预算含100元；锅盖是软偏好，不能当硬条件。"),
        ("长", "奶瓶", "家里想换个奶瓶，要宽口径、240毫升的，不要玻璃材质，花费控制在200元以内", 
         {"price_max": 200, "attributes.neck_type": "宽口径", "attributes.capacity_ml": 240, "not.attributes.material": "玻璃"}, {},
         "明确容量、口径、排除玻璃和预算；不额外推断防胀气等功能。"),
        ("属性", "辅食奶锅", "不要涂层的16厘米奶锅", {"attributes.coating": False, "attributes.size": "16cm"}, {},
         "涂层必须明确为布尔false；字段缺失不能当作无涂层。"),
        ("属性", "奶瓶刷", "带奶嘴刷的硅胶奶瓶刷", {"attributes.includes_nipple_brush": True, "attributes.brush_material": "硅胶"}, {},
         "刷毛材质与附带奶嘴刷均须有属性证据。"),
        ("价格", "纸尿裤", "100元以内的M码纸尿裤", {"price_max": 100, "attributes.size": "M"}, {},
         "比较商品整件价格，含100元，不换算每片价格。"),
        ("价格", "拉拉裤", "50到150元的XL拉拉裤", {"price_min": 50, "price_max": 150, "attributes.size": "XL"}, {},
         "价格区间包含两端，拉拉裤与纸尿裤不混同。"),
        ("场景", "婴儿湿巾", "带宝宝出门放包里的便携装湿巾", {"attributes.package_type": "便携装"}, {},
         "场景由明确便携装属性支持；不自行添加无酒精、可入口等承诺。"),
        ("场景", "儿童餐具", "给刚开始吃辅食的孩子准备一套硅胶餐具", {"attributes.material": "硅胶"}, {},
         "解释为儿童硅胶餐具；年龄适配仅引用商品标注6个月以上，不作医疗或安全结论。"),
        ("长尾", "辅食奶锅", "14cm的316L奶锅，要无涂层还带盖", 
         {"attributes.size": "14cm", "attributes.material": "316L不锈钢", "attributes.coating": False, "attributes.lid_included": True}, {},
         "多个低频条件联合；316L不能用304替代。"),
        ("长尾", "儿童水杯", "Tritan材质400毫升直饮儿童杯", 
         {"attributes.material": "Tritan", "attributes.capacity_ml": 400, "attributes.cup_type": "直饮杯"}, {},
         "材质、容量、杯型同时匹配；不把直饮杯与吸管杯视为同款。"),
    ]
    return [{"query_id": f"SQ{i:03}", "query": text, "primary_type": kind,
             "category": category, "tags": [kind], "intent_group_id": f"SI{i:03}",
             "intent": intent, "hard_constraints": {"category": category, **hard},
             "soft_preferences": soft, "review": pending()}
            for i, (kind, category, text, hard, soft, intent) in enumerate(rows, 1)]
