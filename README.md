# KnowledgeMate · 智能知识库助手

基于 RAG（检索增强生成）的自托管知识库问答系统：上传文档，获得**带精确定位引用**的流式回答，并配套多步 Agent、检索调试、质量评估与实验对比工具链。界面采用**粘土拟态（Claymorphism）**粉彩设计系统，支持多模块保活与后台任务状态追踪。

<p align="center">
  <img src="docs/images/chat.png" alt="智能问答" width="820" />
</p>

## ✨ 功能总览

| 模块 | 说明 |
|---|---|
| 💬 智能问答 | SSE 流式回答，支持随时**停止生成**（后端断连即停）；每条引用可追溯到**文件名 / 版本 / Chunk / 页码 / 段落 / 字符偏移**，一键打开原文；多轮对话自动指代改写；无依据时明确拒答；历史对话侧栏常驻开关与桌面拉手 |
| 🤖 智能助手 | 多步 Agent，可调用知识库统计、文档检索等 4 个只读工具，步骤时间线实时展示、**最终回答逐 Token 流式输出**，支持中途中止、会话内历史记录（最近 20 条，按账号隔离）与后台持续运行 |
| 📚 知识库管理 | 多文件上传（PDF / TXT / Markdown / DOCX，兼容 UTF-8 / GB18030）、SQL 层分页与关键字搜索、异步任务状态与失败重试、**零成本版本回滚**、分块预览、统计面板、原文下载 |
| 🔬 检索实验室 | 逐步调试检索参数（默认相似度阈值与主检索链路统一为 `0.35`），展示每个候选的向量相似度、RRF 融合分、Reranker 分数与排名变化 |
| 📊 RAG 评估 | 数据集 / 测试问题 / 相关性标注管理，一键运行评估（逐题短事务持久化，失败状态可追溯），输出 Precision@K、Recall@K、MRR、NDCG 及重排前后对比，支持导入导出与报告下载 |
| 📈 实验分析 | 任意两次评估运行的指标对比图表与趋势曲线，观察 Reranker 对检索质量的影响；切回页面自动静默同步新数据集与最新运行并保留对比选项 |
| 🧭 多模块后台体验 | Vue `KeepAlive` 保活核心工作区，切换模块不中断正在进行的问答、智能助手或评估任务，侧边栏实时展示「后台运行中 / 已完成未读」状态点；退出登录自动中止在途请求并清空本地态 |

<p align="center">
  <img src="docs/images/knowledge-base.png" alt="知识库管理" width="410" />
  <img src="docs/images/analytics.png" alt="实验分析" width="410" />
</p>
<p align="center">
  <img src="docs/images/retrieval-lab.png" alt="检索实验室" width="820" />
</p>

## 🏗️ 技术栈与架构

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 · TypeScript · Vite · Vue Router（`KeepAlive` 工作区 + 粘土拟态设计令牌） |
| 后端 | FastAPI · SQLAlchemy 2 (async) · Pydantic v2 · Alembic · Celery |
| 数据 | PostgreSQL 16 + pgvector（`langchain_postgres` 向量表）· Redis |
| 模型 | 阿里云 DashScope 兼容接口（通义千问对话 / Embedding / Rerank，可配置） |
| 部署 | Docker Compose（api / worker / beat / dispatcher / frontend-nginx / postgres / redis） |

```mermaid
flowchart LR
    U[浏览器] -->|同源 /api| N[Nginx / Vite Proxy]
    N --> A[FastAPI]
    A -->|SSE 流式| U
    A --> PG[(PostgreSQL 16 + pgvector)]
    A --> R[(Redis)]
    A -->|Outbox 表| D[Outbox Dispatcher]
    D -->|投递任务| R
    R -->|Celery Broker| W[Celery Worker]
    W -->|解析 · 切分 · 向量化| M[DashScope LLM / Embedding / Rerank]
    W --> PG
    W -->|保留/清理原始文件| FS[storage/uploads]
```

**几个值得一看的工程细节：**

