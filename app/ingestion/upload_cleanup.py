"""
上传文件清理任务。

清理策略（由配置决定，默认保留原始文件以支持「打开原文」）：

1. 失败任务的上传文件：保留 failed_upload_retention_days 天以便安全重试，
   到期后删除，并把 outbox 标记为 cleaned，避免反复扫描同一批记录。
2. 成功任务的上传文件：如果登记为「原始文件」（document_files），
   则按 original_file_retention_days 清理；<=0 表示永久保留。
3. 处理中（pending / processing / retrying）的任务文件绝不清理。
4. 数据库状态不因文件删除失败而改变。
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from app.config.settings import settings
from app.database.session import AsyncSessionLocal
from app.ingestion.document_file_service import (
    list_expired_document_files,
    resolve_storage_path,
)
from app.models.document_file import DocumentFile
from app.models.document_task import DocumentTask
from app.models.task_outbox import TaskOutbox


logger = logging.getLogger(__name__)


async def cleanup_completed_uploads(
    batch_size: int = 100,
) -> int:
    """
    执行一次清理，返回本次删除的文件数量。

    幂等：重复执行不会删除不该删的文件。
    """

    deleted = 0

    deleted += await cleanup_failed_upload_files(batch_size)
    deleted += await cleanup_expired_original_files(batch_size)

    return deleted


async def cleanup_failed_upload_files(
    batch_size: int = 100,
) -> int:
    """清理超过重试保留期的失败任务上传文件。"""

    retention_days = max(0, settings.failed_upload_retention_days)

    cutoff = datetime.now(timezone.utc) - timedelta(
        days=retention_days
    )

    deleted_count = 0

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            select(DocumentTask, TaskOutbox)
            .join(
                TaskOutbox,
                TaskOutbox.task_id == DocumentTask.task_id,
            )
            .where(
                DocumentTask.status == "failure",
                DocumentTask.finished_at.is_not(None),
                DocumentTask.finished_at < cutoff,
                TaskOutbox.status.in_(["completed", "failed"]),
            )
            .order_by(DocumentTask.finished_at.asc())
            .limit(batch_size)
        )

        for task, outbox in result.all():

            file_path = resolve_storage_path(outbox.file_path)

            try:
                if (
                    file_path is not None
                    and file_path.is_file()
                ):
                    file_path.unlink()

                    deleted_count += 1

                    logger.info(
                        "失败任务上传文件清理成功 | task_id=%s | file=%s",
                        task.task_id,
                        file_path,
                    )

                # 标记为已清理，避免每次调度重复扫描同一批记录
                outbox.status = "cleaned"
                outbox.updated_at = datetime.now(timezone.utc)

            except OSError:
                logger.exception(
                    "失败任务上传文件清理失败 | task_id=%s | file=%s",
                    task.task_id,
                    outbox.file_path,
                )

        await db.commit()

    return deleted_count


async def cleanup_expired_original_files(
    batch_size: int = 100,
) -> int:
    """
    清理超过保留期的原始文件。

    保留天数为 0（默认）时永久保留，不做任何删除，
    保证「打开原文」长期可用。
    """

    if not settings.keep_original_file:
        # 未启用保留：成功任务的文件由 cleanup_success_uploads 处理
        return await cleanup_success_uploads(batch_size)

    retention_days = settings.original_file_retention_days

    if retention_days <= 0:
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(
        days=retention_days
    )

    deleted_count = 0

    async with AsyncSessionLocal() as db:

        records = await list_expired_document_files(
            db=db,
            cutoff=cutoff,
            batch_size=batch_size,
        )

        if not records:
            return 0

        for record in records:

            path = resolve_storage_path(record.storage_path)

            try:
                if path is not None and path.is_file():
                    path.unlink()

                    deleted_count += 1

                    logger.info(
                        "原始文件到期清理 | document_id=%s | version=%s",
                        record.document_id,
                        record.version,
                    )

            except OSError:
                logger.exception(
                    "原始文件清理失败 | document_id=%s | file=%s",
                    record.document_id,
                    record.storage_path,
                )
                continue

        await db.execute(
            delete(DocumentFile).where(
                DocumentFile.id.in_(
                    [record.id for record in records]
                )
            )
        )

        await db.commit()

    return deleted_count


async def cleanup_success_uploads(
    batch_size: int = 100,
) -> int:
    """
    未启用原始文件保留时，成功任务的文件处理完即删。

    这些文件不会登记到 document_files，因此按 outbox 路径清理。
    """

    deleted_count = 0

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            select(DocumentTask, TaskOutbox)
            .join(
                TaskOutbox,
                TaskOutbox.task_id == DocumentTask.task_id,
            )
            .where(
                DocumentTask.status == "success",
                TaskOutbox.status.in_(["completed", "failed"]),
            )
            .order_by(DocumentTask.finished_at.asc())
            .limit(batch_size)
        )

        for task, outbox in result.all():

            file_path = resolve_storage_path(outbox.file_path)

            try:
                if file_path is not None and file_path.is_file():
                    file_path.unlink()

                    deleted_count += 1

                    logger.info(
                        "上传文件清理成功 | task_id=%s | file=%s",
                        task.task_id,
                        file_path,
                    )

                outbox.status = "cleaned"
                outbox.updated_at = datetime.now(timezone.utc)

            except OSError:
                logger.exception(
                    "上传文件清理失败 | task_id=%s | file=%s",
                    task.task_id,
                    outbox.file_path,
                )

        await db.commit()

    return deleted_count
