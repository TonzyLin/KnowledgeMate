# KnowledgeMate 部署与运维手册

本文档覆盖：服务组成、首次部署、日常运维、数据库迁移与备份恢复、健康检查与故障排查。

---

## 1. 服务组成

| 服务 | 作用 | 默认端口 |
|---|---|---|
| `frontend` | Nginx 托管前端静态资源，并反向代理 `/api` | 8080 |
| `api` | FastAPI 后端（RAG、文档、评估、Agent） | 8000 |
| `worker` | Celery Worker，执行文档解析与向量化 | - |
| `beat` | Celery Beat，定时调度清理任务 | - |
| `dispatcher` | Transactional Outbox 投递进程，把待处理任务投递到 Celery | - |
| `postgres` | PostgreSQL 16 + pgvector | 127.0.0.1:5432 |
| `redis` | Celery broker / result backend / 任务归属缓存 | 127.0.0.1:6379 |

### 启动顺序

```
postgres / redis（健康检查通过）
        ↓
      api
        ↓
worker / beat / dispatcher
        ↓
    frontend
```

`docker-compose.yml` 已通过 `depends_on.condition` 表达该顺序。

### 数据流（文档上传）

1. `api` 接收上传，写 `document_tasks` 与 `task_outbox`（同一事务）。
2. `dispatcher` 轮询 `task_outbox`，通过 Celery 投递 `process_document`。
3. `worker` 解析文件、切分、向量化，写入 `knowledge_documents`。
4. 任务成功后把 `(document_id, version)` 与原始文件路径写入 `document_files`，
   供「打开原文」按版本读取。
5. `beat` 按保留策略清理文件：失败任务保留 `FAILED_UPLOAD_RETENTION_DAYS` 天；
   成功任务的原始文件默认永久保留（`ORIGINAL_FILE_RETENTION_DAYS=0`）。

> 注意：`dispatcher` 是独立进程，**必须运行**，否则文档会一直停留在「排队等待处理」。

### 原始文件与定位信息

- 原始文件保存在 `storage/uploads`，通过 `document_files` 表按版本索引。
  该目录必须由 `api` 与 `worker` 共享（compose 中为 `storage_data` 卷）。
- `GET /api/v1/documents/{document_id}/file` 按 `user_id` 校验归属后返回文件，
  支持 `?version=` 与 `?download=true`。
- 定位信息（`char_start` / `char_end` / `paragraph_index` / `section_path`）
  在切分时写入；历史文档可用下面命令补齐：

```bash
# 预览将要写入的内容
python -m app.ingestion.metadata_backfill --user-id <uid> --all-versions --dry-run

# 实际执行（只补缺失值，幂等，可重复运行）
python -m app.ingestion.metadata_backfill --user-id <uid>
```

> 历史文档的偏移由 Chunk 文本重建估算，会标记 `position_accuracy=reconstructed`；
> `page_number` 无法从文本推断，保持为空。重新上传可得到与原文完全一致的偏移。

### 修复历史文件名

早期版本把磁盘随机名写进了 `source`，列表会显示 32 位十六进制文件名。
用下面的命令按 `document_tasks.file_name` 修复（只处理确实像随机名的记录）：

```bash
python -m app.ingestion.metadata_backfill --repair-source-names --dry-run
python -m app.ingestion.metadata_backfill --repair-source-names
```

### 关联历史上传文件

功能上线前上传、但文件仍在 `storage/uploads` 的文档没有映射记录，
「打开原文」会误报未保留。按 SHA-256 与 `file_hash` 匹配后补登记：

```bash
python -m app.ingestion.metadata_backfill --adopt-uploads --dry-run
python -m app.ingestion.metadata_backfill --adopt-uploads
```

> 匹配基于内容哈希，不会把错误文件关联到文档；已被清理的文件无法恢复。

---

## 2. 首次部署（Docker Compose）