- **引用精确定位**：结构感知切分器在入库时记录每个 Chunk 的 `section_path`、`paragraph_index`、`char_start/char_end`、`page_number`，回答引用可精确到原始字符区间，并支持按版本回溯原文。
- **事件循环级共享异步客户端**：`app/core/clients.py` 使用 `WeakKeyDictionary` 按事件循环隔离并复用 `AsyncOpenAI`、`httpx.AsyncClient`、`redis.asyncio.Redis` 连接池，应用关闭时统一释放；既消除生产长驻循环重复建连与 TLS 握手开销，又避免 pytest 多事件循环下出现 `Event loop is closed`。
- **流式短事务与断连感知**：SSE 流式问答（`ChatService.ask_stream`）与 RAG 评估（`evaluation_runs.py`）均拆分为短事务释放数据库连接，不在长耗时模型生成或串行检索期间占池；客户端中止或断连后后端即刻停止流式输出，评估中断自动标记 `failed`。
- **零成本版本回滚与 SQL 下推**：版本回滚通过 PostgreSQL `INSERT ... SELECT` 直接复用历史版本的 `content` 与 `embedding` 向量，无需重调 Embedding API；文档列表搜索分页、评估数据集导入的 Chunk 存在性校验全部下推 SQL（消除全量拉取与 N+1 查询），并为 `document_tasks.document_id` 建立索引；混合检索按 `top_k` 适度超采候选后再过滤去重，避免结果不足；`PGVectorStore` 进程内单例复用。
- **Outbox 模式与常驻事件循环**：上传任务经事务性 `task_outbox` 表投递，配合独立投递进程与失败重试，任务不丢、不卡 pending；Celery worker 内复用同一 asyncio 循环，连接池与 HTTP 客户端跨任务复用；文档加载直连 `pypdf` 与多编码文本解码（`utf-8-sig` / `utf-8` / `gb18030`），上传落盘卸载至线程池。
- **会话安全与生产加固**：访问令牌仅存内存，刷新令牌经 `httpOnly + SameSite=Lax` Cookie 轮换，查询时加 `SELECT ... FOR UPDATE` 行锁防并发竞争，旧令牌重放即撤销该用户全部会话；401 单飞刷新并重放请求。限流改用 Redis Lua 脚本实现原子计数与窗口过期（覆盖登录、注册、文档上传与版本更新）；FastAPI 与 Nginx 均下发安全响应头，启动时集中校验弱配置并配合 `X-Request-ID` 全链路追踪。
- **多模块保活与后台状态同步**：前端核心视图通过 `KeepAlive` 保活，`agentStore` 独立承接 Agent 后台流与用户隔离历史记录，知识库页面切走自动暂停轮询、切回自动恢复，有效避免定时器泄漏与切换丢状态。

## 🚀 快速开始

### 方式一：Docker Compose（推荐）

```bash
git clone <your-repo-url> knowledgemate
cd knowledgemate

# 1. 配置环境变量
cp .env.example .env
# 编辑 .env：填写 DASHSCOPE_API_KEY、JWT_SECRET_KEY（openssl rand -hex 32）、数据库密码

# 2. 启动全部服务
docker compose up -d

# 3. 执行数据库迁移（首次 / 升级后）
docker compose run --rm migrate
```

启动后访问 `http://localhost:8080`（前端由 Nginx 容器提供），在注册页创建账号即可使用。

### 方式二：本地开发

依赖：Python 3.12+、Node 18+、PostgreSQL 16（含 pgvector 扩展）、Redis 7。

```bash
# 后端
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # 填写配置后
python -m alembic upgrade head

# 后端需要 4 个进程（缺 worker / dispatcher 上传会永远停在"待处理"）
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
celery -A app.tasks.celery_app.celery_app worker --pool=solo -l info   # Windows 必须 solo
python -m app.tasks.outbox_dispatcher

# 前端（另开终端）
cd frontend
npm install
npm run dev
```

> Windows 下可双击根目录的 **`start-dev.bat`** 一键拉起上述 4 个进程。

## ⚙️ 环境变量

完整清单见 [`.env.example`](.env.example)（含逐项注释），关键项：

