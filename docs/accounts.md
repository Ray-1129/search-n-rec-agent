# 真实用户账户与数据隔离

动态聊天学习已加入，后台处理、衰减和推断管理见[动态记忆说明](dynamic-memory.md)。下文“手动记忆不自动推断”指手动记忆本身；新聊天可以由独立 worker 学习。

客户端现在要求登录。访问首页会进入登录页，首次使用点击“注册新账户”；注册成功后自动进入 Search Agent。右上角可以退出，在“我的账户、偏好与记忆”中管理自己的数据，“我的聊天记录”展示最近100条搜索任务的对话快照。

## 运行

沿用项目已有 Python 环境和启动方式：

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000/`。账户库首次访问时自动建立，无须导入演示账户。部署到 HTTPS 时设置进程环境变量 `AUTH_COOKIE_SECURE=true`；如使用反向代理，确保代理与应用同源，并正确配置可信代理和 HTTPS。

`ACCOUNT_DB_PATH` 可以指定账户库位置，默认是 `data/accounts/accounts.sqlite3`。这些配置读取进程环境变量；仅写入 `.env.local` 不会自动生效。不要将账户库提交到版本库。生产环境应通过 HTTPS 提供页面和 API。

## 数据关系与兼容性

- `accounts.id` 是服务端生成的 UUID。用户名去除首尾空格后长度为3–32个字符，按 `casefold()` 判断唯一性。
- 密码长度为8–128个字符，保留空格，使用 Argon2id 哈希。输入验证错误不会返回原始密码。
- `sessions` 通过账户 ID 关联，保存会话令牌的 SHA-256 摘要、CSRF 校验值和7天有效期。原始会话令牌只通过 HttpOnly、SameSite=Strict Cookie 发给浏览器。
- `profiles`、`memories`、`chats` 通过账户 ID 隔离。偏好与长期记忆会在读取画像时合并，用于现有个性化排序；明确填写的结构化偏好优先。支持从手动记忆中提取现有解析器识别的价格区间、材质和品类，其他文字保存并展示，但不自动改变排序。不会把记忆作为模型指令或本次搜索的硬条件。
- 手动记忆通过结构化解析参与画像；系统推断的偏好另有按用户隔离的 SQLite 向量记录。商品向量索引仍是共享的公开商品资料，不包含个人记忆。每个账户最多保存100条手动记忆，每条最多1000个字符。
- 原有 `profiles.json`、`users.csv` 继续用于离线演示/评估。通过认证的 Agent 和召回接口不会使用演示画像，旧演示任务不能被真实账户读取。
- 任务库保持原来的格式，在任务请求中记录真实账户 ID。查询、恢复和追问会校验归属，未授权资源返回404。偏好或记忆变化后，未完成任务的旧检查点会拒绝恢复，需要开始新需求。
- 聊天记录和任务持久化；用于继续追问的临时会话仍有30分钟有效期，服务重启后不能继续旧追问，但可以查看已保存的记录。

本次新增独立账户库，不修改或重新归属现有演示数据。升级前可使用 SQLite Backup API 对已有任务库做一致性备份；账户库创建后也应纳入定期备份。不要在运行时只复制 SQLite 主文件而遗漏可能存在的日志文件。

## API

| 方法与路径 | 功能 |
| --- | --- |
| `GET /auth/csrf` | 初始化注册/登录的 CSRF 校验值 |
| `POST /auth/register` | 接收 `username`、`password`、`password_confirm`，创建账户并登录 |
| `POST /auth/login` | 接收 `username`、`password`，建立新会话 |
| `POST /auth/logout` | 撤销当前会话 |
| `GET /auth/me` | 返回当前账户 ID、用户名和 CSRF 校验值 |
| `GET /account/profile` | 读取当前账户的结构化偏好 |
| `PUT /account/profile` | 保存 `preferred_price`、`preferred_material`、`recent_categories` |
| `GET /account/memories` | 列出当前账户的长期记忆 |
| `POST /account/memories` | 接收 `content`，添加手动记忆 |
| `DELETE /account/memories/{id}` | 删除自己的记忆 |
| `GET /account/chats` | 查看最近100条自己的对话快照 |

认证接口返回 `user` 和 `csrf_token`，不会返回密码哈希或原始服务端会话令牌。API 客户端需保留 Cookie，并在上述修改接口、`/agent/*` 的 POST 接口及 `/recall` 中携带 `X-CSRF-Token`。没有登录返回401，CSRF 校验失败返回403。注册重复用户名返回409；用户名每15分钟最多10次登录尝试，同一来源地址最多50次，超限返回429。成功登录清除该用户名的失败计数。

HTTP 层保留旧搜索请求的 `user_id` 字段以兼容已有请求，但总是覆盖为当前登录账户，客户端无法选择其他用户。基础商品查询、检索比较和离线评估仍可使用公开商品资料；它们不能访问账户私有数据。

客户端按账户 ID 保存任务编号，退出时清理任务缓存、取消请求并卸载页面。跨标签页登录变化会让旧页面退出；请求前后都会验证当前账户，避免旧响应出现在另一个账户页面。

## 验证

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-test.txt
.venv/Scripts/python.exe -m unittest discover -s tests -p test_accounts.py -v
node --test tests/account_ui.test.cjs tests/checkpoint_ui.test.cjs tests/image.test.cjs tests/voice.test.cjs
```

账户测试使用临时数据库，覆盖注册登录、密码哈希、持久化、会话过期、退出、CSRF、失败限流、演示数据隔离、跨账户任务/追问/记忆访问以及同一查询的不同个性化排序。客户端测试覆盖账户缓存绑定、跨标签页变化、取消请求和退出清理。
