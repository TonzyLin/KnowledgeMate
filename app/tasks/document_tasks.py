
import asyncio
import logging
import uuid

from datetime import datetime, timedelta, timezone

import jwt

from sqlalchemy import select, update

from app.config.settings import settings
from app.database.session import AsyncSessionLocal
from app.models.document_task import DocumentTask
from app.ingestion.ingestion_service import ingest_document
from app.ingestion.document_file_service import register_document_file

# 如果你的 Celery 实例文件不是 celery_app.py，
# 请将下面的导入路径替换为项目中实际的 Celery 实例路径。
from app.tasks.celery_app import celery_app
from app.tasks.worker_loop import run_in_worker_loop


logger = logging.getLogger(__name__)


# ============================================================
# 1. 配置
# ============================================================

LEASE_DURATION_SECONDS = 180
HEARTBEAT_INTERVAL_SECONDS = 60

MAX_RETRIES = 3
RETRY_BACKOFF = True
RETRY_BACKOFF_MAX = 300


# ============================================================
# 2. 时间工具
# ============================================================

def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def humanize_processing_error(exc: BaseException) -> str:
    """
    把底层异常翻译成用户能看懂、且知道下一步做什么的提示。

    原始异常仍然通过 logger 完整记录，不受这里影响。
    """
    raw = str(exc)
    lowered = raw.lower()

    # DashScope embedding 单次请求的条数上限是 20，超限会直接 400
    if "batch size is invalid" in lowered:
        return (
            "文本向量化失败：单次请求的分块数量超过模型上限。"
            "系统已改为分批提交，可直接重试。"
        )

    # 每个 Celery 任务新建事件循环、复用全局连接池导致的连锁报错
    if (
        "event loop is closed" in lowered
        or "nonetype' object has no attribute 'send'" in lowered
    ):
        return (
            "后台任务连接已失效（事件循环被提前关闭）。"
            "该问题已修复，可直接重试。"
        )

    if "timeout" in lowered or "timed out" in lowered:
        return "处理超时：文件较大或模型响应较慢，可稍后重试。"

    if "rate limit" in lowered or "429" in raw:
        return "模型调用触发限流，请稍后重试。"

    if "no space left" in lowered:
        return "磁盘空间不足，无法写入文件。"

    # 兜底：保留原始信息，避免丢失排查线索
    return raw[:4000]


# ============================================================
# 3. 领取任务
# ============================================================

async def claim_document_task(task_id: str) -> dict:
    """
    领取文档处理任务。

    使用 PostgreSQL 行锁避免多个 Worker 同时领取任务。
    每次成功领取都会生成新的 lease_token。
    """

    now = utc_now()
    lease_token = str(uuid.uuid4())
    lease_expires_at = now + timedelta(
        seconds=LEASE_DURATION_SECONDS
    )

    async with AsyncSessionLocal() as db:
        async with db.begin():

            result = await db.execute(
                select(DocumentTask)
                .where(DocumentTask.task_id == task_id)
                .with_for_update()
            )

            task = result.scalar_one_or_none()

            if task is None:
                return {
                    "claimed": False,
                    "status": "not_found",
                }

            if task.status == "success":
                return {
                    "claimed": False,
                    "status": "success",
                    "document_id": task.document_id,
                }

            if task.status == "failure":
                return {
                    "claimed": False,
                    "status": "failure",
                }

            current_expiry = normalize_datetime(
                task.lease_expires_at
            )

            # 其他 Worker 仍持有有效租约
            if (
                task.status == "processing"
                and current_expiry is not None
                and current_expiry > now
            ):
                return {
                    "claimed": False,
                    "status": "processing",
                }

            # 领取任务
            task.status = "processing"
            task.lease_token = lease_token
            task.lease_expires_at = lease_expires_at
            task.updated_at = now

            if task.started_at is None:
                task.started_at = now

            # 保留已有 document_id，保证重试使用相同 ID
            if not task.document_id:
                task.document_id = str(uuid.uuid4())

            task.error_message = None

            return {
                "claimed": True,
                "status": "processing",
                "lease_token": lease_token,
                "document_id": task.document_id,
                # 原始文件名：入库时写入 source，避免使用磁盘随机名
                "file_name": task.file_name,
            }


# ============================================================
# 4. 续租
# ============================================================

async def renew_task_lease(
    task_id: str,
    lease_token: str,
) -> bool:
    """
    只有当前租约持有者才能续租。
    """

    now = utc_now()
    new_expiry = now + timedelta(
        seconds=LEASE_DURATION_SECONDS
    )

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            update(DocumentTask)
            .where(
                DocumentTask.task_id == task_id,
                DocumentTask.status == "processing",
                DocumentTask.lease_token == lease_token,
                DocumentTask.lease_expires_at > now,
            )
            .values(
                lease_expires_at=new_expiry,
                updated_at=now,
            )
        )

        await db.commit()

        return result.rowcount == 1


# ============================================================
# 5. Worker 心跳
# ============================================================