| 变量 | 说明 | 默认 |
|---|---|---|
| `DASHSCOPE_API_KEY` | 模型服务密钥（必填） | — |
| `DATABASE_ASYNC_URL` | PostgreSQL 连接串（需 pgvector） | `postgresql+asyncpg://…localhost:5432/knowledgemate` |
| `JWT_SECRET_KEY` | 签名密钥，≥32 位随机值 | — |
| `CHAT_MODEL` / `EMBEDDING_MODEL` / `RERANK_MODEL` | 对话 / 向量 / 重排模型 | DashScope 通义系列 |
| `MAX_UPLOAD_SIZE_MB` | 单文件上限，前端选择时预检 | `100` |
| `KEEP_ORIGINAL_FILE` | 是否保留原始文件以支持「打开原文」 | `true` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 切分块大小与重叠 | `800` / `120` |
| `RETRIEVAL_MIN_SIMILARITY` | 默认向量相似度下限（问答 / 调试 / 评估统一） | `0.35` |
| `CORS_ORIGINS` | 生产环境必须为真实 https 域名 | localhost:5173 |
| `RATE_LIMIT_ENABLED` | 登录/注册/上传与更新限流（Redis 故障自动放行） | `true` |

## 📁 项目结构

```
knowledgemate/
├── app/
│   ├── api/            # 路由层（auth/documents/chat/agent/evaluation/retrieval…）
│   ├── services/       # 业务层（短事务流式问答等）
│   ├── repositories/   # 数据访问层（含刷新令牌行锁、文档任务查询）
│   ├── ingestion/      # 文档解析、结构感知切分、零成本回滚、SQL 搜索分页、文件保留策略
│   ├── rag/            # 查询改写、混合检索、重排、提示词组装、引用清洗
│   ├── agent/          # 工具注册与多步流式执行
│   ├── evaluation/     # 指标定义与诊断
│   ├── tasks/          # Celery 任务、Outbox 投递器、常驻事件循环
│   ├── core/           # 共享异步客户端池、中间件、安全头、Redis Lua 原子限流、统一错误
│   └── config/         # 启动时配置校验
├── frontend/           # Vue 3 + TS（views / components / stores / api / utils / styles）
├── migrations/         # Alembic 迁移（含 document_tasks.document_id 索引）
├── tests/              # pytest（115 项通过）
├── docs/               # 部署文档、测试报告、截图
├── docker-compose.yml  # 全栈编排（含一次性 migrate 任务）
└── start-dev.bat       # Windows 本地开发一键启动
```

## ✅ 测试

```bash
# 后端单元 / 集成测试（真实数据库）
python -m pytest -q          # 115 passed

# 前端类型检查 + 构建
cd frontend && npm run build

# 全量功能回归（59 项检查，报告见 docs/QA-REPORT-2026-11-04.md）
```

## 📦 部署到生产

详细步骤、HTTPS / Nginx 配置、备份策略与故障排查表见 **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**。上线前必须替换：

1. `JWT_SECRET_KEY` → 随机值（`openssl rand -hex 32`）
2. `DATABASE_*_URL` → 真实密码（含示例密码会**拒绝启动**）
3. `CORS_ORIGINS` → 真实 https 域名（禁止 `*` 与 localhost）
4. `DASHSCOPE_API_KEY` → 真实密钥

升级已有部署时请执行 `docker compose run --rm migrate`（或 `alembic upgrade head`）以应用新增的 `document_tasks.document_id` 索引迁移。

## 📌 已知限制

- 历史文档的页码信息无法从纯文本反推，仅 PDF 加载器可提供 `page_number`
- 被「原始文件保留策略」清理过的文档无法再打开原文（可重新上传）
- 当前未附带开源许可证，如需公开分发请先补充 License

## Roadmap

- [ ] 评测数据集扩充工具（从真实问答日志生成候选问题）
- [ ] 更多文档格式（xlsx / pptx / 扫描件 OCR）
- [ ] 对话内多文档对比引用视图
- [ ] 评估运行趋势看板与告警

---

*项目当前版本：`v0.3.0`（前后端性能与稳定性加固、共享异步客户端池、流式短事务与零成本回滚、粘土拟态 UI 与多模块后台保活；115 项后端测试与前端构建全部通过）。*
