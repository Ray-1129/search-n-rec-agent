# 多模态图片输入与真实商品检索

## 当前流程

在首页“用图片找商品”上传 JPEG、PNG 或 WebP，可补充最多 1500 字需求。图片先独立观察，再用同一个已配置模型比较文字需求与图片目标，不将用户需求注入最初的视觉识别。

1. 质量足够且目标明确：展示外观和可见文字，点击一次“确认并查找候选”。浏览器先提交服务端确认，成功后检索；确认失败不检索。已确认后也可按型号匹配。
2. 多个可搜索商品：展示位置、品类、外观按钮，选择一个目标；文字能唯一定位时直接进入核对。
3. 图文明显冲突或语义无法判断：选择“按图片找商品”“按文字需求搜索”或重新上传。按文字时清除图片身份，按图片时放弃冲突文字要求。
4. 主体无法辨认：提示近拍、补光或重新上传。仅型号文字不清楚不等于主体不可辨认，可继续检索外观相似候选。
5. 修改图片或文字使旧分析失效；修改核对字段需要再次确认。独立手动查询须明确退出图片流程。

无证据的 Logo 品牌推断会被移除，同时保留“未采用字段”观察提示。品牌/系列名称没有数字时不自动作为型号；这是保守规则，真实的纯字母型号可由用户核对后手动填写。刻度不等于标称容量。相似候选及用户选定结果均不能证明图片同款。

## 服务端接口和状态

沿用登录认证、同源 CSRF、输入/输出安全检查以及 5MB、2000万像素的文件限制。上传图片不默认写盘，内部分析保存结构化观察与用户需求。测试图片和公开商品参考图由验收工具显式保存，不代表用户上传的保存策略。

| 接口 | 行为 |
| --- | --- |
| `POST /agent/image/recognize` | multipart `file`，可选 `text`。返回 `analysis_id`、`targets`、`quality`、`extraction`、`intent`、`next_action`。 |
| `POST /agent/image/resolve` | JSON：`analysis_id`、`action`；选择目标带 `target_id`，确认带 `correction`。 |
| `POST /agent/image/exit` | JSON：`{"action":"exit_to_manual"}`，退出图片流程并清除当前分析。 |
| `POST /agent/image/candidates` | 图片流程必须带 `analysis_id`；实际查询以服务端确认字段为准。 |
| `POST /agent/image/match` | 图片流程必须带 `analysis_id`；纯文字分支不能声称图片同款。 |
| `POST /agent/image/select` | 图片流程必须带 `analysis_id`，且商品必须在当前分析最近返回的候选中。 |

`resolve.action` 支持 `select_target`、`use_image`、`use_text`、`confirm`、`invalidate`。`correction` 沿用候选查询字段：`description/category/brand/model/barcode/specs/image_status`。显式文字约束在后端合并，不能通过浏览器丢弃；文字分支不采纳图片身份字段。

状态为 `analyzing → select_target / resolve_conflict / confirm / retake → ready`；编辑输入转为 `invalid`。只有 `ready` 能检索。确认状态存于账户 SQLite 的 `image_analyses` 表，按账户及登录会话散列隔离，30 分钟到期；每个登录会话只保留一个当前分析。替换分析或并发过期写入通过版本条件拒绝。不提供刷新后的流程恢复或跨设备恢复；刷新后可明确退出，再重传。

无分析 ID 的旧接口调用仅在当前会话没有图片流程时作为独立手动查询接受。未确认返回 409，过期返回 410，无归属分析返回 404；视觉或语义服务不可用/输出无效返回 503/502。失败后保留浏览器输入，重试分析会生成新 ID。

## 真实目录与索引

当前共 30 款：原有 10 款奶瓶保留，炒锅与奶锅各扩至 10 款。第二轮增加 14 款官方商品，覆盖 Demeyere Apollo 7 的 26/30/32cm 变体、ZWILLING TWIN Classic 的 14/16/18cm 变体，以及铝、不锈钢、铸铁等材质。原始官方规格、图片 URL、采集日期和文件指纹位于 `data/real_products/expansion_v4/`。

