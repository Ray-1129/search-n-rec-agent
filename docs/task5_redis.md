# Task 5：Redis 商品召回缓存

缓存位于共用的 BM25、vector、hybrid 函数，覆盖 `/search` 和 Agent 的商品召回工具。
缓存的是原始候选列表；理解、规划、安全检查、预算过滤、画像重排及最终回答仍每次执行。
原有进程内索引缓存继续保留；Redis 减少重复检索，不保证 Agent 总耗时同比下降。

## 启动（PowerShell）

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
docker compose -f compose.redis.yml up -d
$env:SEARCH_CACHE_ENABLED = 'true'
$env:REDIS_URL = 'redis://127.0.0.1:6379/0'
$env:SEARCH_CACHE_TTL_SECONDS = '300'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Docker Compose 需要预先安装并启动 Docker；也可配置已有 Redis 的 URL。
开发容器仅监听本机，限制 128 MB，使用 allkeys-lru，关闭持久化。缓存数据可丢弃。
上述配置只读取进程环境变量，复制到 `.env.local` 不会自动生效。
默认关闭缓存；关闭后重启服务即可恢复原始检索路径。

## 行为与版本

- 校验输入及加载引擎后才访问缓存；首次启动仍需加载模型与验证索引。
- 键为 `search-cache:v1:<method>:<sha256>`，包含 strip 后查询、top_k、检索版本和实际引擎快照。
- 向量键包含索引元数据（模型修订、查询指令、商品指纹等）；混合键额外包含 RRF 常量和候选深度。
- 默认 TTL 300 秒，合法空结果 30 秒；不缓存失败。JSON 结构损坏按未命中处理。
- Redis 连接/读写超时各 200 毫秒，不自动重试。失败后当前进程跳过 Redis 5 秒，再尝试恢复。
- 命中后仍走工具授权后的输出投影、过滤及个性化流程。缓存不保存身份、会话或最终回复。
- 商品更新后按原流程重建向量索引并重启服务；不支持热更新。检索算法变化需提升 `RETRIEVAL_VERSION`。
- `/metrics` 保持鉴权，新增 `search_cache`，按方法输出 hit、miss、skipped、errors、writes，范围为当前进程。
- 不加入分布式锁；并发首次未命中允许重复计算。本功能不改变应用原有单进程部署约束。

## 测试与真实验收

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_search_cache.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -m tools.check_search_cache
```

真实验收要求 Redis 可连接且本地 BGE 模型、商品向量索引已准备好。
脚本使用随机独立前缀和 1 秒 TTL，不执行 FLUSHDB/FLUSHALL，不停止共享服务。
先预热引擎，再比较无缓存、未命中和命中耗时，检查过期重算；通过无法连接的独立客户端验证降级。
每种方法核对完整结果一致、命中次数和未命中次数。输出 `data/search/redis_acceptance.json`。
脚本不调用付费 LLM；共享 API/Agent 路径及安全边界由离线测试验证。

## 真实验收结果（2026-10-19）

真实验收已通过，原先默认 6379 端口连接超时的报告已由本次结果替换。
本机无 Docker 或 WSL，使用 [Redis Windows 7.4.11 社区便携构建](https://github.com/redis-windows/redis-windows/releases/tag/7.4.11)
在 `127.0.0.1:16379` 启动独立实例；这不是 Docker/Linux 环境验收。
下载包为 `Redis-7.4.11-Windows-x64-msys2.zip`，SHA256 已与发布说明核对：
`EC629971D76756DD040204297F1A92F43848E7A5F4862D39426BEEAFCCA2A2A9`。
实例关闭持久化，128 MB 上限，allkeys-lru；没有安装系统服务或修改默认应用配置。

查询“宝宝辅食奶锅”，top_k=10，预热后每个场景取一次测量：

| 方法 | 无缓存 ms | 未命中 ms | 命中 ms | 过期重算 ms |
|---|---:|---:|---:|---:|
| BM25 | 1.119 | 1.852 | 0.249 | 3.515 |
| vector | 25.116 | 29.660 | 2.730 | 33.076 |
| hybrid | 22.095 | 25.495 | 2.676 | 23.444 |

三种方法完整结果一致，每种正常路径均记录 1 次命中、2 次未命中和 2 次成功写入。
故障路径通过连接不可用端口验证：首次请求约增加 200 ms 连接等待，随后冷却请求跳过 Redis 并正常检索。
报告保存版本、UTC 起止时间、结果一致性、场景检查及指标；数据仅是单次集成验收，不是统计性能基准。

复用当前实例执行：

```powershell
$env:REDIS_URL = 'redis://127.0.0.1:16379/0'
.\.venv\Scripts\python.exe -m tools.check_search_cache
```

便携实例文件保存在 Git 忽略的 `tmp/redis-acceptance/`，不是系统自启服务。
实例退出后，可在项目根目录重启（使用相对配置路径以适配 MSYS2）：

```powershell
$redisRuntime = Join-Path (Get-Location) 'tmp/redis-acceptance/runtime/Redis-7.4.11-Windows-x64-msys2'
Start-Process -FilePath (Join-Path $redisRuntime 'redis-server.exe') -ArgumentList 'acceptance.conf' -WorkingDirectory $redisRuntime -WindowStyle Hidden
```

若需要让应用使用该实例，在启动 uvicorn 的终端同时设置 `SEARCH_CACHE_ENABLED=true` 和上述 `REDIS_URL`。