```bash
# 1. 准备配置
cp .env.example .env
#    必填：JWT_SECRET_KEY（≥32 位）、DASHSCOPE_API_KEY、RERANK_BASE_URL

# 2. 构建镜像
docker compose build

# 3. 启动基础依赖
docker compose up -d postgres redis

# 4. 执行数据库迁移
docker compose run --rm migrate

# 5. 启动全部服务
docker compose up -d

# 6. 检查状态
docker compose ps
curl -fsS http://localhost:8080/api/v1/health
```

访问 `http://localhost:8080`。

### 生产环境注意事项

1. 修改 `POSTGRES_PASSWORD`，并从 compose 的端口映射中移除数据库对外暴露（默认已绑定 `127.0.0.1`）。
2. `APP_ENV=production`，`CORS_ORIGINS` 只填真实域名。
3. `JWT_SECRET_KEY` 使用 `openssl rand -hex 32` 生成。
4. 前置一层 HTTPS 网关（Nginx / 云负载均衡），并透传 `X-Request-ID`。
5. `frontend` 的 `VITE_API_BASE_URL` 使用相对路径 `/api/v1`，由 Nginx 代理，避免跨域。**这是刷新令牌 Cookie 生效的前提**。
6. 应用启动时会集中校验配置；生产环境命中以下任一项会**直接拒绝启动**：CORS 含 `*` 或 localhost、JWT 密钥含示例/弱值、数据库 URL 仍是 `change_this_password`、`DASHSCOPE_API_KEY` 为空。
7. 生产环境刷新令牌 Cookie 自动带 `Secure`；开发用 http 时不带，便于本地调试。
8. 仅在部署于可信反向代理之后才设 `TRUST_PROXY_HEADERS=true`，否则攻击者可伪造 `X-Forwarded-For` 绕过限流。

---

## 3. 本地开发（不使用 Docker）

```bash
# 后端
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend && npm install && npm run dev

# 后台任务（各开一个终端）
celery -A app.tasks.celery_app.celery_app worker -l info
celery -A app.tasks.celery_app.celery_app beat -l info
python -m app.tasks.outbox_dispatcher
```

> **这四个进程缺一不可。** 少了 `outbox_dispatcher`，上传接口仍会返回 202，
> 但 `task_outbox` 里的消息永远不会投递，文档会一直停在「待处理」。
>
> **Windows 本地开发**：Celery 不支持默认的 prefork 池，worker 必须加
> `--pool=solo`（或 `--pool=threads`），否则启动即退出：
>
> ```bash
> celery -A app.tasks.celery_app.celery_app worker --pool=solo -l info
> ```
>
> 也可以直接双击项目根目录的 `start-dev.bat`，一次性拉起
> 后端、worker、outbox 投递器和前端四个窗口。

### 上传失败排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 点击上传立刻报错，后端日志无请求 | 前端请求头把 FormData 当成 JSON 序列化 | 确认 `src/utils/request.ts` 未设置默认 `Content-Type` |
| 接口返回 422 `file: Field required` | 同上，后端没收到 multipart 文件字段 | 同上 |
| 返回 202 但一直「待处理」 | worker 或 outbox 投递器未启动 | 启动上述两个进程 |
| 返回 400「不支持的文件类型」 | 仅支持 pdf / docx / txt / md / markdown | 转换格式后重传（旧版 `.doc` 不受支持） |
| 返回 413 | 超过 `MAX_UPLOAD_SIZE_MB`（当前默认 100） | 调整配置；同步调大 `frontend/nginx.conf` 的 `client_max_body_size` |
| 选择文件后立刻出现红色「未通过预检」 | 前端按 stats 接口下发的上限/类型预检 | 换合规文件，或调大 `MAX_UPLOAD_SIZE_MB` 后重启 API |
| 批量上传只有第 1 个成功，其余报 `Event loop is closed` / `'NoneType' object has no attribute 'send'` | 每个 Celery 任务新建事件循环，却复用全局连接池与 HTTP 客户端 | 已改为 `app/tasks/worker_loop.py` 复用常驻循环；确认 worker 已重启 |
| 报 `batch size is invalid, it should not be larger than 20` | embedding 单次请求条数超过 DashScope 上限 | 已设 `chunk_size=10`；确认 worker 已重启 |
| 上传同一份文件被判失败 | 历史实现把 duplicate 当失败 | 已改为成功并指向已有文档 |
| 点开文档详情报 404「文档不存在」 | 处理失败的任务已有 document_id，但向量未写入 | 看任务错误信息；重试成功后再打开，或重新上传 |

