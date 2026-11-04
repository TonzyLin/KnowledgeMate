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
5. `frontend` 的 `VITE_API_BASE_URL` 使用相对路径 `/api/v1`，由 Nginx 代理，避免跨域。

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
| 返回 400「不支持的文件类型」 | 仅支持 pdf / txt / md / markdown | 转换格式后重传 |
| 返回 413 | 超过 `MAX_UPLOAD_SIZE_MB`（默认 20） | 调整配置或压缩文件 |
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
| 上传后立即失败 | 检查文件类型（仅 pdf/txt/md/markdown）与大小上限 |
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
| `MAX_UPLOAD_SIZE_MB` | 20 | 单文件大小上限 |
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

---

## 9. 安全清单

- [ ] `.env` 未提交到版本库（`.gitignore` 已忽略，仅保留 `.env.example`）
- [ ] `JWT_SECRET_KEY` 为随机值且长度 ≥ 32
- [ ] 数据库端口未对公网暴露
- [ ] `CORS_ORIGINS` 仅包含可信域名
- [ ] 上传类型与大小限制已确认（`MAX_UPLOAD_SIZE_MB`）
- [ ] 反向代理启用 HTTPS，并正确透传 `X-Forwarded-*`
- [ ] 定期备份数据库与 `storage` 卷
