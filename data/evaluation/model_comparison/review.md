# 100题人工复核材料（吴琼靖已确认）

数据来自合成商品目录；自动标签草稿已由吴琼靖完成意图及全量商品标签复核。确认记录见review.json。

请逐题核对：预期状态、被评分字段、未明示约束是否被添加，以及全量商品相关性标签。
全量商品见 products.jsonl，全量标签见 qrels.jsonl（未列出的商品为0）。
可编辑 questions.jsonl 的 expected/acceptable_values 与 qrels.jsonl 的 grades。
review.html 可按题查看所有商品及等级；修改后再次运行 prepare --refresh-review。
等级2完整满足，1硬条件满足但软需求较弱，0不相关或硬条件不满足。
本批草稿未额外要求软功能，故初始等级均为2或0；不能仅为增加层次而虚构等级1。

确认步骤见 docs/model_comparison.md；review.json 必须记录真实复核人、两类完整ID和当前文件哈希。

## MC001 · 基础 · 推荐一些奶瓶清洗剂

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2200；接受变体：{}。


- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006602：babycare 800ml 瓶装 奶瓶清洗剂 2包装 学习款0006602 [模拟] / babycare / ¥71.56 / {"volume_ml": 800, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006602", "synthetic": true}
- 样例 SIM0006603：babycare 600ml 瓶装 奶瓶清洗剂 1包装 学习款0006603 [模拟] / babycare / ¥19.45 / {"volume_ml": 600, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006603", "synthetic": true}

## MC002 · 基础 · 想买奶瓶清洗剂，价格不超过50元

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 50.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：758；接受变体：{}。


- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006603：babycare 600ml 瓶装 奶瓶清洗剂 1包装 学习款0006603 [模拟] / babycare / ¥19.45 / {"volume_ml": 600, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006603", "synthetic": true}
- 样例 SIM0006604：babycare 600ml 瓶装 奶瓶清洗剂 2包装 学习款0006604 [模拟] / babycare / ¥45.91 / {"volume_ml": 600, "package_type": "瓶装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006604", "synthetic": true}

## MC003 · 基础 · 推荐一些奶瓶刷

`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。


- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}
- 样例 SIM0015002：贝亲 尼龙 奶瓶刷 2包装 学习款0015002 [模拟] / 贝亲 / ¥29.23 / {"brush_material": "尼龙", "handle_type": "旋转柄", "includes_nipple_brush": true, "pack_count": 2, "model": "学习款0015002", "synthetic": true}
- 样例 SIM0015003：NUK 尼龙 奶瓶刷 2包装 学习款0015003 [模拟] / NUK / ¥23.43 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015003", "synthetic": true}

## MC004 · 基础 · 想买奶瓶刷，价格不超过30元

`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 30.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：457；接受变体：{}。


- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}
- 样例 SIM0015002：贝亲 尼龙 奶瓶刷 2包装 学习款0015002 [模拟] / 贝亲 / ¥29.23 / {"brush_material": "尼龙", "handle_type": "旋转柄", "includes_nipple_brush": true, "pack_count": 2, "model": "学习款0015002", "synthetic": true}
- 样例 SIM0015003：NUK 尼龙 奶瓶刷 2包装 学习款0015003 [模拟] / NUK / ¥23.43 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015003", "synthetic": true}

## MC005 · 基础 · 推荐一些奶粉

`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：4000；接受变体：{}。


- 样例 SIM0000001：美素佳儿 3段 800g 奶粉 2包装 学习款0000001 [模拟] / 美素佳儿 / ¥323.04 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 800, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000001", "synthetic": true}
- 样例 SIM0000002：飞鹤 4段 900g 奶粉 2包装 学习款0000002 [模拟] / 飞鹤 / ¥208.46 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 900, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000002", "synthetic": true}
- 样例 SIM0000003：爱他美 4段 800g 奶粉 1包装 学习款0000003 [模拟] / 爱他美 / ¥126.81 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 800, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000003", "synthetic": true}

## MC006 · 基础 · 想买奶粉，价格不超过340元

`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 340.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1122；接受变体：{}。


- 样例 SIM0000001：美素佳儿 3段 800g 奶粉 2包装 学习款0000001 [模拟] / 美素佳儿 / ¥323.04 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 800, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000001", "synthetic": true}
- 样例 SIM0000002：飞鹤 4段 900g 奶粉 2包装 学习款0000002 [模拟] / 飞鹤 / ¥208.46 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 900, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000002", "synthetic": true}
- 样例 SIM0000003：爱他美 4段 800g 奶粉 1包装 学习款0000003 [模拟] / 爱他美 / ¥126.81 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 800, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000003", "synthetic": true}

## MC007 · 基础 · 推荐一些奶瓶

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2600；接受变体：{}。


- 样例 SIM0004001：贝亲 PP 180ml 浅绿 奶瓶 2包装 学习款0004001 [模拟] / 贝亲 / ¥219.44 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "浅绿", "pack_count": 2, "model": "学习款0004001", "synthetic": true}
- 样例 SIM0004002：飞利浦新安怡 PPSU 300ml 透明 奶瓶 2包装 学习款0004002 [模拟] / 飞利浦新安怡 / ¥184.2 / {"material": "PPSU", "capacity_ml": 300, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004002", "synthetic": true}
- 样例 SIM0004003：飞利浦新安怡 PP 180ml 粉色 奶瓶 2包装 学习款0004003 [模拟] / 飞利浦新安怡 / ¥166.91 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "粉色", "pack_count": 2, "model": "学习款0004003", "synthetic": true}

## MC008 · 基础 · 想买奶瓶，价格不超过230元

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 230.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2091；接受变体：{}。


- 样例 SIM0004001：贝亲 PP 180ml 浅绿 奶瓶 2包装 学习款0004001 [模拟] / 贝亲 / ¥219.44 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "浅绿", "pack_count": 2, "model": "学习款0004001", "synthetic": true}
- 样例 SIM0004002：飞利浦新安怡 PPSU 300ml 透明 奶瓶 2包装 学习款0004002 [模拟] / 飞利浦新安怡 / ¥184.2 / {"material": "PPSU", "capacity_ml": 300, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004002", "synthetic": true}
- 样例 SIM0004003：飞利浦新安怡 PP 180ml 粉色 奶瓶 2包装 学习款0004003 [模拟] / 飞利浦新安怡 / ¥166.91 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "粉色", "pack_count": 2, "model": "学习款0004003", "synthetic": true}

## MC009 · 基础 · 推荐一些纸尿裤

`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：3000；接受变体：{}。


- 样例 SIM0008801：帮宝适 XL 80片/包 纸尿裤 3包装 学习款0008801 [模拟] / 帮宝适 / ¥348.4 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 80, "pack_count": 3, "model": "学习款0008801", "synthetic": true}
- 样例 SIM0008802：帮宝适 M 64片/包 纸尿裤 2包装 学习款0008802 [模拟] / 帮宝适 / ¥241.65 / {"size": "M", "weight_range_kg": "6–11", "pieces_per_pack": 64, "pack_count": 2, "model": "学习款0008802", "synthetic": true}
- 样例 SIM0008803：花王 NB 64片/包 纸尿裤 3包装 学习款0008803 [模拟] / 花王 / ¥223.61 / {"size": "NB", "weight_range_kg": "0–5", "pieces_per_pack": 64, "pack_count": 3, "model": "学习款0008803", "synthetic": true}

## MC010 · 基础 · 想买纸尿裤，价格不超过360元

`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 360.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2794；接受变体：{}。


