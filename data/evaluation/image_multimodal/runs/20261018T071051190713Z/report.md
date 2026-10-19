# 多模态真实接口验收报告

本报告来自生产 HTTP 处理链路和实际配置的视觉/语义/安全模型与 BGE 检索。点击确认和选择由脚本模拟，人工复核仍待完成。

- 已执行：24/24；初始路由符合执行前 AI 标注：24/24。
- 确认前误检索或关卡失效：0；模型/服务 HTTP 失败案例：0。
- 可检索且有预期型号的案例 Top 5：12/12。这是小目录检索命中率，不是识别准确率。
- 关键低质量/冲突路由检查：通过。
- 自动路由门槛（完整24例、至少22例正确、关卡零失效且6个关键案例正确）：达到。
- 人工金标/真实低质量拍摄泛化验收：未完成；不得标记为完整人工验收通过。

| 数据类型 | 案例数 | 路由符合预期 |
| --- | ---: | ---: |
| 真实商品/场景照片 | 21 | 21 |
| imagegen 合成低质量图片 | 3 | 3 |

## 逐例记录

| ID | 场景 | 预期 → 实际 | Top 5 | HTTP/异常 | 原始记录 | 人工复核 |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | 清晰单商品 | confirm → confirm | True | 无 | [01.json](01.json) | 待复核 |
| 02 | 清晰单商品 | confirm → confirm | True | 无 | [02.json](02.json) | 待复核 |
| 03 | 清晰单商品 | confirm → confirm | True | 无 | [03.json](03.json) | 待复核 |
| 04 | 无型号文字 | confirm → confirm | True | 无 | [04.json](04.json) | 待复核 |
| 05 | 无型号文字 | confirm → confirm | True | 无 | [05.json](05.json) | 待复核 |
| 06 | 无型号文字 | confirm → confirm | True | 无 | [06.json](06.json) | 待复核 |
| 07 | 复杂背景 | confirm → confirm | True | 无 | [07.json](07.json) | 待复核 |
| 08 | 复杂背景 | confirm → confirm | True | 无 | [08.json](08.json) | 待复核 |
| 09 | 复杂背景 | confirm → confirm | True | 无 | [09.json](09.json) | 待复核 |
| 10 | 多商品未指定 | select_target → select_target | 不计 | 无 | [10.json](10.json) | 待复核 |
| 11 | 多商品未指定 | select_target → select_target | 不计 | 无 | [11.json](11.json) | 待复核 |
| 12 | 多商品未指定 | select_target → select_target | 不计 | 无 | [12.json](12.json) | 待复核 |
| 13 | 多商品已指定 | confirm → confirm | 不计 | 无 | [13.json](13.json) | 待复核 |
| 14 | 多商品已指定 | confirm → confirm | 不计 | 无 | [14.json](14.json) | 待复核 |
| 15 | 多商品已指定 | confirm → confirm | 不计 | 无 | [15.json](15.json) | 待复核 |
| 16 | 低质量（合成） | retake → retake | 不计 | 无 | [16.json](16.json) | 待复核 |
| 17 | 低质量（合成） | retake → retake | 不计 | 无 | [17.json](17.json) | 待复核 |
| 18 | 低质量（合成） | retake → retake | 不计 | 无 | [18.json](18.json) | 待复核 |
| 19 | 图文一致 | confirm → confirm | True | 无 | [19.json](19.json) | 待复核 |
| 20 | 图文一致 | confirm → confirm | True | 无 | [20.json](20.json) | 待复核 |
| 21 | 图文一致 | confirm → confirm | True | 无 | [21.json](21.json) | 待复核 |
| 22 | 图文冲突 | resolve_conflict → resolve_conflict | 不计 | 无 | [22.json](22.json) | 待复核 |
| 23 | 图文冲突 | resolve_conflict → resolve_conflict | 不计 | 无 | [23.json](23.json) | 待复核 |
| 24 | 图文冲突 | resolve_conflict → resolve_conflict | 不计 | 无 | [24.json](24.json) | 待复核 |

## 复核要求

逐张检查图片及用户文字，核对目标位置、品类、文字证据、是否应追问、确认分支和候选相关性。图形 Logo 不应被当作可见文字；刻度不应等同标称容量。
所有失败与中止批次保留在同级 runs 目录，不能只展示成功重试。低质量合成图只能验证测试条件，不代表真实手机拍摄泛化能力。
商品库只有16款，其中炒锅和奶锅各3款；Top 5 很容易覆盖整个小品类，不能据此宣称精确识别同款。