官方来源及采集日期记录在 `data/real_products/catalog.json` 和 `kitchen_sources.json`。小型单柄 saucepan 在本目录归入“奶锅”，不表示厂家宣称其专供婴儿使用。缺失规格留空，价格为 null；不承诺实时在售或实时售价。首批支持奶瓶、炒锅、奶锅及明确同义名称，其他品类返回未覆盖提示。

不锈钢筛选包含官方明确为 18/10 不锈钢的商品，排除碳钢商品。范围、预算、涂层等尚不能结构化核验的硬要求进入澄清，不能默默忽略。按图片分支可由用户明确放弃这些文字要求。

```powershell
.\.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge --validate-only
.\.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge
```

构建版本为 `real-product-evidence-v4`。工具先构建 staging 索引并做商品范围检索，再原子替换；旧索引备份在 `index_backups/`。第一轮 16 款匹配目录及索引保存在本地 `rollback_v3/`，更早的 10 款版本位于 `rollback_v2/`；若需回退，必须同时恢复对应代码、目录和索引，不能只替换 SQLite 文件。

第二轮资料采集及导入命令为 `python -m tools.collect_image_expansion`、`python -m tools.import_image_expansion`，随后执行上述索引构建。已保存的来源不自动覆盖；图片版权仍归原作者，官方照片用于本地研究与来源核对。

## 验证与演示

2026-10-18 第一轮回归：382 项 Python 测试、31 项 JavaScript 测试全部通过；桌面及 390px 移动视口界面回放通过。完整真实 API 批次为 `20261018T071051190713Z`：[逐例验收报告](../data/evaluation/image_multimodal/runs/20261018T071051190713Z/report.md)。24/24 预期路由正确，确认前误检索为 0，模型/服务 HTTP 失败为 0；有预期型号且纳入检索评估的 12 例 Top 5 命中 12/12。这是 16 款小目录的检索结果，不是识别准确率。

初次诊断批次 `20261018T070404304764Z` 保留了 10 例中 4 例失败；修复了无证据字段、模型额外包装字段和规格/品类解析问题。定向复测及最终完整批次均保留，未删除失败记录。完整批次后只补充了上传接口 OpenAPI 中可选 `text` 的文档声明，运行行为未改动，并通过上述完整回归。人工金标与逐例人工复核仍未完成；真实低质量拍摄补充验收仍待开展。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_image*.py'
node --test tests/image.test.cjs
.\.venv\Scripts\python.exe -m tools.check_image_multimodal
# 单独诊断仍保留新批次，不能替代完整测试结果
.\.venv\Scripts\python.exe -m tools.check_image_multimodal --ids 02,07
```

真实验收使用临时账户数据库及生产 HTTP 处理链路，调用已配置的视觉、语义、安全服务与真实 BGE 检索。确认与选择由脚本按固定案例模拟，绝不标记为人工确认。每次运行生成独立目录，保留原始模型返回、HTTP 状态、检索调用记录和文件指纹。

24 个案例位于 `data/evaluation/image_multimodal/cases.json`：八组各三例；21 个真实照片案例、3 个 imagegen 合成低质量案例分别标记。合成图片不是现实拍摄准确率证据；还需用户真实暗光、运动模糊和小主体照片补充泛化验收。案例预期由 AI 在执行前检查，人工复核状态均为 pending；不能把它称为人工金标。

演示依次上传：

| 场景 | 文件与文字 | 预期交互 |
| --- | --- | --- |
| 正常匹配 | `assets/SCY903_01.png`＋“帮我找类似的婴儿喂奶瓶” | 核对、确认、候选、选定资料 |
| 多目标 | `assets/vitality_4.jpg`，文字留空 | 选择左前方奶锅，再确认 |
| 文字定位 | 同图＋“找左前方那个没有盖子的单柄奶锅” | 自动定位后供用户核对 |
| 不清晰 | `assets/blur.png` / `dark.png` / `small.png` | 请求补拍，不能检索 |
| 图文冲突 | `assets/SCY930_01.png`＋“帮我推荐一款不锈钢炒锅” | 选择按文字搜索，确认后只查真实炒锅 |

`tools/check_image_browser.cjs` 是浏览器界面回放测试，使用模拟接口响应，不作为模型能力证明。需可用的 Playwright Node 包及 Edge，并指向独立测试账户数据库的本地服务；截图显式标注回放性质。