- 样例 SIM0008801：帮宝适 XL 80片/包 纸尿裤 3包装 学习款0008801 [模拟] / 帮宝适 / ¥348.4 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 80, "pack_count": 3, "model": "学习款0008801", "synthetic": true}
- 样例 SIM0008802：帮宝适 M 64片/包 纸尿裤 2包装 学习款0008802 [模拟] / 帮宝适 / ¥241.65 / {"size": "M", "weight_range_kg": "6–11", "pieces_per_pack": 64, "pack_count": 2, "model": "学习款0008802", "synthetic": true}
- 样例 SIM0008803：花王 NB 64片/包 纸尿裤 3包装 学习款0008803 [模拟] / 花王 / ¥223.61 / {"size": "NB", "weight_range_kg": "0–5", "pieces_per_pack": 64, "pack_count": 3, "model": "学习款0008803", "synthetic": true}

## MC011 · 基础 · 推荐一些拉拉裤

`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1800；接受变体：{}。


- 样例 SIM0011801：帮宝适 XXL 24片/包 拉拉裤 1包装 学习款0011801 [模拟] / 帮宝适 / ¥146.47 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 24, "pack_count": 1, "model": "学习款0011801", "synthetic": true}
- 样例 SIM0011802：花王 L 60片/包 拉拉裤 1包装 学习款0011802 [模拟] / 花王 / ¥87.9 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011802", "synthetic": true}
- 样例 SIM0011803：大王 XL 60片/包 拉拉裤 1包装 学习款0011803 [模拟] / 大王 / ¥177.12 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011803", "synthetic": true}

## MC012 · 基础 · 想买拉拉裤，价格不超过160元

`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 160.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：828；接受变体：{}。


- 样例 SIM0011801：帮宝适 XXL 24片/包 拉拉裤 1包装 学习款0011801 [模拟] / 帮宝适 / ¥146.47 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 24, "pack_count": 1, "model": "学习款0011801", "synthetic": true}
- 样例 SIM0011802：花王 L 60片/包 拉拉裤 1包装 学习款0011802 [模拟] / 花王 / ¥87.9 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011802", "synthetic": true}
- 样例 SIM0011804：帮宝适 L 48片/包 拉拉裤 1包装 学习款0011804 [模拟] / 帮宝适 / ¥119.13 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 48, "pack_count": 1, "model": "学习款0011804", "synthetic": true}

## MC013 · 基础 · 推荐一些婴儿湿巾

