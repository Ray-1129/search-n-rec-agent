# Week 3 Task 5：模拟用户记忆与综合排序

2026-10-09实现。画像保存在 `data/user_memory/profiles.json`，由 `get_user_profile(user_id)` 读取；进程重启后仍存在，不从一次查询自动推断或修改长期偏好。已有CSV用户仍可读取，保留原字段，不把budget_target擅自扩展成价格区间。

## 流程与设计

六步计划仍然是理解→画像→搜索→过滤→重排→校验。原始意图执行全部硬条件；画像只影响最多50个合格候选的排序，不用于替换预算、材质或消除澄清。Task 4质量补搜后的重排使用相同画像策略。

有画像时，BGE给整个重排池打分，然后计算综合分，再取Top K：

```text
final = 0.50 × sigmoid(BGE logit)
      + 0.20 × preference
      + 0.15 × CTR
      + 0.15 × CVR
```

权重集中配置在 `ranking/personalization.py::WEIGHTS`。相关性占最大权重，偏好辅助排序，CTR/CVR补充模拟行为信号。sigmoid稳定转换到0–1，不代表校准后的概率，也不证明相关性指标提升。CTR=点击/曝光、CVR=成交/点击，使用目录中0–1的小数比例；缺失、非法或非有限值按0处理并记录missing_metrics，不读取任意外部统计。

偏好分是画像中已设置价格、材质、品类维度的算术平均。价格在区间内得1，区间外按距离线性递减至0（尺度为区间宽度，最低1元）；材质钢号精确匹配，316不等同316L；品类使用规范名称精确匹配。缺少维度不参与平均，全部缺失则偏好0。品类在同一查询里可能相同，不保证区分候选。

无用户ID时跳过画像并保持原BGE排序，不加入CTR/CVR；未知用户明确失败，不套用他人画像。显式功能词资料证据检查与最终目录校验仍在个性化排序后执行。结果保留rerank_score/rerank_rank，并新增final_score/final_rank、ranking_features、preference_features、preference_reasons、ranking_weights。score在个性化模式为综合分。

API、CLI返回user_profile与ranking_history；页面显示模拟画像、四项分值及匹配原因，最终模板答复也说明画像匹配。历史状态JSON通过默认ranking_history兼容，画像采用独立副本。

## 演示

打开 http://localhost:8000 ，选规则模式，查询“100元以内的无涂层不锈钢奶锅”：

- 用户ID留空：原排序。
- `user_001`：偏好50–120元、316/316L、辅食奶锅。
- `user_002`：偏好30–80元、304、辅食奶锅。

再使用user_001查询“80元以内的304不锈钢无涂层奶锅”，所有结果仍必须≤80元且为304无涂层。

```powershell
$env:OMP_NUM_THREADS = "4"
.\.venv\Scripts\python.exe -m tools.check_week3 --planned --user-id user_001 --query "100元以内的无涂层不锈钢奶锅"
```

Task 1–2固定流程及Week 2 API原行为保留。模拟画像读取独立于双塔模型；不新增框架、外部LLM用量或自动画像更新接口。

## 验收

真实本地对比记录：`tmp/week3_memory_acceptance.json`。同一查询无画像第一名为SIM0017873（304，54.15元）；user_001第一名为SIM0018754（316L，98.34元）；user_002第一名为SIM0017970（304，76.24元）。明确304且≤80元的查询仍通过硬条件校验。这些是当前模拟目录的结果，不是线上效果评估。

针对性测试覆盖权重公式、先完整评分再Top K、缺失指标、材质边界、未知用户、输入校验、画像隔离、API字段与旧JSON兼容。完整回归211项通过。