---

## 4. 数据库迁移

```bash
# 查看当前版本
alembic current

# 升级到最新
alembic upgrade head

# 回退一个版本
alembic downgrade -1

# 新增迁移（修改模型后）
alembic revision --autogenerate -m "描述"
```

- 迁移文件位于 `migrations/versions/`，必须与代码一起提交。
- 生产环境执行迁移前先备份（见第 5 节）。
- `migrations/env.py` 已为连接设置 `connect_timeout`，避免网络异常时无限等待。

---

## 5. 备份与恢复

### 备份

```bash
# 结构 + 数据（推荐每日）
docker compose exec -T postgres pg_dump -U knowledge_user -d knowledgemate \
  -Fc > backup_$(date +%Y%m%d_%H%M).dump

# 仅结构
docker compose exec -T postgres pg_dump -U knowledge_user -d knowledgemate \
  --schema-only > schema_$(date +%Y%m%d).sql
```

上传的原始文件在 `storage` 卷中（`storage_data`），按需一并备份：

```bash
docker run --rm -v knowledgemate_storage_data:/data -v $(pwd):/backup \
  alpine tar czf /backup/storage_$(date +%Y%m%d).tar.gz -C /data .
```

### 恢复

```bash
# 1. 停止写入方
docker compose stop api worker beat dispatcher

# 2. 重建数据库并导入
docker compose exec -T postgres dropdb -U knowledge_user knowledgemate
docker compose exec -T postgres createdb -U knowledge_user knowledgemate
docker compose exec -T postgres pg_restore -U knowledge_user -d knowledgemate \
  < backup_20240101_1200.dump

# 3. 确认扩展与迁移版本
docker compose run --rm migrate
docker compose exec -T postgres psql -U knowledge_user -d knowledgemate \
  -c "select extname from pg_extension; select version_num from alembic_version;"

# 4. 恢复服务
docker compose start api worker beat dispatcher
```

> 恢复后必须存在 `vector` 扩展，否则向量检索不可用：
> `CREATE EXTENSION IF NOT EXISTS vector;`

---

## 6. 健康检查

| 接口 | 用途 | 说明 |
|---|---|---|
| `GET /health` | 存活探针 | 仅表示进程可响应 |
| `GET /health/ready` | 就绪探针 | 检查数据库与 Redis，任一不可用返回 503 |

```bash
curl -fsS http://localhost:8000/health
curl -fsS http://localhost:8000/health/ready
```

响应示例：

```json
{"status":"ok","checks":{"database":true,"redis":true}}
```

---

## 7. 日志与问题定位

### 日志格式

```
2026-01-01 12:00:00 | INFO | 3f2a9c1b... | app.rag.retriever | retrieval done: ...
```

字段依次为：时间、级别、**Trace ID**、logger 名称、消息。

### Trace ID

- 每个请求由 `RequestContextMiddleware` 生成 `X-Request-ID`，并在响应头返回。
- 客户端可主动传入 `X-Request-ID` 以串联前后端日志。
- 错误响应体中的 `request_id` 与服务端日志一致。

定位某次失败请求：

```bash
docker compose logs api | grep "3f2a9c1b"
```

### 关键日志位置

| 场景 | 日志关键字 |
|---|---|
| 检索耗时与候选数 | `retrieval done` |
| RAG 编排结果 | `rag prepared` |
| 无依据拒答 | `无检索结果` |
| 重排失败降级 | `Reranker 失败` |
| Agent 工具调用 | `agent tool:` |
| Outbox 投递 | `Outbox 消息投递` |
| 文档任务 | `文档任务创建成功` |