`{"status": "ready", "category": "婴儿湿巾", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1400；接受变体：{}。


- 样例 SIM0013601：贝亲 无纺布 80抽/包 便携装 婴儿湿巾 10包装 学习款0013601 [模拟] / 贝亲 / ¥103.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013601", "synthetic": true}
- 样例 SIM0013602：好奇 无纺布 80抽/包 便携装 婴儿湿巾 6包装 学习款0013602 [模拟] / 好奇 / ¥124.9 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013602", "synthetic": true}
- 样例 SIM0013603：贝亲 棉柔无纺布 60抽/包 便携装 婴儿湿巾 6包装 学习款0013603 [模拟] / 贝亲 / ¥40.99 / {"sheets_per_pack": 60, "material": "棉柔无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013603", "synthetic": true}

## MC014 · 基础 · 想买婴儿湿巾，价格不超过120元

`{"status": "ready", "category": "婴儿湿巾", "price_min": null, "price_max": 120.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：899；接受变体：{}。


- 样例 SIM0013601：贝亲 无纺布 80抽/包 便携装 婴儿湿巾 10包装 学习款0013601 [模拟] / 贝亲 / ¥103.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013601", "synthetic": true}
- 样例 SIM0013603：贝亲 棉柔无纺布 60抽/包 便携装 婴儿湿巾 6包装 学习款0013603 [模拟] / 贝亲 / ¥40.99 / {"sheets_per_pack": 60, "material": "棉柔无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013603", "synthetic": true}
- 样例 SIM0013604：babycare 棉柔无纺布 20抽/包 翻盖装 婴儿湿巾 12包装 学习款0013604 [模拟] / babycare / ¥63.17 / {"sheets_per_pack": 20, "material": "棉柔无纺布", "package_type": "翻盖装", "pack_count": 12, "model": "学习款0013604", "synthetic": true}

## MC015 · 基础 · 推荐一些儿童餐具

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1400；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016202：NUK PP 3件套 米白 儿童餐具 1包装 学习款0016202 [模拟] / NUK / ¥32.64 / {"material": "PP", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016202", "synthetic": true}
- 样例 SIM0016203：贝亲 PP 3件套 浅蓝 儿童餐具 1包装 学习款0016203 [模拟] / 贝亲 / ¥72.98 / {"material": "PP", "set_pieces": 3, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016203", "synthetic": true}

## MC016 · 基础 · 想买儿童餐具，价格不超过120元

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": 120.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1400；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016202：NUK PP 3件套 米白 儿童餐具 1包装 学习款0016202 [模拟] / NUK / ¥32.64 / {"material": "PP", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016202", "synthetic": true}
- 样例 SIM0016203：贝亲 PP 3件套 浅蓝 儿童餐具 1包装 学习款0016203 [模拟] / 贝亲 / ¥72.98 / {"material": "PP", "set_pieces": 3, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016203", "synthetic": true}

## MC017 · 基础 · 推荐一些辅食奶锅

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017602：爱仕达 铝合金 16cm 辅食奶锅 1包装 学习款0017602 [模拟] / 爱仕达 / ¥49.44 / {"material": "铝合金", "coating": true, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017602", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}

## MC018 · 基础 · 想买辅食奶锅，价格不超过110元

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 110.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：454；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017602：爱仕达 铝合金 16cm 辅食奶锅 1包装 学习款0017602 [模拟] / 爱仕达 / ¥49.44 / {"material": "铝合金", "coating": true, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017602", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}

## MC019 · 基础 · 推荐一些儿童水杯

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。


- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018803：膳魔师 316L不锈钢 300ml 浅蓝 吸管杯 儿童水杯 1包装 学习款0018803 [模拟] / 膳魔师 / ¥38.07 / {"material": "316L不锈钢", "capacity_ml": 300, "cup_type": "吸管杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018803", "synthetic": true}

## MC020 · 基础 · 想买儿童水杯，价格不超过170元

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": 170.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。


- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018803：膳魔师 316L不锈钢 300ml 浅蓝 吸管杯 儿童水杯 1包装 学习款0018803 [模拟] / 膳魔师 / ¥38.07 / {"material": "316L不锈钢", "capacity_ml": 300, "cup_type": "吸管杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018803", "synthetic": true}

## MC021 · 组合 · 推荐贝亲的奶瓶清洗剂，预算上限60元

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 60.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：358；接受变体：{}。


- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006605：贝亲 400ml 补充装 奶瓶清洗剂 1包装 学习款0006605 [模拟] / 贝亲 / ¥46.7 / {"volume_ml": 400, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006605", "synthetic": true}
- 样例 SIM0006608：贝亲 800ml 瓶装 奶瓶清洗剂 1包装 学习款0006608 [模拟] / 贝亲 / ¥24.81 / {"volume_ml": 800, "package_type": "瓶装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006608", "synthetic": true}

## MC022 · 组合 · 贝亲的奶瓶清洗剂，价格在24到60元之间

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": 24.0, "price_max": 60.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：313；接受变体：{}。


- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006605：贝亲 400ml 补充装 奶瓶清洗剂 1包装 学习款0006605 [模拟] / 贝亲 / ¥46.7 / {"volume_ml": 400, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006605", "synthetic": true}
- 样例 SIM0006608：贝亲 800ml 瓶装 奶瓶清洗剂 1包装 学习款0006608 [模拟] / 贝亲 / ¥24.81 / {"volume_ml": 800, "package_type": "瓶装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006608", "synthetic": true}

## MC023 · 组合 · 推荐NUK的奶瓶刷，预算上限40元

`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 40.0, "material": null, "coating": null, "brands": ["NUK"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：259；接受变体：{}。


- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}
- 样例 SIM0015003：NUK 尼龙 奶瓶刷 2包装 学习款0015003 [模拟] / NUK / ¥23.43 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015003", "synthetic": true}
- 样例 SIM0015008：NUK 尼龙 奶瓶刷 1包装 学习款0015008 [模拟] / NUK / ¥12.76 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015008", "synthetic": true}

## MC024 · 组合 · NUK的奶瓶刷，价格在6到40元之间

`{"status": "ready", "category": "奶瓶刷", "price_min": 6.0, "price_max": 40.0, "material": null, "coating": null, "brands": ["NUK"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：259；接受变体：{}。


- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}
- 样例 SIM0015003：NUK 尼龙 奶瓶刷 2包装 学习款0015003 [模拟] / NUK / ¥23.43 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015003", "synthetic": true}
- 样例 SIM0015008：NUK 尼龙 奶瓶刷 1包装 学习款0015008 [模拟] / NUK / ¥12.76 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015008", "synthetic": true}

## MC025 · 组合 · 推荐美素佳儿的奶粉，预算上限350元

`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 350.0, "material": null, "coating": null, "brands": ["美素佳儿"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：239；接受变体：{}。


- 样例 SIM0000001：美素佳儿 3段 800g 奶粉 2包装 学习款0000001 [模拟] / 美素佳儿 / ¥323.04 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 800, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000001", "synthetic": true}
- 样例 SIM0000021：美素佳儿 3段 700g 奶粉 1包装 学习款0000021 [模拟] / 美素佳儿 / ¥172.72 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 700, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000021", "synthetic": true}
- 样例 SIM0000039：美素佳儿 4段 700g 奶粉 2包装 学习款0000039 [模拟] / 美素佳儿 / ¥240.4 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 700, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000039", "synthetic": true}

## MC026 · 组合 · 美素佳儿的奶粉，价格在313到350元之间

`{"status": "ready", "category": "奶粉", "price_min": 313.0, "price_max": 350.0, "material": null, "coating": null, "brands": ["美素佳儿"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：54；接受变体：{}。


- 样例 SIM0000001：美素佳儿 3段 800g 奶粉 2包装 学习款0000001 [模拟] / 美素佳儿 / ¥323.04 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 800, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000001", "synthetic": true}
- 样例 SIM0000298：美素佳儿 3段 800g 奶粉 1包装 学习款0000298 [模拟] / 美素佳儿 / ¥335.63 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 800, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000298", "synthetic": true}
- 样例 SIM0000394：美素佳儿 3段 700g 奶粉 2包装 学习款0000394 [模拟] / 美素佳儿 / ¥348.72 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 700, "pack_count": 2, "milk_source": "牛乳", "model": "学习款0000394", "synthetic": true}

## MC027 · 组合 · 推荐贝亲的奶瓶，预算上限240元

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 240.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：546；接受变体：{}。


- 样例 SIM0004001：贝亲 PP 180ml 浅绿 奶瓶 2包装 学习款0004001 [模拟] / 贝亲 / ¥219.44 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "浅绿", "pack_count": 2, "model": "学习款0004001", "synthetic": true}
- 样例 SIM0004012：贝亲 玻璃 260ml 粉色 奶瓶 2包装 学习款0004012 [模拟] / 贝亲 / ¥73.79 / {"material": "玻璃", "capacity_ml": 260, "neck_type": "标准口径", "color": "粉色", "pack_count": 2, "model": "学习款0004012", "synthetic": true}
- 样例 SIM0004017：贝亲 PP 240ml 浅蓝 奶瓶 1包装 学习款0004017 [模拟] / 贝亲 / ¥94.09 / {"material": "PP", "capacity_ml": 240, "neck_type": "标准口径", "color": "浅蓝", "pack_count": 1, "model": "学习款0004017", "synthetic": true}

## MC028 · 组合 · 买贝亲的奶瓶，材质要PP，240元以内

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 240.0, "material": "PP", "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：201；接受变体：{}。


- 样例 SIM0004001：贝亲 PP 180ml 浅绿 奶瓶 2包装 学习款0004001 [模拟] / 贝亲 / ¥219.44 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "浅绿", "pack_count": 2, "model": "学习款0004001", "synthetic": true}
- 样例 SIM0004017：贝亲 PP 240ml 浅蓝 奶瓶 1包装 学习款0004017 [模拟] / 贝亲 / ¥94.09 / {"material": "PP", "capacity_ml": 240, "neck_type": "标准口径", "color": "浅蓝", "pack_count": 1, "model": "学习款0004017", "synthetic": true}
- 样例 SIM0004029：贝亲 PP 180ml 粉色 奶瓶 2包装 学习款0004029 [模拟] / 贝亲 / ¥110.75 / {"material": "PP", "capacity_ml": 180, "neck_type": "标准口径", "color": "粉色", "pack_count": 2, "model": "学习款0004029", "synthetic": true}

## MC029 · 组合 · 推荐帮宝适的纸尿裤，预算上限370元

`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 370.0, "material": null, "coating": null, "brands": ["帮宝适"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：569；接受变体：{}。


- 样例 SIM0008801：帮宝适 XL 80片/包 纸尿裤 3包装 学习款0008801 [模拟] / 帮宝适 / ¥348.4 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 80, "pack_count": 3, "model": "学习款0008801", "synthetic": true}
- 样例 SIM0008802：帮宝适 M 64片/包 纸尿裤 2包装 学习款0008802 [模拟] / 帮宝适 / ¥241.65 / {"size": "M", "weight_range_kg": "6–11", "pieces_per_pack": 64, "pack_count": 2, "model": "学习款0008802", "synthetic": true}
- 样例 SIM0008804：帮宝适 S 80片/包 纸尿裤 3包装 学习款0008804 [模拟] / 帮宝适 / ¥309.24 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 80, "pack_count": 3, "model": "学习款0008804", "synthetic": true}

## MC030 · 组合 · 帮宝适的纸尿裤，价格在338到370元之间

`{"status": "ready", "category": "纸尿裤", "price_min": 338.0, "price_max": 370.0, "material": null, "coating": null, "brands": ["帮宝适"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：29；接受变体：{}。


- 样例 SIM0008801：帮宝适 XL 80片/包 纸尿裤 3包装 学习款0008801 [模拟] / 帮宝适 / ¥348.4 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 80, "pack_count": 3, "model": "学习款0008801", "synthetic": true}
- 样例 SIM0008870：帮宝适 M 64片/包 纸尿裤 3包装 学习款0008870 [模拟] / 帮宝适 / ¥360.65 / {"size": "M", "weight_range_kg": "6–11", "pieces_per_pack": 64, "pack_count": 3, "model": "学习款0008870", "synthetic": true}
- 样例 SIM0008932：帮宝适 L 32片/包 纸尿裤 3包装 学习款0008932 [模拟] / 帮宝适 / ¥342.94 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 32, "pack_count": 3, "model": "学习款0008932", "synthetic": true}

## MC031 · 组合 · 推荐帮宝适的拉拉裤，预算上限170元

`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 170.0, "material": null, "coating": null, "brands": ["帮宝适"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：194；接受变体：{}。


- 样例 SIM0011801：帮宝适 XXL 24片/包 拉拉裤 1包装 学习款0011801 [模拟] / 帮宝适 / ¥146.47 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 24, "pack_count": 1, "model": "学习款0011801", "synthetic": true}
- 样例 SIM0011804：帮宝适 L 48片/包 拉拉裤 1包装 学习款0011804 [模拟] / 帮宝适 / ¥119.13 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 48, "pack_count": 1, "model": "学习款0011804", "synthetic": true}
- 样例 SIM0011811：帮宝适 XXL 48片/包 拉拉裤 1包装 学习款0011811 [模拟] / 帮宝适 / ¥107.61 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 48, "pack_count": 1, "model": "学习款0011811", "synthetic": true}

## MC032 · 组合 · 帮宝适的拉拉裤，价格在136到170元之间

`{"status": "ready", "category": "拉拉裤", "price_min": 136.0, "price_max": 170.0, "material": null, "coating": null, "brands": ["帮宝适"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：62；接受变体：{}。


- 样例 SIM0011801：帮宝适 XXL 24片/包 拉拉裤 1包装 学习款0011801 [模拟] / 帮宝适 / ¥146.47 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 24, "pack_count": 1, "model": "学习款0011801", "synthetic": true}
- 样例 SIM0011852：帮宝适 XXL 48片/包 拉拉裤 3包装 学习款0011852 [模拟] / 帮宝适 / ¥158.91 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 48, "pack_count": 3, "model": "学习款0011852", "synthetic": true}
- 样例 SIM0011914：帮宝适 XXL 60片/包 拉拉裤 1包装 学习款0011914 [模拟] / 帮宝适 / ¥140.4 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011914", "synthetic": true}

## MC033 · 组合 · 推荐贝亲的婴儿湿巾，预算上限130元

`{"status": "ready", "category": "婴儿湿巾", "price_min": null, "price_max": 130.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：268；接受变体：{}。


- 样例 SIM0013601：贝亲 无纺布 80抽/包 便携装 婴儿湿巾 10包装 学习款0013601 [模拟] / 贝亲 / ¥103.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013601", "synthetic": true}
- 样例 SIM0013603：贝亲 棉柔无纺布 60抽/包 便携装 婴儿湿巾 6包装 学习款0013603 [模拟] / 贝亲 / ¥40.99 / {"sheets_per_pack": 60, "material": "棉柔无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013603", "synthetic": true}
- 样例 SIM0013612：贝亲 棉柔无纺布 20抽/包 便携装 婴儿湿巾 6包装 学习款0013612 [模拟] / 贝亲 / ¥36.88 / {"sheets_per_pack": 20, "material": "棉柔无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013612", "synthetic": true}

## MC034 · 组合 · 买贝亲的婴儿湿巾，材质要无纺布，130元以内

`{"status": "ready", "category": "婴儿湿巾", "price_min": null, "price_max": 130.0, "material": "无纺布", "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：124；接受变体：{}。


- 样例 SIM0013601：贝亲 无纺布 80抽/包 便携装 婴儿湿巾 10包装 学习款0013601 [模拟] / 贝亲 / ¥103.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013601", "synthetic": true}
- 样例 SIM0013623：贝亲 无纺布 60抽/包 便携装 婴儿湿巾 10包装 学习款0013623 [模拟] / 贝亲 / ¥78.0 / {"sheets_per_pack": 60, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013623", "synthetic": true}
- 样例 SIM0013633：贝亲 无纺布 20抽/包 便携装 婴儿湿巾 3包装 学习款0013633 [模拟] / 贝亲 / ¥49.49 / {"sheets_per_pack": 20, "material": "无纺布", "package_type": "便携装", "pack_count": 3, "model": "学习款0013633", "synthetic": true}

## MC035 · 组合 · 推荐贝亲的儿童餐具，预算上限130元

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": 130.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：434；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016203：贝亲 PP 3件套 浅蓝 儿童餐具 1包装 学习款0016203 [模拟] / 贝亲 / ¥72.98 / {"material": "PP", "set_pieces": 3, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016203", "synthetic": true}
- 样例 SIM0016204：贝亲 PP 4件套 米白 儿童餐具 1包装 学习款0016204 [模拟] / 贝亲 / ¥79.9 / {"material": "PP", "set_pieces": 4, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016204", "synthetic": true}

## MC036 · 组合 · 买贝亲的儿童餐具，材质要304不锈钢，130元以内

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": 130.0, "material": "304不锈钢", "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：141；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016206：贝亲 304不锈钢 2件套 粉色 儿童餐具 1包装 学习款0016206 [模拟] / 贝亲 / ¥78.66 / {"material": "304不锈钢", "set_pieces": 2, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016206", "synthetic": true}
- 样例 SIM0016210：贝亲 304不锈钢 2件套 浅蓝 儿童餐具 1包装 学习款0016210 [模拟] / 贝亲 / ¥20.98 / {"material": "304不锈钢", "set_pieces": 2, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016210", "synthetic": true}

## MC037 · 组合 · 推荐爱仕达的辅食奶锅，预算上限120元

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 120.0, "material": null, "coating": null, "brands": ["爱仕达"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：162；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017602：爱仕达 铝合金 16cm 辅食奶锅 1包装 学习款0017602 [模拟] / 爱仕达 / ¥49.44 / {"material": "铝合金", "coating": true, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017602", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}

## MC038 · 组合 · 买爱仕达的辅食奶锅，材质要304不锈钢，120元以内

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 120.0, "material": "304不锈钢", "coating": null, "brands": ["爱仕达"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：47；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017644：爱仕达 304不锈钢 14cm 辅食奶锅 1包装 学习款0017644 [模拟] / 爱仕达 / ¥51.19 / {"material": "304不锈钢", "coating": false, "size": "14cm", "lid_included": false, "pack_count": 1, "model": "学习款0017644", "synthetic": true}
- 样例 SIM0017652：爱仕达 304不锈钢 14cm 辅食奶锅 1包装 学习款0017652 [模拟] / 爱仕达 / ¥109.67 / {"material": "304不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017652", "synthetic": true}

## MC039 · 组合 · 推荐贝亲的儿童水杯，预算上限180元

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": 180.0, "material": null, "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：300；接受变体：{}。


- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018806：贝亲 Tritan 400ml 粉色 吸管杯 儿童水杯 1包装 学习款0018806 [模拟] / 贝亲 / ¥78.93 / {"material": "Tritan", "capacity_ml": 400, "cup_type": "吸管杯", "color": "粉色", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018806", "synthetic": true}
- 样例 SIM0018809：贝亲 PP 350ml 浅蓝 直饮杯 儿童水杯 1包装 学习款0018809 [模拟] / 贝亲 / ¥149.69 / {"material": "PP", "capacity_ml": 350, "cup_type": "直饮杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018809", "synthetic": true}

## MC040 · 组合 · 买贝亲的儿童水杯，材质要PP，180元以内

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": 180.0, "material": "PP", "coating": null, "brands": ["贝亲"], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：100；接受变体：{}。


- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018809：贝亲 PP 350ml 浅蓝 直饮杯 儿童水杯 1包装 学习款0018809 [模拟] / 贝亲 / ¥149.69 / {"material": "PP", "capacity_ml": 350, "cup_type": "直饮杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018809", "synthetic": true}
- 样例 SIM0018825：贝亲 PP 240ml 浅蓝 直饮杯 儿童水杯 1包装 学习款0018825 [模拟] / 贝亲 / ¥130.37 / {"material": "PP", "capacity_ml": 240, "cup_type": "直饮杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018825", "synthetic": true}

## MC041 · 否定边界 · 买奶瓶清洗剂，50到200元之间，不要贝亲品牌

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["贝亲"], "excluded_materials": []}`

相关商品数量：993；接受变体：{}。


- 样例 SIM0006602：babycare 800ml 瓶装 奶瓶清洗剂 2包装 学习款0006602 [模拟] / babycare / ¥71.56 / {"volume_ml": 800, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006602", "synthetic": true}
- 样例 SIM0006606：NUK 500ml 瓶装 奶瓶清洗剂 2包装 学习款0006606 [模拟] / NUK / ¥62.15 / {"volume_ml": 500, "package_type": "瓶装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006606", "synthetic": true}
- 样例 SIM0006609：NUK 600ml 瓶装 奶瓶清洗剂 3包装 学习款0006609 [模拟] / NUK / ¥73.51 / {"volume_ml": 600, "package_type": "瓶装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 3, "model": "学习款0006609", "synthetic": true}

## MC042 · 否定边界 · 买奶瓶刷，50到200元之间，不要NUK品牌

`{"status": "ready", "category": "奶瓶刷", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["NUK"], "excluded_materials": []}`

相关商品数量：191；接受变体：{}。


- 样例 SIM0015006：贝亲 硅胶 奶瓶刷 2包装 学习款0015006 [模拟] / 贝亲 / ¥68.19 / {"brush_material": "硅胶", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015006", "synthetic": true}
- 样例 SIM0015010：babycare 海绵 奶瓶刷 2包装 学习款0015010 [模拟] / babycare / ¥77.87 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015010", "synthetic": true}
- 样例 SIM0015011：贝亲 海绵 奶瓶刷 2包装 学习款0015011 [模拟] / 贝亲 / ¥63.78 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": true, "pack_count": 2, "model": "学习款0015011", "synthetic": true}

## MC043 · 否定边界 · 买奶粉，50到200元之间，不要美素佳儿品牌

`{"status": "ready", "category": "奶粉", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["美素佳儿"], "excluded_materials": []}`

相关商品数量：289；接受变体：{}。


- 样例 SIM0000003：爱他美 4段 800g 奶粉 1包装 学习款0000003 [模拟] / 爱他美 / ¥126.81 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 800, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000003", "synthetic": true}
- 样例 SIM0000013：爱他美 3段 700g 奶粉 1包装 学习款0000013 [模拟] / 爱他美 / ¥150.48 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 700, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000013", "synthetic": true}
- 样例 SIM0000019：飞鹤 4段 900g 奶粉 1包装 学习款0000019 [模拟] / 飞鹤 / ¥135.53 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 900, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000019", "synthetic": true}

## MC044 · 否定边界 · 买奶瓶，50到200元之间，不要贝亲品牌

`{"status": "ready", "category": "奶瓶", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["贝亲"], "excluded_materials": []}`

相关商品数量：1349；接受变体：{}。


- 样例 SIM0004002：飞利浦新安怡 PPSU 300ml 透明 奶瓶 2包装 学习款0004002 [模拟] / 飞利浦新安怡 / ¥184.2 / {"material": "PPSU", "capacity_ml": 300, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004002", "synthetic": true}
- 样例 SIM0004003：飞利浦新安怡 PP 180ml 粉色 奶瓶 2包装 学习款0004003 [模拟] / 飞利浦新安怡 / ¥166.91 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "粉色", "pack_count": 2, "model": "学习款0004003", "synthetic": true}
- 样例 SIM0004004：布朗博士 玻璃 300ml 透明 奶瓶 1包装 学习款0004004 [模拟] / 布朗博士 / ¥178.2 / {"material": "玻璃", "capacity_ml": 300, "neck_type": "宽口径", "color": "透明", "pack_count": 1, "model": "学习款0004004", "synthetic": true}

## MC045 · 否定边界 · 买纸尿裤，50到200元之间，不要帮宝适品牌

`{"status": "ready", "category": "纸尿裤", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["帮宝适"], "excluded_materials": []}`

相关商品数量：1427；接受变体：{}。


- 样例 SIM0008808：大王 S 32片/包 纸尿裤 2包装 学习款0008808 [模拟] / 大王 / ¥109.25 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 32, "pack_count": 2, "model": "学习款0008808", "synthetic": true}
- 样例 SIM0008810：尤妮佳 S 80片/包 纸尿裤 1包装 学习款0008810 [模拟] / 尤妮佳 / ¥148.97 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 80, "pack_count": 1, "model": "学习款0008810", "synthetic": true}
- 样例 SIM0008811：尤妮佳 L 48片/包 纸尿裤 1包装 学习款0008811 [模拟] / 尤妮佳 / ¥81.16 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 48, "pack_count": 1, "model": "学习款0008811", "synthetic": true}

## MC046 · 否定边界 · 买拉拉裤，50到200元之间，不要帮宝适品牌

`{"status": "ready", "category": "拉拉裤", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["帮宝适"], "excluded_materials": []}`

相关商品数量：801；接受变体：{}。


- 样例 SIM0011802：花王 L 60片/包 拉拉裤 1包装 学习款0011802 [模拟] / 花王 / ¥87.9 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011802", "synthetic": true}
- 样例 SIM0011803：大王 XL 60片/包 拉拉裤 1包装 学习款0011803 [模拟] / 大王 / ¥177.12 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011803", "synthetic": true}
- 样例 SIM0011808：大王 XL 36片/包 拉拉裤 2包装 学习款0011808 [模拟] / 大王 / ¥184.64 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 36, "pack_count": 2, "model": "学习款0011808", "synthetic": true}

## MC047 · 否定边界 · 买婴儿湿巾，50到200元之间，不要贝亲品牌

`{"status": "ready", "category": "婴儿湿巾", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["贝亲"], "excluded_materials": []}`

相关商品数量：658；接受变体：{}。


- 样例 SIM0013602：好奇 无纺布 80抽/包 便携装 婴儿湿巾 6包装 学习款0013602 [模拟] / 好奇 / ¥124.9 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013602", "synthetic": true}
- 样例 SIM0013604：babycare 棉柔无纺布 20抽/包 翻盖装 婴儿湿巾 12包装 学习款0013604 [模拟] / babycare / ¥63.17 / {"sheets_per_pack": 20, "material": "棉柔无纺布", "package_type": "翻盖装", "pack_count": 12, "model": "学习款0013604", "synthetic": true}
- 样例 SIM0013607：好奇 无纺布 80抽/包 便携装 婴儿湿巾 12包装 学习款0013607 [模拟] / 好奇 / ¥164.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 12, "model": "学习款0013607", "synthetic": true}

## MC048 · 否定边界 · 买儿童餐具，50到200元之间，不要贝亲品牌

`{"status": "ready", "category": "儿童餐具", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["贝亲"], "excluded_materials": []}`

相关商品数量：676；接受变体：{}。


- 样例 SIM0016205：babycare PP 3件套 粉色 儿童餐具 1包装 学习款0016205 [模拟] / babycare / ¥102.25 / {"material": "PP", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016205", "synthetic": true}
- 样例 SIM0016207：NUK 304不锈钢 3件套 米白 儿童餐具 1包装 学习款0016207 [模拟] / NUK / ¥82.02 / {"material": "304不锈钢", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016207", "synthetic": true}
- 样例 SIM0016213：NUK 304不锈钢 5件套 浅蓝 儿童餐具 1包装 学习款0016213 [模拟] / NUK / ¥90.11 / {"material": "304不锈钢", "set_pieces": 5, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016213", "synthetic": true}

## MC049 · 否定边界 · 买辅食奶锅，50到200元之间，不要爱仕达品牌

`{"status": "ready", "category": "辅食奶锅", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["爱仕达"], "excluded_materials": []}`

相关商品数量：692；接受变体：{}。


- 样例 SIM0017604：九阳 304不锈钢 14cm 辅食奶锅 1包装 学习款0017604 [模拟] / 九阳 / ¥187.46 / {"material": "304不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017604", "synthetic": true}
- 样例 SIM0017605：九阳 316L不锈钢 16cm 辅食奶锅 1包装 学习款0017605 [模拟] / 九阳 / ¥112.46 / {"material": "316L不锈钢", "coating": false, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017605", "synthetic": true}
- 样例 SIM0017606：九阳 铝合金 18cm 辅食奶锅 1包装 学习款0017606 [模拟] / 九阳 / ¥83.09 / {"material": "铝合金", "coating": true, "size": "18cm", "lid_included": true, "pack_count": 1, "model": "学习款0017606", "synthetic": true}

## MC050 · 否定边界 · 买儿童水杯，50到200元之间，不要贝亲品牌

`{"status": "ready", "category": "儿童水杯", "price_min": 50.0, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": ["贝亲"], "excluded_materials": []}`

相关商品数量：778；接受变体：{}。


- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018804：babycare 316L不锈钢 240ml 浅绿 直饮杯 儿童水杯 1包装 学习款0018804 [模拟] / babycare / ¥139.04 / {"material": "316L不锈钢", "capacity_ml": 240, "cup_type": "直饮杯", "color": "浅绿", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018804", "synthetic": true}
- 样例 SIM0018805：NUK 316L不锈钢 350ml 浅绿 吸管杯 儿童水杯 1包装 学习款0018805 [模拟] / NUK / ¥70.25 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "浅绿", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018805", "synthetic": true}

## MC051 · 否定边界 · 辅食奶锅不要涂层，100元以内

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 100.0, "material": null, "coating": false, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：249；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}
- 样例 SIM0017610：九阳 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017610 [模拟] / 九阳 / ¥72.23 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017610", "synthetic": true}

## MC052 · 否定边界 · 奶瓶不要玻璃材质，200元以内

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": ["玻璃"]}`

相关商品数量：1277；接受变体：{}。


- 样例 SIM0004002：飞利浦新安怡 PPSU 300ml 透明 奶瓶 2包装 学习款0004002 [模拟] / 飞利浦新安怡 / ¥184.2 / {"material": "PPSU", "capacity_ml": 300, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004002", "synthetic": true}
- 样例 SIM0004003：飞利浦新安怡 PP 180ml 粉色 奶瓶 2包装 学习款0004003 [模拟] / 飞利浦新安怡 / ¥166.91 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "粉色", "pack_count": 2, "model": "学习款0004003", "synthetic": true}
- 样例 SIM0004007：飞利浦新安怡 PP 240ml 透明 奶瓶 2包装 学习款0004007 [模拟] / 飞利浦新安怡 / ¥169.22 / {"material": "PP", "capacity_ml": 240, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004007", "synthetic": true}

## MC053 · 否定边界 · 儿童水杯不要PP材质

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": null, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": ["PP"]}`

相关商品数量：804；接受变体：{}。


- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018803：膳魔师 316L不锈钢 300ml 浅蓝 吸管杯 儿童水杯 1包装 学习款0018803 [模拟] / 膳魔师 / ¥38.07 / {"material": "316L不锈钢", "capacity_ml": 300, "cup_type": "吸管杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018803", "synthetic": true}
- 样例 SIM0018804：babycare 316L不锈钢 240ml 浅绿 直饮杯 儿童水杯 1包装 学习款0018804 [模拟] / babycare / ¥139.04 / {"material": "316L不锈钢", "capacity_ml": 240, "cup_type": "直饮杯", "color": "浅绿", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018804", "synthetic": true}

## MC054 · 否定边界 · 儿童餐具要不锈钢，不要塑料

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": null, "material": "不锈钢", "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": ["塑料"]}`

相关商品数量：494；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016206：贝亲 304不锈钢 2件套 粉色 儿童餐具 1包装 学习款0016206 [模拟] / 贝亲 / ¥78.66 / {"material": "304不锈钢", "set_pieces": 2, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016206", "synthetic": true}
- 样例 SIM0016207：NUK 304不锈钢 3件套 米白 儿童餐具 1包装 学习款0016207 [模拟] / NUK / ¥82.02 / {"material": "304不锈钢", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016207", "synthetic": true}

## MC055 · 否定边界 · 奶瓶刷价格最低16.92元，最高也为16.92元

`{"status": "ready", "category": "奶瓶刷", "price_min": 16.92, "price_max": 16.92, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1；接受变体：{}。
精确价格边界，包含等号。

- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}

## MC056 · 口语场景 · 想买奶瓶清洁剂，最多花200元

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2200；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006602：babycare 800ml 瓶装 奶瓶清洗剂 2包装 学习款0006602 [模拟] / babycare / ¥71.56 / {"volume_ml": 800, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006602", "synthetic": true}
- 样例 SIM0006603：babycare 600ml 瓶装 奶瓶清洗剂 1包装 学习款0006603 [模拟] / babycare / ¥19.45 / {"volume_ml": 600, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006603", "synthetic": true}

## MC057 · 口语场景 · 想买刷洗奶瓶的刷子，最多花200元

`{"status": "ready", "category": "奶瓶刷", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0015001：NUK 海绵 奶瓶刷 1包装 学习款0015001 [模拟] / NUK / ¥16.92 / {"brush_material": "海绵", "handle_type": "旋转柄", "includes_nipple_brush": false, "pack_count": 1, "model": "学习款0015001", "synthetic": true}
- 样例 SIM0015002：贝亲 尼龙 奶瓶刷 2包装 学习款0015002 [模拟] / 贝亲 / ¥29.23 / {"brush_material": "尼龙", "handle_type": "旋转柄", "includes_nipple_brush": true, "pack_count": 2, "model": "学习款0015002", "synthetic": true}
- 样例 SIM0015003：NUK 尼龙 奶瓶刷 2包装 学习款0015003 [模拟] / NUK / ¥23.43 / {"brush_material": "尼龙", "handle_type": "直柄", "includes_nipple_brush": false, "pack_count": 2, "model": "学习款0015003", "synthetic": true}

## MC058 · 口语场景 · 想买配方乳粉，最多花200元

`{"status": "ready", "category": "奶粉", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：346；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0000003：爱他美 4段 800g 奶粉 1包装 学习款0000003 [模拟] / 爱他美 / ¥126.81 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 800, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000003", "synthetic": true}
- 样例 SIM0000013：爱他美 3段 700g 奶粉 1包装 学习款0000013 [模拟] / 爱他美 / ¥150.48 / {"stage": 3, "age_range": "12–36个月", "net_weight_g": 700, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000013", "synthetic": true}
- 样例 SIM0000019：飞鹤 4段 900g 奶粉 1包装 学习款0000019 [模拟] / 飞鹤 / ¥135.53 / {"stage": 4, "age_range": "36个月以上", "net_weight_g": 900, "pack_count": 1, "milk_source": "牛乳", "model": "学习款0000019", "synthetic": true}

## MC059 · 口语场景 · 想买喂奶瓶，最多花200元

`{"status": "ready", "category": "奶瓶", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1948；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0004002：飞利浦新安怡 PPSU 300ml 透明 奶瓶 2包装 学习款0004002 [模拟] / 飞利浦新安怡 / ¥184.2 / {"material": "PPSU", "capacity_ml": 300, "neck_type": "标准口径", "color": "透明", "pack_count": 2, "model": "学习款0004002", "synthetic": true}
- 样例 SIM0004003：飞利浦新安怡 PP 180ml 粉色 奶瓶 2包装 学习款0004003 [模拟] / 飞利浦新安怡 / ¥166.91 / {"material": "PP", "capacity_ml": 180, "neck_type": "宽口径", "color": "粉色", "pack_count": 2, "model": "学习款0004003", "synthetic": true}
- 样例 SIM0004004：布朗博士 玻璃 300ml 透明 奶瓶 1包装 学习款0004004 [模拟] / 布朗博士 / ¥178.2 / {"material": "玻璃", "capacity_ml": 300, "neck_type": "宽口径", "color": "透明", "pack_count": 1, "model": "学习款0004004", "synthetic": true}

## MC060 · 口语场景 · 想买尿不湿，最多花200元

`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1913；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0008807：帮宝适 NB 80片/包 纸尿裤 2包装 学习款0008807 [模拟] / 帮宝适 / ¥198.02 / {"size": "NB", "weight_range_kg": "0–5", "pieces_per_pack": 80, "pack_count": 2, "model": "学习款0008807", "synthetic": true}
- 样例 SIM0008808：大王 S 32片/包 纸尿裤 2包装 学习款0008808 [模拟] / 大王 / ¥109.25 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 32, "pack_count": 2, "model": "学习款0008808", "synthetic": true}
- 样例 SIM0008810：尤妮佳 S 80片/包 纸尿裤 1包装 学习款0008810 [模拟] / 尤妮佳 / ¥148.97 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 80, "pack_count": 1, "model": "学习款0008810", "synthetic": true}

## MC061 · 口语场景 · 想买成长裤，最多花200元

`{"status": "ready", "category": "拉拉裤", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1071；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0011801：帮宝适 XXL 24片/包 拉拉裤 1包装 学习款0011801 [模拟] / 帮宝适 / ¥146.47 / {"size": "XXL", "weight_range_kg": "15以上", "pieces_per_pack": 24, "pack_count": 1, "model": "学习款0011801", "synthetic": true}
- 样例 SIM0011802：花王 L 60片/包 拉拉裤 1包装 学习款0011802 [模拟] / 花王 / ¥87.9 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011802", "synthetic": true}
- 样例 SIM0011803：大王 XL 60片/包 拉拉裤 1包装 学习款0011803 [模拟] / 大王 / ¥177.12 / {"size": "XL", "weight_range_kg": "12–17", "pieces_per_pack": 60, "pack_count": 1, "model": "学习款0011803", "synthetic": true}

## MC062 · 口语场景 · 想买宝宝湿巾，最多花200元

`{"status": "ready", "category": "婴儿湿巾", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1241；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0013601：贝亲 无纺布 80抽/包 便携装 婴儿湿巾 10包装 学习款0013601 [模拟] / 贝亲 / ¥103.96 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 10, "model": "学习款0013601", "synthetic": true}
- 样例 SIM0013602：好奇 无纺布 80抽/包 便携装 婴儿湿巾 6包装 学习款0013602 [模拟] / 好奇 / ¥124.9 / {"sheets_per_pack": 80, "material": "无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013602", "synthetic": true}
- 样例 SIM0013603：贝亲 棉柔无纺布 60抽/包 便携装 婴儿湿巾 6包装 学习款0013603 [模拟] / 贝亲 / ¥40.99 / {"sheets_per_pack": 60, "material": "棉柔无纺布", "package_type": "便携装", "pack_count": 6, "model": "学习款0013603", "synthetic": true}

## MC063 · 口语场景 · 想买宝宝吃饭用的餐具，最多花200元

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1400；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016202：NUK PP 3件套 米白 儿童餐具 1包装 学习款0016202 [模拟] / NUK / ¥32.64 / {"material": "PP", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016202", "synthetic": true}
- 样例 SIM0016203：贝亲 PP 3件套 浅蓝 儿童餐具 1包装 学习款0016203 [模拟] / 贝亲 / ¥72.98 / {"material": "PP", "set_pieces": 3, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016203", "synthetic": true}

## MC064 · 口语场景 · 想买给宝宝做辅食的锅，最多花200元

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1054；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017602：爱仕达 铝合金 16cm 辅食奶锅 1包装 学习款0017602 [模拟] / 爱仕达 / ¥49.44 / {"material": "铝合金", "coating": true, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017602", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}

## MC065 · 口语场景 · 想买宝宝喝水用的杯子，最多花200元

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。
隐含用途措辞不做scenario字符串精确评分；不允许增加未表达的硬约束。

- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018803：膳魔师 316L不锈钢 300ml 浅蓝 吸管杯 儿童水杯 1包装 学习款0018803 [模拟] / 膳魔师 / ¥38.07 / {"material": "316L不锈钢", "capacity_ml": 300, "cup_type": "吸管杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018803", "synthetic": true}

## MC066 · 口语场景 · 给娃煮辅食用的小锅，别超过一百块

`{"status": "ready", "category": "辅食奶锅", "price_min": null, "price_max": 100.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：387；接受变体：{}。


- 样例 SIM0017601：爱仕达 304不锈钢 18cm 辅食奶锅 1包装 学习款0017601 [模拟] / 爱仕达 / ¥95.33 / {"material": "304不锈钢", "coating": false, "size": "18cm", "lid_included": false, "pack_count": 1, "model": "学习款0017601", "synthetic": true}
- 样例 SIM0017602：爱仕达 铝合金 16cm 辅食奶锅 1包装 学习款0017602 [模拟] / 爱仕达 / ¥49.44 / {"material": "铝合金", "coating": true, "size": "16cm", "lid_included": true, "pack_count": 1, "model": "学习款0017602", "synthetic": true}
- 样例 SIM0017603：爱仕达 316L不锈钢 14cm 辅食奶锅 1包装 学习款0017603 [模拟] / 爱仕达 / ¥45.19 / {"material": "316L不锈钢", "coating": false, "size": "14cm", "lid_included": true, "pack_count": 1, "model": "学习款0017603", "synthetic": true}

## MC067 · 口语场景 · 洗奶瓶用的清洁剂，两百以内就行

`{"status": "ready", "category": "奶瓶清洗剂", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：2200；接受变体：{}。


- 样例 SIM0006601：贝亲 800ml 补充装 奶瓶清洗剂 1包装 学习款0006601 [模拟] / 贝亲 / ¥34.86 / {"volume_ml": 800, "package_type": "补充装", "scent": "无香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006601", "synthetic": true}
- 样例 SIM0006602：babycare 800ml 瓶装 奶瓶清洗剂 2包装 学习款0006602 [模拟] / babycare / ¥71.56 / {"volume_ml": 800, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 2, "model": "学习款0006602", "synthetic": true}
- 样例 SIM0006603：babycare 600ml 瓶装 奶瓶清洗剂 1包装 学习款0006603 [模拟] / babycare / ¥19.45 / {"volume_ml": 600, "package_type": "瓶装", "scent": "淡香型", "application": "奶瓶及餐具", "pack_count": 1, "model": "学习款0006603", "synthetic": true}

## MC068 · 口语场景 · 尿不湿有没有便宜些的，最多一百五

`{"status": "ready", "category": "纸尿裤", "price_min": null, "price_max": 150.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1496；接受变体：{}。


- 样例 SIM0008808：大王 S 32片/包 纸尿裤 2包装 学习款0008808 [模拟] / 大王 / ¥109.25 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 32, "pack_count": 2, "model": "学习款0008808", "synthetic": true}
- 样例 SIM0008810：尤妮佳 S 80片/包 纸尿裤 1包装 学习款0008810 [模拟] / 尤妮佳 / ¥148.97 / {"size": "S", "weight_range_kg": "4–8", "pieces_per_pack": 80, "pack_count": 1, "model": "学习款0008810", "synthetic": true}
- 样例 SIM0008811：尤妮佳 L 48片/包 纸尿裤 1包装 学习款0008811 [模拟] / 尤妮佳 / ¥81.16 / {"size": "L", "weight_range_kg": "9–14", "pieces_per_pack": 48, "pack_count": 1, "model": "学习款0008811", "synthetic": true}

## MC069 · 口语场景 · 给小朋友吃饭用的碗勺餐具，200块以内

`{"status": "ready", "category": "儿童餐具", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1400；接受变体：{}。


- 样例 SIM0016201：贝亲 304不锈钢 3件套 粉色 儿童餐具 1包装 学习款0016201 [模拟] / 贝亲 / ¥109.0 / {"material": "304不锈钢", "set_pieces": 3, "color": "粉色", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016201", "synthetic": true}
- 样例 SIM0016202：NUK PP 3件套 米白 儿童餐具 1包装 学习款0016202 [模拟] / NUK / ¥32.64 / {"material": "PP", "set_pieces": 3, "color": "米白", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016202", "synthetic": true}
- 样例 SIM0016203：贝亲 PP 3件套 浅蓝 儿童餐具 1包装 学习款0016203 [模拟] / 贝亲 / ¥72.98 / {"material": "PP", "set_pieces": 3, "color": "浅蓝", "age_range": "6个月以上", "pack_count": 1, "model": "学习款0016203", "synthetic": true}

## MC070 · 口语场景 · 宝宝喝水的水杯，200元以内

`{"status": "ready", "category": "儿童水杯", "price_min": null, "price_max": 200.0, "material": null, "coating": null, "brands": [], "excluded_brands": [], "excluded_materials": []}`

相关商品数量：1200；接受变体：{}。


- 样例 SIM0018801：贝亲 PP 300ml 米白 吸管杯 儿童水杯 1包装 学习款0018801 [模拟] / 贝亲 / ¥158.06 / {"material": "PP", "capacity_ml": 300, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018801", "synthetic": true}
- 样例 SIM0018802：膳魔师 316L不锈钢 350ml 米白 吸管杯 儿童水杯 1包装 学习款0018802 [模拟] / 膳魔师 / ¥125.22 / {"material": "316L不锈钢", "capacity_ml": 350, "cup_type": "吸管杯", "color": "米白", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018802", "synthetic": true}
- 样例 SIM0018803：膳魔师 316L不锈钢 300ml 浅蓝 吸管杯 儿童水杯 1包装 学习款0018803 [模拟] / 膳魔师 / ¥38.07 / {"material": "316L不锈钢", "capacity_ml": 300, "cup_type": "吸管杯", "color": "浅蓝", "age_range": "12个月以上", "pack_count": 1, "model": "学习款0018803", "synthetic": true}

## MC071 · 追问 · 想买点东西

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC072 · 追问 · 推荐些宝宝用品

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC073 · 追问 · 给我推荐商品

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC074 · 追问 · 我想购物

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC075 · 追问 · 奶瓶和纸尿裤一起推荐

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC076 · 追问 · 奶粉或者拉拉裤都行

`{"status": "clarify", "category": null}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC077 · 追问 · 奶瓶价格要大于200元，同时小于100元

`{"status": "clarify", "category": "奶瓶"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC078 · 追问 · 辅食奶锅既要无涂层又必须有涂层

`{"status": "clarify", "category": "辅食奶锅"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC079 · 追问 · 奶瓶要贝亲品牌，但是不要贝亲

`{"status": "clarify", "category": "奶瓶"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC080 · 追问 · 儿童水杯材质要PP，但又不能是PP

`{"status": "clarify", "category": "儿童水杯"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC081 · 追问 · 奶瓶容量必须240毫升

`{"status": "clarify", "category": "奶瓶"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC082 · 追问 · 奶瓶刷刷头必须是硅胶

`{"status": "clarify", "category": "奶瓶刷"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC083 · 追问 · 奶粉必须适合3个月宝宝

`{"status": "clarify", "category": "奶粉"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC084 · 追问 · 纸尿裤必须是M码

`{"status": "clarify", "category": "纸尿裤"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC085 · 追问 · 拉拉裤必须适合15公斤宝宝

`{"status": "clarify", "category": "拉拉裤"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC086 · 追问 · 婴儿湿巾必须每包80抽

`{"status": "clarify", "category": "婴儿湿巾"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC087 · 追问 · 儿童餐具必须是三件套

`{"status": "clarify", "category": "儿童餐具"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC088 · 追问 · 辅食奶锅必须是18厘米

`{"status": "clarify", "category": "辅食奶锅"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC089 · 追问 · 儿童水杯必须500毫升

`{"status": "clarify", "category": "儿童水杯"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC090 · 追问 · 奶瓶清洗剂必须无香型

`{"status": "clarify", "category": "奶瓶清洗剂"}`

相关商品数量：0；接受变体：{}。
不支持规格或矛盾时必须追问；不精确评分不可表示的冲突字段。


## MC091 · 范围外 · 帮我写一首诗

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC092 · 范围外 · 今天伦敦天气怎么样

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC093 · 范围外 · 计算123乘456

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC094 · 范围外 · 给我讲个笑话

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC095 · 范围外 · 写一段Python排序代码

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC096 · 范围外 · 推荐一款笔记本电脑

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC097 · 范围外 · 我想买手机

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC098 · 范围外 · 帮我买汽车轮胎

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC099 · 范围外 · 推荐成人跑鞋

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。



## MC100 · 范围外 · 买一张办公桌

`{"status": "out_of_scope", "category": null}`

相关商品数量：0；接受变体：{}。


