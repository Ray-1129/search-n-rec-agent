# 数据说明

20,000 条模拟母婴商品，10 个品类、20 个真实品牌名。并非真实在售 SKU 或实时热卖榜。所有价格、规格组合、销量及评分为模拟。

products.csv 使用 UTF-8 BOM。attributes 为 JSON 字符串。Python 可用 csv.DictReader 配合 encoding='utf-8-sig' 读取，并用 json.loads 解析 attributes。

必需字段：product_id（唯一模拟 ID）、title、category、brand、price（人民币整件销售包装价格）、description、attributes、sales（模拟 30 天成交件数）、ctr（点击/曝光）、cvr（成交/点击）、rating（1–5 分）。CTR 和 CVR 为小数比例，0.082 表示 8.2%。

额外字段：impressions（同窗口曝光）、clicks（同窗口点击）、currency（CNY）、is_synthetic（true）。每次转化简化为购买一件，故 sales <= clicks <= impressions。attributes 含 pack_count、模拟型号及类目专属规格。

品牌和类目参考 https://www.tmall.com/wh/tmall/import/act/mp-pc-2015 和 https://www.tmall.com/wow/jinkou/act/personalcare ，检索日期 2026-09-22。未核实当前热卖排名，未逐条抓取真实 SKU。

生成：在项目根目录运行 node data/week1_task2/generate_products.mjs 。无需第三方依赖，固定种子 20260922；会覆盖本目录 CSV 与校验报告。价格及经营指标是学习用建模假设，不是市场统计估计。模拟型号确保标题唯一，部分规格组合会重复。

生成端校验已通过：20,000 行、ID/标题唯一、字段完整、JSON 属性、指标范围和计数一致性；独立 CSV 文本解析也通过（每行 15 列）。已从磁盘回读确认 20,000 行、商品 ID 唯一、属性 JSON 可解析且 sales <= clicks <= impressions。