async def task_heartbeat(
    task_id: str,
    lease_token: str,
):
    """
    定期续租。

    如果续租失败，说明当前 Worker 已经失去任务所有权。
    """

    while True:

        await asyncio.sleep(
            HEARTBEAT_INTERVAL_SECONDS
        )

        renewed = await renew_task_lease(
            task_id=task_id,
            lease_token=lease_token,
        )

        if not renewed:
            raise RuntimeError(
                f"任务租约已失效，Worker 已失去所有权：{task_id}"
            )


# ============================================================
# 6. 释放租约，进入重试状态
# ============================================================

async def release_task_for_retry(
    task_id: str,
    lease_token: str,
    error_message: str,
) -> bool:
    """
    当前 Worker 出错时，只有 Token 匹配才能释放租约。
    """

    now = utc_now()

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            update(DocumentTask)
            .where(
                DocumentTask.task_id == task_id,
                DocumentTask.status == "processing",
                DocumentTask.lease_token == lease_token,
            )
            .values(
                status="retrying",
                error_message=error_message[:4000],
                updated_at=now,
                lease_expires_at=None,
                lease_token=None,
            )
        )

        await db.commit()

        return result.rowcount == 1


# ============================================================
# 7. 完成任务
# ============================================================

async def finalize_document_task(
    task_id: str,
    lease_token: str,
    status: str,
    document_id: str | None = None,
    chunk_count: int | None = None,
    error_message: str | None = None,
) -> bool:
    """
    更新任务最终状态。

    必须同时满足：
    1. task_id 匹配
    2. status 仍为 processing
    3. lease_token 匹配
    4. 租约尚未过期
    """

    if status not in ("success", "failure"):
        raise ValueError(
            "finalize_document_task 只接受 success 或 failure"
        )

    now = utc_now()

    values = {
        "status": status,
        "updated_at": now,
        "finished_at": now,
        "lease_expires_at": None,
        "lease_token": None,
        "error_message": (
            error_message[:4000]
            if error_message
            else None
        ),
    }

    if document_id is not None:
        values["document_id"] = document_id

    if chunk_count is not None:
        values["chunk_count"] = chunk_count

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            update(DocumentTask)
            .where(
                DocumentTask.task_id == task_id,
                DocumentTask.status == "processing",
                DocumentTask.lease_token == lease_token,
                DocumentTask.lease_expires_at > now,
            )
            .values(**values)
        )

        await db.commit()

        return result.rowcount == 1


# ============================================================
# 8. 异步文档处理核心
# ============================================================

async def register_original_file(
    task_id: str,
    user_id: str,
    document_id: str,
    file_path: str,
) -> None:
    """
    文档处理成功后登记原始文件，用于「打开原文」。

    登记失败不影响任务成功状态：
    文件保留属于增强能力，不能因为登记异常而让已完成的入库失败。
    """

    if not settings.keep_original_file:
        return

    from app.ingestion.document_service import get_document_by_id

    try:
        document = await get_document_by_id(
            document_id=document_id,
            user_id=user_id,
        )

        if not document:
            return

        version = document.get("version") or 1

        async with AsyncSessionLocal() as db:
            task = await db.get(DocumentTask, task_id)

            if task is None:
                return

            await register_document_file(
                db=db,
                document_id=document_id,
                user_id=user_id,
                version=int(version),
                file_name=task.file_name,
                storage_path=file_path,
                file_size=task.file_size,
            )

    except Exception:
        logger.exception(
            "原始文件登记失败 | task_id=%s | document_id=%s",
            task_id,
            document_id,
        )


