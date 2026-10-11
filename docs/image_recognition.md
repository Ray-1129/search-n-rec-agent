# 图片识别与精确同款

流程：上传包装照片 → DeepSeek视觉提取可见文字 → 人工确认/修改 → 品牌型号规格或GTIN匹配 → 商品ID限定的BGE知识检索与重排。图片不做embedding；型号、条码、规格用于目录匹配，知识文字才进入向量索引。

## 当前状态

接口与页面已实现。已有DeepSeek密钥可复用；视觉模型独立于文字模型选择，默认deepseek-flash。真实API用生成的文字测试卡验证通过：品牌TESTCO、型号VISION-CHECK-7341、容量240ml均识别成功；这不是实际商品照片验收。

真实商品目录目前为空，等待提供约10个商品的照片、品牌、实际型号、完整规格及可核对的资料来源。没有数据时页面明确提示未导入。测试用例中的虚构商品只存在于测试，不是实际商品库。当前尚未完成“真实商品照片 → 同款 → 知识”的端到端验收。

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
