# 模拟召回训练数据

生成命令：`python -m tools.prepare_retrieval`，默认种子 20260924。CSV 使用 UTF-8 BOM，JSON 列使用标准 CSV 双引号转义。

## users.csv（1000 行）
- user_id：唯一模拟 ID，U0001–U1000。
- preferred_categories：JSON 数组，主、次偏好品类。
- preferred_brands：JSON 数组，品牌偏好。
- budget_target：人民币整件包装预算目标。
- baby_age_months：虚构月龄，当前仅保留、不作为模型输入。
- is_synthetic：True。

## interactions.csv（24000 行）
- user_id、product_id：分别引用上述用户与 data/week1_task2/products.csv。
- event：positive；表示模拟正反馈，不等价于真实购买。
- sequence：每位用户 1–24 的生成顺序，不是真实时间。
- split：前16条 train、中4条 validation、后4条 test。
- is_synthetic：True。

用户-商品对不重复，三份数据按对不重叠；同一用户跨集合出现，属于 warm-user 留出评估。负样本在训练时动态生成，排除训练正例。没有实际用户隐私信息。

training_report.json 为固定种子训练结果及全量候选上的留出测试指标。权重位于 models/retrieval。请结合 docs/retrieval.md 中的模拟数据局限解读。