### 常见问题

| 现象 | 排查方向 |
|---|---|
| 文档一直「排队等待处理」 | `dispatcher` 是否运行；Redis 是否可用；查看 outbox 状态 |
| 上传后立即失败 | 检查文件类型（仅 pdf/docx/txt/md/markdown）与大小上限 |
| 回答总是「未检索到相关内容」 | 文档是否处理成功；`RETRIEVAL_MIN_SIMILARITY` 是否过高 |
| 重排后结果反而变差 | 查看日志 `Reranker 失败`；确认 `RERANK_BASE_URL` |
| 检索很慢 | 查看 `retrieval done ... elapsed_ms`；确认连接池未被耗尽 |
| 401 频繁出现 | Token 过期；前端会跳转登录页 |

---

## 8. 配置项速查

| 变量 | 默认值 | 说明 |
|---|---|---|
| `APP_ENV` | development | 运行环境标识 |
| `CORS_ORIGINS` | localhost 两个地址 | 允许跨域的前端地址，逗号分隔 |
| `DB_POOL_SIZE` | 10 | 连接池常驻连接数 |
| `DB_MAX_OVERFLOW` | 20 | 峰值溢出连接数 |
| `MAX_UPLOAD_SIZE_MB` | 100 | 单文件大小上限（MB） |
| `KEEP_ORIGINAL_FILE` | true | 是否保留原始文件（关闭后无法「打开原文」） |
| `ORIGINAL_FILE_RETENTION_DAYS` | 0 | 原始文件保留天数，0 表示永久 |
| `FAILED_UPLOAD_RETENTION_DAYS` | 7 | 失败任务文件保留天数（可重试窗口） |
| `RETRIEVER_TOP_K` | 4 | 未显式指定时的默认检索数 |
| `RETRIEVAL_MIN_SIMILARITY` | 0.35 | 向量相似度下限 |
| `MAX_CONTEXT_CHARS` | 12000 | 送入模型的检索内容上限 |
| `REFUSE_WHEN_NO_EVIDENCE` | true | 无检索结果时直接拒答，不调用模型 |
| `QUERY_REWRITE_ENABLED` | true | 多轮指代场景的查询改写开关 |
| `RERANK_FALLBACK_ENABLED` | true | 重排失败时降级为混合检索顺序 |
| `MODEL_TIMEOUT` | 60 | 模型调用超时（秒） |
| `MODEL_MAX_RETRIES` | 2 | 模型调用重试次数 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 30 | 访问令牌有效期（分钟） |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 7 | 刷新令牌有效期（天） |
| `REFRESH_COOKIE_NAME` | km_refresh | httpOnly 刷新令牌 Cookie 名 |
| `REFRESH_COOKIE_SECURE` | 跟随 APP_ENV | 强制覆盖 Cookie 的 Secure 属性 |
| `RATE_LIMIT_ENABLED` | true | 登录/注册/上传限流总开关 |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | 10 | 单 IP 每分钟登录次数 |
| `RATE_LIMIT_REGISTER_PER_MINUTE` | 5 | 单 IP 每分钟注册次数 |
| `RATE_LIMIT_UPLOAD_PER_MINUTE` | 30 | 单 IP 每分钟上传次数 |
| `TRUST_PROXY_HEADERS` | false | 是否信任 `X-Forwarded-For` |

---

## 9. 安全清单

- [ ] `.env` 未提交到版本库（`.gitignore` 已忽略，仅保留 `.env.example`）
- [ ] `JWT_SECRET_KEY` 为随机值且长度 ≥ 32
- [ ] 数据库端口未对公网暴露
- [ ] `CORS_ORIGINS` 仅包含可信域名
- [ ] 上传类型与大小限制已确认（`MAX_UPLOAD_SIZE_MB`）
- [ ] 反向代理启用 HTTPS，并正确透传 `X-Forwarded-*`
- [ ] 定期备份数据库与 `storage` 卷
- [ ] 访问令牌有效期 ≤ 30 分钟，刷新令牌启用轮换与撤销
- [ ] 前端不从 `localStorage` 读取或写入任何令牌
- [ ] 登录/注册/上传限流生效（可用连续错误登录验证返回 429）
- [ ] `TRUST_PROXY_HEADERS` 仅在可信代理之后开启