async def process_document_async(
    task_id: str,
    file_path: str,
    user_id: str,
) -> dict:
    """
    异步执行文档入库。

    处理流程：
    1. 领取任务
    2. 启动心跳
    3. 执行文档入库
    4. 取消心跳
    5. 使用 Token 完成任务
    """

    claim = await claim_document_task(task_id)

    if not claim["claimed"]:

        logger.info(
            "任务未被当前 Worker 领取 | task_id=%s | status=%s",
            task_id,
            claim["status"],
        )

        return {
            "task_id": task_id,
            "status": claim["status"],
            "message": "任务未被当前 Worker 领取",
        }

    lease_token = claim["lease_token"]
    document_id = claim["document_id"]
    file_name = claim.get("file_name")

    heartbeat = asyncio.create_task(
        task_heartbeat(
            task_id=task_id,
            lease_token=lease_token,
        )
    )

    ingestion = asyncio.create_task(
        ingest_document(
            file_path=file_path,
            user_id=user_id,
            document_id=document_id,
            file_name=file_name,
        )
    )

    try:

        done, pending = await asyncio.wait(
            {heartbeat, ingestion},
            return_when=asyncio.FIRST_COMPLETED,
        )

        # 心跳先结束，说明续租失败
        if heartbeat in done:

            exception = heartbeat.exception()

            if exception is not None:
                raise exception

            raise RuntimeError(
                f"任务心跳意外结束：{task_id}"
            )

        # 文档入库完成
        result = await ingestion

        # 入库完成后停止心跳
        heartbeat.cancel()

        await asyncio.gather(
            heartbeat,
            return_exceptions=True,
        )

        # 重复文档：内容已在库中，对用户而言「文件已经在知识库里」，
        # 应当指向已有文档并记为成功。
        # 早期实现把它标记为 failure，导致批量上传重复文件时
        # 满屏红色报错，用户会误以为系统故障。
        if result.get("status") == "duplicate":

            logger.info(
                "检测到重复文档，指向已有记录 | task_id=%s | document_id=%s",
                task_id,
                result.get("document_id"),
            )

            finalized = await finalize_document_task(
                task_id=task_id,
                lease_token=lease_token,
                status="success",
                document_id=result.get("document_id"),
                chunk_count=result.get("chunk_count", 0),
            )

            if not finalized:
                raise RuntimeError(
                    f"任务租约失效，无法保存重复文档结果：{task_id}"
                )

            return {
                "task_id": task_id,
                "status": "success",
                "document_id": result.get("document_id"),
                "message": "检测到重复文档，已指向已有记录",
            }

        finalized = await finalize_document_task(
            task_id=task_id,
            lease_token=lease_token,
            status="success",
            document_id=result["document_id"],
            chunk_count=result["chunk_count"],
        )

        if not finalized:
            raise RuntimeError(
                f"任务租约失效，无法完成任务：{task_id}"
            )

        logger.info(
            "文档处理成功 | task_id=%s | document_id=%s | chunks=%s",
            task_id,
            result["document_id"],
            result["chunk_count"],
        )

        # 保留原始文件并登记版本映射，使「打开原文」可用
        await register_original_file(
            task_id=task_id,
            user_id=user_id,
            document_id=result["document_id"],
            file_path=file_path,
        )

        return {
            "task_id": task_id,
            "status": "success",
            "document_id": result["document_id"],
            "chunk_count": result["chunk_count"],
        }

    except Exception as exc:

        if not heartbeat.done():
            heartbeat.cancel()

        if not ingestion.done():
            ingestion.cancel()

        await asyncio.gather(
            heartbeat,
            ingestion,
            return_exceptions=True,
        )

        released = await release_task_for_retry(
            task_id=task_id,
            lease_token=lease_token,
            error_message=humanize_processing_error(exc),
        )

        if released:
            logger.warning(
                "任务已释放租约，等待 Celery 重试 | task_id=%s | error=%s",
                task_id,
                exc,
            )
        else:
            logger.warning(
                "任务租约已失效，不修改其他 Worker 的任务状态 | task_id=%s",
                task_id,
            )

        raise


# ============================================================
# 9. Celery Task 基类
# ============================================================

class DocumentProcessingTask(celery_app.Task):

    autoretry_for = (Exception,)

    retry_kwargs = {
        "max_retries": MAX_RETRIES,
    }

    retry_backoff = RETRY_BACKOFF
    retry_backoff_max = RETRY_BACKOFF_MAX
    retry_jitter = True

    def on_retry(
        self,
        exc,
        task_id,
        args,
        kwargs,
        einfo,
    ):
        logger.warning(
            "文档任务准备重试 | task_id=%s | error=%s",
            task_id,
            exc,
        )

    def on_failure(
        self,
        exc,
        task_id,
        args,
        kwargs,
        einfo,
    ):
        """
        最终失败回调。

        只允许将 retrying 且没有租约持有者的任务标记为 failure。
        不删除上传文件。
        """

        logger.error(
            "Celery 任务最终失败 | task_id=%s | error=%s",
            task_id,
            exc,
        )

        async def mark_failure():

            now = utc_now()

            async with AsyncSessionLocal() as db:

                result = await db.execute(
                    update(DocumentTask)
                    .where(
                        DocumentTask.task_id == task_id,
                        DocumentTask.status == "retrying",
                        DocumentTask.lease_token.is_(None),
                    )
                    .values(
                        status="failure",
                        error_message=humanize_processing_error(exc),
                        finished_at=now,
                        updated_at=now,
                        lease_expires_at=None,
                        lease_token=None,
                    )
                )

                await db.commit()

                return result.rowcount == 1

        try:

            updated = run_in_worker_loop(mark_failure())

            if updated:
                logger.error(
                    "任务已标记为最终失败 | task_id=%s",
                    task_id,
                )
            else:
                logger.warning(
                    "最终失败回调未修改任务，任务可能已被其他 Worker 接管 | task_id=%s",
                    task_id,
                )

        except Exception:

            logger.exception(
                "保存任务最终失败状态异常 | task_id=%s",
                task_id,
            )


# ============================================================
# 10. 注册 Celery 任务
# ============================================================

@celery_app.task(
    bind=True,
    base=DocumentProcessingTask,
    name="app.tasks.document_tasks.process_document",
)
def process_document(
    self,
    file_path: str,
    user_id: str,
):
    """
    Celery 同步入口，内部运行异步文档处理流程。
    """

    task_id = self.request.id

    logger.info(
        "开始执行文档任务 | task_id=%s | file_path=%s",
        task_id,
        file_path,
    )

    result = run_in_worker_loop(
        process_document_async(
            task_id=task_id,
            file_path=file_path,
            user_id=user_id,
        )
    )

    return result
