# Agent模型选择：默认模型与千问Plus

客户端新增Agent模型选择，API请求增加可选`llm_model: default|qwen_plus`，默认保持原来的RECALL_LLM配置。GET `/agent/models`仅返回厂商、模型ID、本地配置状态；不返回密钥和调用地址。`configured=true`不代表真实API访问成功。

千问模块为`agent/qwen.py`，注册与选择由`agent/model_registry.py`处理。规划与意图理解共用一个客户端，千问发送`enable_thinking=false`和JSON输出参数，DeepSeek保留原参数。模型只能从服务端注册表选择，浏览器不能提交任意地址或密钥。

千问无密钥时页面标记未配置，用户可选择查看状态，但智能调用会被前后端阻止，API返回503，不自动切换DeepSeek。规则模式不调用任何LLM，模型选择不生效。追问会话绑定模型选择及实际厂商/模型/地址，切换时返回409，需开始新需求。

## 后续启用

在项目根目录已有`.env.local`中**追加或更新**以下三项，保留现有DeepSeek配置，不要提交密钥到GitHub：

```dotenv
QWEN_LLM_URL=https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions
QWEN_LLM_MODEL=qwen-plus
QWEN_LLM_API_KEY=
```

将最后一项填写为自己的百炼API Key。上述地址是北京地域的现有公共域名，官方说明仍可使用；如果账户使用其他地域或业务空间专属域名，应从控制台填写相应的完整`/compatible-mode/v1/chat/completions`地址，密钥和地域必须匹配。

环境变量优先于`.env.local`。修改后刷新页面重新读取配置；如果修改的是进程环境变量，需要重启服务。不要将整个`.env.local`覆盖为示例文件，否则会丢失旧配置。

选择智能理解→千问Plus，先输入“想买点东西”验证真实JSON解析与追问，再补充商品需求。真实调用会产生用量。还没有密钥时，只能验收切换入口、未配置提示、规则模式和受控参数测试；不得宣称千问真实API验收成功。

## 验证

全项目223项测试通过，覆盖独立密钥、缺密钥零网络调用、规划/理解参数适配、同一客户端绑定、模型元信息不含密钥、追问模型锁定及未知模型拒绝；更新DeepSeek密钥保留千问配置。页面脚本语法校验通过。千问真实API测试待用户补充密钥。

参数与地域依据：[百炼OpenAI兼容接口官方说明](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)。
