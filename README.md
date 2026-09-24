# Search & Recommendation Optimization Agent

电商搜索推荐智能 Agent 实习项目。最终目标是实现需求理解、商品召回、过滤、重排和推荐结果生成。

## 当前进度

Week 1 / Task 1：基础工程。已提供 Python 虚拟环境配置说明、固定版本依赖、FastAPI 启动入口、基础目录和健康检查。Week 1 / Task 2 已准备 20,000 条模拟商品数据；已实现需求理解与 Query 改写接口 `POST /query/understand`。BM25、向量搜索、混合检索及 `/search` 接口将在后续任务实现。

## 环境要求

- Python 3.12（本机验证版本为 3.12.7）
- Git
- 首次安装依赖需要联网

## Windows PowerShell 快速启动

首次克隆项目时执行；已有本地项目可直接进入项目目录：

```powershell
git clone https://github.com/Ray-1129/search-n-rec-agent.git
cd search-n-rec-agent
```

创建环境、安装依赖并启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

当前开发目录为 `D:\Agent开发`，已经创建 `.venv`，日常开发只需进入该目录并运行最后一条启动命令。

也可激活环境后使用计划中的启动方式：

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload
```

如果 PowerShell 限制执行激活脚本，使用上面的虚拟环境 Python 完整路径即可，无需修改系统执行策略。

## macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

## 启动验收

启动后访问：

- `http://127.0.0.1:8000/`：返回项目名称、版本和文档路径。
- `http://127.0.0.1:8000/health`：返回 `{"status":"ok"}`。
- `http://127.0.0.1:8000/docs`：查看交互式 API 文档。

PowerShell 检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

终端按 `Ctrl+C` 停止服务。当前健康检查仅确认应用能够响应，不代表后续数据库、模型或检索服务已就绪。

## 目录结构

```text
search-n-rec-agent/
├── main.py              # FastAPI 应用及启动入口
├── requirements.txt     # 已安装依赖的固定版本
├── agent/               # 后续 Agent 状态、规划与工作流
├── tools/               # 后续工具封装
├── retrieval/           # 后续 BM25、向量和混合检索
├── ranking/             # 后续重排
├── rag/                 # 后续商品知识库
├── evaluation/          # 后续检索和 Agent 评测
├── backend/             # 后续 API 路由与中间件
├── database/            # 后续数据库与缓存访问
├── data/                # 后续商品、用户和查询数据
├── tests/               # 后续功能测试
├── .gitignore
├── .gitattributes
└── README.md
```

agent/ 和 backend/ 已实现需求理解及 API 路由，tests/ 包含对应自动化测试；其余业务目录按后续任务逐步实现。原始培养计划 Word 文档保留在仓库根目录。

## Git 与依赖约定

`.venv`、Python 缓存、日志及 `.env` 等本地敏感配置不提交。每台机器根据 `requirements.txt` 重建环境，不要上传虚拟环境或 API 密钥。当前基础应用无需 API 密钥、数据库或外部模型。

Task 1 完成标准：成功安装依赖，通过 `uvicorn main:app` 启动，根路径、健康检查及 API 文档均可访问。

## 需求理解与 Query 改写

使用 `POST /query/understand`，请求体为 `{"query": "贝亲奶瓶，预算100到200元，不要玻璃"}`。当前为无需 API Key 的规则解析版本，支持结构化条件与澄清引导。

实施细节、接口示例和边界见 [需求理解说明](docs/query_understanding.md)。

运行测试：`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`。
