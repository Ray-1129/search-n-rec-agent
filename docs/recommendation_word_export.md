# 推荐结果下载为 Word

搜索完成且返回商品后，结果区显示“下载推荐清单 Word”。点击后下载当前推荐顺序的前10件商品，不足10件按实际数量；按钮提供生成中和失败重试提示。没有结果、任务未完成或被拒绝时不提供导出。仅支持按钮，未加入对话导出指令。

文档包含需求、UTC生成时间、实际数量、品牌价格对比表，以及逐件商品ID、名称、图片、规格和1—3条推荐理由。价格缺失显示“暂无价格”；模拟商品明确标记。页面和文档使用同一recommendation_reasons，来自已知条件、实际字段及已有偏好匹配；不将材质推断为防漏、消毒或炉具兼容能力。

## 接口与权限

`POST /agent/tasks/{task_id}/recommendations.docx`，携带登录Cookie、X-CSRF-Token及JSON对象`{}`。返回Word附件，Content-Type为`application/vnd.openxmlformats-officedocument.wordprocessingml.document`，禁止浏览器缓存；客户端商品详情、图片地址和路径不作为数据来源。

服务器从已保存任务读取用户归属、完成状态及结果快照，不重新搜索、排序或调用生成模型。新完成任务在保存响应前审核导出文字并绑定内容与安全策略哈希，因此下载不重复调用模型；旧任务没有标记时首次下载补做安全审核，之后复用标记。安全审核不可用或被拒绝时不会返回Word。

文档在内存生成，不写入公开目录，不包含执行日志、内部排序指标或画像详情。最多10件，DOCX最大10 MiB；中间件仅为该Word路由和正确MIME放宽二进制响应大小，其他接口保持原限制。

## 图片

映射文件为`data/product_media/index.json`，以商品ID关联本目录内的已核实图片。当前映射为空，20,000条模拟商品原本没有图片，所以默认导出“暂无商品图片”。不能将别的真实商品照片借给模拟商品。

真实目录REAL_商品可按自身image_source_url读取图片，校验公开HTTPS地址、固定连接IP、验证TLS证书且禁止重定向；连接/读取超时3秒，原图最多3 MiB及2000万像素。转换为最大1000×1000、512 KiB的JPEG，保留比例并移除原始元数据。损坏、缺失、超时或缓存失败降级为缺图，其他文字正常导出。DNS解析时长受系统解析器影响。

图片缓存位于已忽略的`data/product_media_cache/`。图片映射及目录内容仅由服务端维护，下载接口不接受用户图片URL或任意文件路径。参见`data/product_media/README.md`。

## 安装和验收

运行环境新增`python-docx==1.2.0`，安装项目requirements后重启服务并刷新页面。普通Word下载无需安装Microsoft Word或LibreOffice；这些程序仅用于开发阶段的视觉验收。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

新增测试覆盖2/5/10件及截断、顺序、未知价格、图片嵌入、缺图/损坏/超时、路径越界、私网地址、登录与跨用户访问、CSRF、未完成/空任务、内容审核、重复下载及响应大小。页面测试覆盖按钮、下载文件名、错误重试及新需求清理绑定；同时回归推荐、任务恢复与安全检查。

`python -m tools.word_export_smoke`生成三份明确标记的排版验收样例到忽略目录`tmp/recommendation_word_qa/`，图片为测试图，不是真实商品照片。开发者执行文档技能时使用其内置运行时生成样例。本机未安装LibreOffice，首次运行render_docx.py的诊断明确报缺失soffice.exe；随后通过隐藏的Microsoft Word导出PDF，并复用render_docx.py的rasterize流程生成逐页PNG。最终有图2页、缺图4页、长文本3页，共9页逐页检查通过，修正了默认标题装饰线与孤立推荐理由。

本功能不修改Evaluation Dataset或已发布的历史评测结果。

2026-10-19验收：55项Python测试及8项页面脚本测试全部通过；`pip check`无依赖冲突。测试中的安全模型为明确的离线替身；没有以测试数据冒充真实搜索效果或人工审核。图片嵌入使用测试图验收，未对目录中的所有外部图片地址逐一联网验证。
