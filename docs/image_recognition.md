# 图片识别与精确同款

> 2026-10-18 更新：多模态目标选择、图文冲突确认、16款真实目录和新版验收见 [多模态图片输入说明](image_multimodal.md)。下文保留早期单商品流程和历史10款奶瓶验收记录，不代表当前全部能力或本轮测试结果。

流程：上传包装照片 → DeepSeek视觉提取可见文字 → 人工确认/修改 → 品牌型号规格或GTIN匹配 → 商品ID限定的BGE知识检索与重排。图片不做embedding；型号、条码、规格用于目录匹配，知识文字才进入向量索引。

## 当前状态

已导入用户 Word 清单中的10款 Philips Avent 奶瓶，关联本地照片、官方规格摘要、官方URL和人工外观描述。照片与外观观察不是官方规格证据，界面分别标记来源。价格、条码未知；SCY900/01、SCY903/01的材质尚未完成官方核实，保持未知。SCY940/01为120ml，SCY940/02为125ml，按各自中国官方型号页分别记录，没有合并为同一规格。

支持两条路径：

1. **按型号查同款**：用户确认品牌、型号和必要容量/包装数量后精确匹配，或按已收录条码核对；再检索商品限定的知识。
2. **根据图片描述找真实候选**：识别可见文字和颜色、形状、图案；用户核对后用本地BGE召回真实资料片段，BGE重排，按商品ID聚合最多5项。已确认品牌、型号、规格先做一致性筛选。点击“选择这款查看资料”后标记“用户选定商品”，不证明同款。未入库外观可能仍返回相似商品，分数不作为身份判定。

识别状态新增describable：清晰商品没有可读文字时仍可提供外观描述。multiple/unrelated/unreadable不会进入候选检索；画面物体数大于1时强制要求确认单目标。两只瓶子不推断成两只装。外观中的材质或容量不能作为结构化规格。

真实API验收：10张Word内照片分别测试，实际成功、候选结果、多个商品拦截与失败都保存到 `tmp/week3_image_text_acceptance.json`。资料截图的单商品区域另外做OCR测试，成功精确匹配SCY940/01并返回知识来源，记录在 `tmp/week3_image_ocr_acceptance.json`。本轮10张原始照片：6张完成识别及候选检索，预期型号均在Top 5；3张双瓶照片被multiple拦截；1张视觉输出证据无效，明确失败。此小样本结果不是泛化识别准确率。另有人工核对外观后的候选选择与知识检索记录。这些是实际照片/资料截图，纯照片测试没有借用旁边的型号文字。模型偶尔输出无效证据会明确失败，允许重试或手动核对；不能承诺仅凭外观区分所有容量和包装。

官方图片接口说明：https://api-docs.deepseek.com/guides/vision/

## 运行与配置

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

打开 http://localhost:8000/ 的“用图片找同款”。支持单张JPEG、PNG、WebP，5MB、2000万像素；拒绝损坏、多帧与不支持的文件。后端按实际字节解码并修正EXIF方向，最长边缩至2048，移除元数据后发送。上传不默认存盘；图片内提示词视为数据。云端调用需要联网和API用量，失败不会自动换模型。

可在已有`.env.local`追加，保留文字模型配置：

```dotenv
VISION_LLM_URL=https://api.deepseek.com/chat/completions
VISION_LLM_MODEL=deepseek-flash
# 可不写VISION_LLM_API_KEY，复用现有官方DeepSeek密钥。
# 自定义视觉地址时必须提供独立VISION_LLM_API_KEY，不会转发已有密钥。
```

`GET /agent/image/status`只显示配置与商品数，不显示密钥。`POST /agent/image/recognize`接受multipart单个file字段；返回visible_text、带原文证据的brand/model/barcode/specs及readable/unreadable/multiple/unrelated状态。识别值只是待确认信息，不能代表已确认同款。

`POST /agent/image/match`接受brand、model、barcode、specs、可选question。返回exact/ambiguous/insufficient/not_found/catalog_empty；exact商品的knowledge单独标记success/failed。知识不可用不抹掉已完成的目录匹配，但不提供虚构知识。

## 填写真实商品目录

编辑`data/real_products/catalog.json`，每个SKU一条。以下只是结构示例，不能直接当作真实资料导入：