---

## 10. 会话与安全加固

### 令牌模型

| 令牌 | 存放位置 | 有效期 | 说明 |
|---|---|---|---|
| Access Token (JWT) | 前端**内存** | 30 分钟 | 随 `Authorization: Bearer` 发送，XSS 无法持久化窃取 |
| Refresh Token | `httpOnly` Cookie + 服务端哈希 | 7 天 | JS 完全不可见；`SameSite=Lax`、`Path=/api/v1/auth` |

- `POST /auth/login` 建立会话：响应体只有 access token，刷新令牌经 `Set-Cookie` 下发。
- `POST /auth/refresh` **轮换**：旧令牌立即标记 `revoked_at`，签发新的 Cookie 与 access token。
- 已撤销的刷新令牌被再次使用视为**重放**：立即撤销该用户全部会话，要求重新登录。
- `POST /auth/logout` 撤销当前刷新令牌并清除 Cookie（幂等）。
- 服务端 `refresh_tokens` 表只存 SHA-256 哈希；登录时会顺带清理过期记录。

### 前端行为

- 页面刷新后内存令牌丢失，路由守卫调用 `/auth/refresh` 静默恢复会话。
- 任意接口返回 401 时，并发请求共享**一次**刷新（单飞），成功后只重放一次原请求；刷新失败统一跳登录页。
- SSE 流式问答、Agent 流、报告导出、原文下载通过 `src/utils/authFetch.ts` 复用同一套 401 刷新逻辑。
- 4xx 不重试；5xx 仅对幂等方法（GET/HEAD/PUT/DELETE）做最多 3 次退避重试，避免重复提交写操作。
- 旧版本写在 `localStorage` 的 `access_token` 只在首次加载时迁移到内存一次，随后立即删除。

### 同源要求

刷新令牌 Cookie 依赖同源请求：

- 本地开发：`vite.config.ts` 把 `/api` 代理到 `http://127.0.0.1:8000`，`VITE_API_BASE_URL=/api/v1`。
- 生产：`frontend/nginx.conf` 的 `location /api/` 反代到后端。
- **不要**把 `VITE_API_BASE_URL` 改回后端绝对地址，否则跨站请求不会携带 `SameSite=Lax` Cookie，页面刷新后会被登出。

### 其他加固

- 安全响应头：FastAPI 下发 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`Cache-Control: no-store`（生产额外下发 HSTS）；前端 `frontend/nginx.conf` 同步下发 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`。
- 限流：登录 / 注册 / 文档上传与版本更新按 IP 基于 Redis Lua 脚本原子固定窗口计数，Redis 不可用时 fail-open（记 warning），不会把缓存故障放大成全站不可用。
- 中间件顺序（外→内）：`RequestContext → SecurityHeaders → CORS → RateLimit → 路由`，因此 429 响应同样带 CORS 头、安全头与 `X-Request-ID`。

### 会话相关故障排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 页面刷新后立刻被登出 | 前端 API 地址改成了跨源绝对地址 | 恢复 `/api/v1` 与反向代理 |
| 反复跳登录页 | 刷新令牌过期 / 被撤销 / 重放触发全会话撤销 | 重新登录；检查 `refresh_tokens.revoked_at` |
| 登录返回 429 | 触发登录限流 | 等待 `Retry-After` 或调整 `RATE_LIMIT_LOGIN_PER_MINUTE` |
| 生产启动报 `ValueError: 生产环境...` | 启动校验拦截弱配置 | 按提示替换密钥、数据库密码或 CORS |
