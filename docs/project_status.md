# 项目功能核对（2026-10-11）

依据当前代码、现有验收材料及本次回归核对。本次322项Python测试和23项JavaScript测试全部通过；本次图片验收调用了已配置的视觉API，旧实验结论未重新生成。

| 功能 | 当前状态 | 说明 |
| --- | --- | --- |
| BM25、向量、Hybrid与RRF融合 | 已实现 | 2万条模拟商品，已有真实本地模型验收 |
| 意图理解、受控改写、硬过滤、BGE重排 | 已实现 | 支持规则及LLM；当前硬条件优先 |
| 商品RAG与证据来源 | 已实现 | 资料主要为模拟知识，实际来源覆盖及答案质量仍需扩展 |
| Week 3 Task 1–5 | 已实现 | 七工具、AgentState、六步规划、数量/质量补搜与画像综合排序 |
| 客户端与clarify追问 | 已实现 | 模糊需求先追问，ready才搜索；追问会话仍为内存保存 |
| DeepSeek/千问Plus选择 | 已实现 | 密钥留在本机，无配置不自动换模型 |
| 浏览器语音输入 | 已实现 | 浏览器及其联网识别服务决定可用性，保留文字输入 |
| 图片识别、外观文字候选、用户选择、精确匹配、知识检索 | 已实现并完成实际照片与资料截图验证 | 10款真实奶瓶；相似候选不证明同款，多物体拦截和视觉证据失败按实际记录 |
| 检查点与断点恢复 | 已实现 | SQLite保存任务和子调用；已完成真实本地模型进程中断恢复验收 |
| 注册、登录、账户隔离 | 已实现 | 用户私有聊天、偏好、记忆与任务访问隔离；Cookie会话和CSRF检查 |
| 动态购物记忆 | 已实现 | 后台提取、时间衰减、正负偏好、用户专属向量、确认/删除/暂停；需独立worker |
| 模型配对评估 | 已实现，现有正式实验记录已保存 | 100题、400次逻辑试验完成记录；结论仅适用于冻结题集与模拟目录 |

## 运行条件

- Web服务：在项目目录运行 `.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000`。首页需登录。
- 自动记忆学习：另开终端运行 `.venv/Scripts/python.exe -m tools.memory_worker`；与Web服务使用同一账户数据库。
- 云端理解、规划、记忆提取及视觉识别需要对应配置、网络和API用量。本次回归不等于所有云端服务当前实时可用。
- 模型与索引位于本地被忽略目录；`.env.local`、账户/聊天/记忆数据库、任务检查点和私人照片不上传GitHub。

## 本次验证

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests
node --test tests/account_ui.test.cjs tests/checkpoint_ui.test.cjs tests/voice.test.cjs tests/image.test.cjs
```

Python 322/322，JavaScript 23/23通过。测试覆盖搜索、RAG、规划路由、画像、追问、模型配置、图片接口、任务恢复、账户隔离、动态记忆和客户端行为。仍需持续评估真实用户偏好准确率、人工相关性、真实商品资料覆盖和各浏览器语音服务。

详细说明：[账户](accounts.md)、[动态记忆](dynamic-memory.md)、[检查点恢复](checkpoint_resume.md)、[模型比较](model_comparison.md)、[图片识别](image_recognition.md)。