```json
[
  {
    "product_id": "REAL_your_sku",
    "title": "填写真实商品名称",
    "category": "奶瓶",
    "brand": "填写实际品牌",
    "brand_aliases": ["官方英文品牌名"],
    "model": "填写包装上的实际型号",
    "model_aliases": [],
    "barcode": "",
    "specs": {"capacity_ml": "240", "material": "PPSU"},
    "required_specs": ["capacity_ml", "material"],
    "price": null,
    "documents": [
      {"source_url": "https://实际资料来源", "title": "官方型号说明", "text": "填写已核对的原始商品文字资料。"}
    ]
  }
]
```

specs只支持capacity_ml、size_cm、material、pack_count、net_weight_g、color；值均为字符串。数值规格按ml/cm/g填写，用户输入0.24L、180mm等也会转换。缺失信息留空或省略；价格未知用null，已记录价格也不代表实时售价。required_specs列出确认这个型号/规格必需的字段，每项必须有目录值。同型号不同规格建不同SKU。barcodes需是有效校验位的GTIN-8/12/13/14；条码未知留空。

每条文档必须有来源链接。来源与商品内容需要人工核对，系统校验结构不代表自动验证网页真实性。原始照片可放在忽略目录`data/real_products/photos/`；不要提交个人照片或密钥。

```powershell
.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge --validate-only
.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge
```

索引保存为独立knowledge.sqlite3。只使用你提供的文字，不调用模拟说明生成器。修改目录后必须重建，过期索引停止检索。search_product_knowledge已支持REAL_商品ID；返回原文片段、来源链接、位置和检索/重排分数。

## 同款规则与验收

完整有效且已收录的条码能标识SKU，但用户同时填写的品牌/型号/规格仍需一致。无条码时必须品牌+型号匹配，且required_specs齐全一致。英文别名需明确录入；不对型号做模糊纠错。目录没有某个用户填写的属性时不能宣称该属性一致。多个SKU无法区分时追问，不自行挑选。品牌、型号与单位规范化后精确核对，向量相似度不作为同款依据。

未找到同款时用户可主动搜索相似商品。这个按钮只传递确认的品牌、品类和材质，原来的文字Agent目前仍搜索模拟库；页面明确说明相似结果不是同款。图片价格不当成预算。

真实验收需准备：清晰包装图、同品牌两种规格、多商品图、模糊图、未入库商品图。检查识别、手动纠正、补充规格、精确SKU、知识来源、未找到及网络失败。现有自动测试覆盖图像限制、JSON证据、条码/规格冲突、独立知识索引和API失败。

## 2026-10-10验证记录

- 全项目244项Python测试通过，其中21项图片模块测试；最后的单位/条码校验改动再次通过这21项。
- 前端5项图片交互及6项语音测试通过：识别不自动搜索、网络失败保留输入、主动相似搜索、请求互斥、换图清除旧证据。
- localhost客户端实际上传生成文字卡，DeepSeek返回TESTCO、VISION-CHECK-7341、240ml，页面正确回填；确认后显示真实目录尚未导入。
- 临时测试文档使用实际BAAI/bge-small-zh-v1.5和bge-reranker-base完成独立知识索引检索，来源链接正确返回。此为测试文档，不是真实商品验收，也未填入正式目录。
- 本地证据位于tmp/image_api_probe.json、tmp/image_local_models.json、tmp/image_client_preview.jpg；临时文件不自动提交。
- 待完成：提供真实商品资料、导入约10个SKU、重建知识索引、使用实际商品照片验收同款与不同规格。

## 新增接口和本地操作

`POST /agent/image/candidates`：description、category、brand/model/barcode/specs、image_status；返回相似候选、匹配资料片段、来源和缺失字段。`POST /agent/image/select`：有效真实product_id和可选question，返回user_selected商品与商品范围内知识。沿用账户认证及POST CSRF保护；密钥不发到浏览器，图片不默认存盘。

```powershell
.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge --validate-only
.venv\Scripts\python.exe -m tools.prepare_real_product_knowledge
```

登录 http://localhost:8000/，在“用图片找商品”选单商品照片 → 点击识别 → 检查品牌、外观描述，未知规格留空 → “根据图片描述找真实候选” → 核对候选型号、规格和依据 → “选择这款查看资料”。也可点手动填写，输入“淡蓝色瓶环、矮胖瓶身、蓝粉色不规则图案”，品类填奶瓶来验证候选路径。精确路径可填品牌Philips Avent、型号SCY940/01、容量120、包装数量1，然后点“按型号查同款”。

真实目录与文字索引独立于旧模拟商品库。照片在 `data/real_products/photos/`，索引在同目录knowledge.sqlite3，两者Git忽略。公开商品响应不返回本地照片路径。目录更改后必须重建索引，过期索引明确失败。
